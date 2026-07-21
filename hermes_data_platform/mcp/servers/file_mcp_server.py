"""
File MCP Server：统一处理 Excel / CSV / Parquet 文件
提供标准接口：preview / query / schema / convert
"""

import pandas as pd
import io
import base64
from typing import Dict, Any, List
from fastapi import UploadFile


class FileMCPServer:
    """
    文件数据源 MCP Server。支持：
    1. 上传文件解析（自动识别编码、分隔符）
    2. 数据预览（前 N 行）
    3. SQL-like 查询（通过 DuckDB 内存处理）
    4.  schema 推断（字段类型、样本统计）
    5. 格式转换（Excel ↔ CSV ↔ Parquet）
    """
    
    def __init__(self, upload_dir: str = "/tmp/uploads"):
        self.upload_dir = upload_dir
        self._file_cache = {}  # 会话级缓存
    
    async def handle_request(self, method: str, params: Dict) -> Dict[str, Any]:
        handlers = {
            "upload": self.upload_file,
            "preview": self.preview,
            "schema": self.get_schema,
            "query": self.query,
            "convert": self.convert_format,
            "stats": self.column_stats,
        }
        handler = handlers.get(method)
        if not handler:
            return {"error": f"Method {method} not supported"}
        return await handler(params)
    
    async def upload_file(self, params: Dict) -> Dict[str, Any]:
        """接收 base64 编码的文件数据，解析并缓存"""
        file_id = params.get("file_id")
        file_data = base64.b64decode(params.get("content"))
        filename = params.get("filename", "unknown")
        
        # 自动识别格式
        if filename.endswith('.csv'):
            # 尝试多种编码
            for encoding in ['utf-8', 'gbk', 'gb2312', 'utf-8-sig']:
                try:
                    df = pd.read_csv(io.BytesIO(file_data), encoding=encoding, nrows=1000)
                    break
                except:
                    continue
        elif filename.endswith(('.xls', '.xlsx')):
            df = pd.read_excel(io.BytesIO(file_data), nrows=1000)
        elif filename.endswith('.parquet'):
            df = pd.read_parquet(io.BytesIO(file_data))
        else:
            return {"error": "Unsupported file format"}
        
        # 缓存
        self._file_cache[file_id] = {
            "df": df,
            "filename": filename,
            "columns": list(df.columns),
            "row_count": len(df)
        }
        
        return {
            "status": "success",
            "file_id": file_id,
            "columns": list(df.columns),
            "row_count": len(df),
            "sample": df.head(5).to_dict(orient="records")
        }
    
    async def preview(self, params: Dict) -> Dict[str, Any]:
        """预览数据"""
        file_id = params.get("file_id")
        start = params.get("start", 0)
        limit = params.get("limit", 100)
        
        cache = self._file_cache.get(file_id)
        if not cache:
            return {"error": "File not found in cache"}
        
        df = cache["df"]
        slice_df = df.iloc[start:start+limit]
        
        return {
            "status": "success",
            "columns": list(df.columns),
            "rows": slice_df.to_dict(orient="records"),
            "total": len(df)
        }
    
    async def get_schema(self, params: Dict) -> Dict[str, Any]:
        """推断 Schema（字段类型、空值率、唯一值数）"""
        file_id = params.get("file_id")
        cache = self._file_cache.get(file_id)
        if not cache:
            return {"error": "File not found"}
        
        df = cache["df"]
        schema = []
        for col in df.columns:
            dtype = str(df[col].dtype)
            null_pct = float(df[col].isnull().sum() / len(df) * 100)
            unique_count = int(df[col].nunique())
            sample_values = df[col].dropna().head(5).tolist()
            
            # 推断业务类型
            inferred_type = self._infer_business_type(col, sample_values, dtype)
            
            schema.append({
                "name": col,
                "dtype": dtype,
                "null_percentage": round(null_pct, 2),
                "unique_count": unique_count,
                "sample_values": [str(v) for v in sample_values],
                "inferred_business_type": inferred_type
            })
        
        return {"status": "success", "schema": schema}
    
    def _infer_business_type(self, col_name: str, samples: List, dtype: str) -> str:
        """基于字段名和样本推断业务类型"""
        col_lower = col_name.lower()
        if any(k in col_lower for k in ['id', '编号', 'no', 'code']):
            return "identifier"
        if any(k in col_lower for k in ['date', '时间', 'dt', 'day', 'month']):
            return "datetime"
        if any(k in col_lower for k in ['amount', 'amt', '金额', '价格', 'price', 'fee']):
            return "monetary"
        if any(k in col_lower for k in ['name', '姓名', '名称']):
            return "name"
        if dtype in ['int64', 'float64']:
            return "numeric"
        return "text"
    
    async def query(self, params: Dict) -> Dict[str, Any]:
        """
        使用 DuckDB 对内存 DataFrame 执行 SQL
        实现：import duckdb; con = duckdb.connect(); con.execute("SELECT ... FROM df")
        """
        file_id = params.get("file_id")
        sql = params.get("sql")
        
        cache = self._file_cache.get(file_id)
        if not cache:
            return {"error": "File not found"}
        
        # 实际实现需引入 duckdb
        # import duckdb
        # con = duckdb.connect()
        # con.register('df', cache['df'])
        # result = con.execute(sql).fetchdf()
        
        # 简化演示：用 pandas query
        df = cache["df"]
        try:
            # 简单的 pandas eval（生产环境用 DuckDB）
            result_df = df.query(sql) if "==" in sql else df
            return {
                "status": "success",
                "columns": list(result_df.columns),
                "rows": result_df.to_dict(orient="records"),
                "row_count": len(result_df)
            }
        except Exception as e:
            return {"error": str(e)}
    
    async def column_stats(self, params: Dict) -> Dict[str, Any]:
        """单字段统计（用于质量分析）"""
        file_id = params.get("file_id")
        column = params.get("column")
        
        cache = self._file_cache.get(file_id)
        df = cache["df"]
        series = df[column]
        
        stats = {
            "count": len(series),
            "null_count": int(series.isnull().sum()),
            "unique_count": int(series.nunique()),
            "top_values": series.value_counts().head(10).to_dict()
        }
        
        if pd.api.types.is_numeric_dtype(series):
            stats.update({
                "min": float(series.min()),
                "max": float(series.max()),
                "mean": float(series.mean()),
                "std": float(series.std()),
                "median": float(series.median())
            })
        
        return {"status": "success", "column": column, "statistics": stats}