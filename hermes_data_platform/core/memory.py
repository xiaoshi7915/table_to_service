"""
三层记忆系统：短期记忆（上下文）+ 长期记忆（用户偏好/业务习惯）+ 技能记忆（沉淀SOP）
基于 Hermes Agent SharedMemory 机制扩展
"""

import json
import sqlite3
import hashlib
from datetime import datetime
from typing import Any, Dict, List, Optional
from dataclasses import dataclass, asdict
import numpy as np
from sentence_transformers import SentenceTransformer


@dataclass
class MemoryRecord:
    id: str
    type: str  # 'short_term' | 'long_term' | 'skill'
    content: Dict[str, Any]
    embedding: Optional[List[float]] = None
    created_at: str = ""
    updated_at: str = ""
    access_count: int = 0
    user_id: Optional[str] = None
    session_id: Optional[str] = None


class TripleMemoryStore:
    """
    三层记忆存储
    - ShortTerm: 会话级，Redis/SQLite 内存表，TTL 24h
    - LongTerm: 用户级，持久化 SQLite，记录业务习惯、常用指标、偏好图表
    - SkillMemory: 组织级，沉淀分析流程、治理规则、成功模式
    """
    
    def __init__(self, db_path: str = "memory.db", vector_dim: int = 384):
        self.db_path = db_path
        self.vector_dim = vector_dim
        self.encoder = SentenceTransformer('paraphrase-multilingual-MiniLM-L12-v2')
        self._init_db()
    
    def _init_db(self):
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        # 短期记忆表（高读写，带 TTL）
        c.execute('''
            CREATE TABLE IF NOT EXISTS short_term_memory (
                id TEXT PRIMARY KEY,
                session_id TEXT NOT NULL,
                user_id TEXT NOT NULL,
                role TEXT,  -- 'user' | 'assistant' | 'system' | 'tool'
                content TEXT,
                tool_calls TEXT,  -- JSON
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                ttl_hours INTEGER DEFAULT 24
            )
        ''')
        # 长期记忆表（用户画像、偏好、常用指标口径）
        c.execute('''
            CREATE TABLE IF NOT EXISTS long_term_memory (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                category TEXT,  -- 'preference' | 'metric' | 'kpi' | 'chart_type' | 'domain'
                content TEXT,
                embedding BLOB,
                confidence REAL DEFAULT 1.0,  -- 置信度，人工纠正后降低
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                access_count INTEGER DEFAULT 0
            )
        ''')
        # 技能记忆表（跨用户，组织级知识）
        c.execute('''
            CREATE TABLE IF NOT EXISTS skill_memory (
                id TEXT PRIMARY KEY,
                skill_name TEXT NOT NULL,
                skill_type TEXT,  -- 'analysis_sop' | 'governance_rule' | 'sql_pattern' | 'alert_rule'
                description TEXT,
                trigger_patterns TEXT,  -- JSON，触发关键词
                workflow TEXT,  -- JSON，标准操作步骤
                success_rate REAL DEFAULT 0.0,
                usage_count INTEGER DEFAULT 0,
                created_by TEXT,
                embedding BLOB,
                is_active INTEGER DEFAULT 1,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        conn.commit()
        conn.close()
    
    # ==================== 短期记忆 ====================
    
    def save_short_term(self, session_id: str, user_id: str, role: str, 
                       content: str, tool_calls: Optional[Dict] = None):
        """保存单轮对话到短期记忆"""
        record_id = hashlib.md5(f"{session_id}:{datetime.now().isoformat()}".encode()).hexdigest()
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        c.execute('''
            INSERT INTO short_term_memory (id, session_id, user_id, role, content, tool_calls)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', (record_id, session_id, user_id, role, content, 
              json.dumps(tool_calls, ensure_ascii=False) if tool_calls else None))
        conn.commit()
        conn.close()
        return record_id
    
    def get_session_context(self, session_id: str, limit: int = 10) -> List[Dict]:
        """获取最近 N 轮对话上下文，供 Agent 理解多轮意图"""
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        c.execute('''
            SELECT role, content, tool_calls, created_at 
            FROM short_term_memory 
            WHERE session_id = ? 
            ORDER BY created_at DESC 
            LIMIT ?
        ''', (session_id, limit))
        rows = c.fetchall()
        conn.close()
        return [
            {
                "role": r[0],
                "content": r[1],
                "tool_calls": json.loads(r[2]) if r[2] else None,
                "timestamp": r[3]
            }
            for r in reversed(rows)
        ]
    
    def clear_expired_short_term(self):
        """清理过期短期记忆"""
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        c.execute('''
            DELETE FROM short_term_memory 
            WHERE datetime(created_at, '+' || ttl_hours || ' hours') < datetime('now')
        ''')
        conn.commit()
        conn.close()
    
    # ==================== 长期记忆 ====================
    
    def save_long_term(self, user_id: str, category: str, content: Dict, 
                       confidence: float = 1.0) -> str:
        """
        保存长期记忆，自动计算向量嵌入用于语义检索
        例如：{"preference": "chart_type", "value": "funnel", "context": "运营总监常用"}
        """
        record_id = hashlib.md5(f"{user_id}:{category}:{json.dumps(content, sort_keys=True)}".encode()).hexdigest()
        text_repr = f"{category}: {json.dumps(content, ensure_ascii=False)}"
        embedding = self.encoder.encode(text_repr).astype(np.float32).tobytes()
        
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        c.execute('''
            INSERT OR REPLACE INTO long_term_memory 
            (id, user_id, category, content, embedding, confidence, updated_at, access_count)
            VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP, COALESCE(
                (SELECT access_count FROM long_term_memory WHERE id = ?), 0
            ))
        ''', (record_id, user_id, category, json.dumps(content, ensure_ascii=False), 
              embedding, confidence, record_id))
        conn.commit()
        conn.close()
        return record_id
    
    def recall_long_term(self, user_id: str, query: str, category: Optional[str] = None,
                        top_k: int = 5) -> List[Dict]:
        """
        基于语义相似度检索用户长期记忆
        例如 query="销售额图表偏好" → 返回该用户偏好的图表类型
        """
        query_vec = self.encoder.encode(query).astype(np.float32)
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        
        if category:
            c.execute('SELECT id, content, embedding, confidence FROM long_term_memory WHERE user_id = ? AND category = ?', 
                     (user_id, category))
        else:
            c.execute('SELECT id, content, embedding, confidence FROM long_term_memory WHERE user_id = ?', 
                     (user_id,))
        
        results = []
        for row in c.fetchall():
            mem_vec = np.frombuffer(row[2], dtype=np.float32)
            similarity = float(np.dot(query_vec, mem_vec) / (np.linalg.norm(query_vec) * np.linalg.norm(mem_vec)))
            results.append({
                "id": row[0],
                "content": json.loads(row[1]),
                "confidence": row[3],
                "similarity": similarity
            })
        
        conn.close()
        results.sort(key=lambda x: x["similarity"], reverse=True)
        return results[:top_k]
    
    def increment_access(self, memory_id: str):
        """增加访问计数，用于记忆强化"""
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        c.execute('UPDATE long_term_memory SET access_count = access_count + 1 WHERE id = ?', (memory_id,))
        conn.commit()
        conn.close()
    
    # ==================== 技能记忆 ====================
    
    def save_skill(self, skill_name: str, skill_type: str, description: str,
                   trigger_patterns: List[str], workflow: Dict, created_by: str) -> str:
        """
        沉淀技能记忆。例如：
        skill_name="月度经营分析SOP"
        trigger_patterns=["月度报告", "经营分析", "月报"]
        workflow={"steps": [...], "agents_involved": ["nl2sql", "visualization", "report"]}
        """
        skill_id = hashlib.md5(skill_name.encode()).hexdigest()
        text_repr = f"{skill_name}: {description}: {', '.join(trigger_patterns)}"
        embedding = self.encoder.encode(text_repr).astype(np.float32).tobytes()
        
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        c.execute('''
            INSERT OR REPLACE INTO skill_memory 
            (id, skill_name, skill_type, description, trigger_patterns, workflow, created_by, embedding)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ''', (skill_id, skill_name, skill_type, description,
              json.dumps(trigger_patterns, ensure_ascii=False),
              json.dumps(workflow, ensure_ascii=False),
              created_by, embedding))
        conn.commit()
        conn.close()
        return skill_id
    
    def match_skill(self, query: str, min_similarity: float = 0.75) -> Optional[Dict]:
        """
        根据用户问题匹配最佳技能，用于 Agent 快速路由
        """
        query_vec = self.encoder.encode(query).astype(np.float32)
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        c.execute('SELECT id, skill_name, skill_type, description, trigger_patterns, workflow, success_rate, usage_count, embedding FROM skill_memory WHERE is_active = 1')
        
        best_match = None
        best_score = min_similarity
        
        for row in c.fetchall():
            if row[8] is None:
                continue
            skill_vec = np.frombuffer(row[8], dtype=np.float32)
            sim = float(np.dot(query_vec, skill_vec) / (np.linalg.norm(query_vec) * np.linalg.norm(skill_vec)))
            if sim > best_score:
                best_score = sim
                best_match = {
                    "id": row[0],
                    "skill_name": row[1],
                    "skill_type": row[2],
                    "description": row[3],
                    "trigger_patterns": json.loads(row[4]),
                    "workflow": json.loads(row[5]),
                    "success_rate": row[6],
                    "usage_count": row[7],
                    "similarity": sim
                }
        
        conn.close()
        return best_match
    
    def update_skill_feedback(self, skill_id: str, success: bool):
        """根据执行结果更新技能成功率（自进化核心）"""
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        c.execute('SELECT success_rate, usage_count FROM skill_memory WHERE id = ?', (skill_id,))
        row = c.fetchone()
        if row:
            old_rate, count = row
            new_count = count + 1
            new_rate = (old_rate * count + (1.0 if success else 0.0)) / new_count
            c.execute('UPDATE skill_memory SET success_rate = ?, usage_count = ? WHERE id = ?',
                     (new_rate, new_count, skill_id))
            conn.commit()
        conn.close()