"""
全局配置：环境变量与默认参数，供各模块读取。
不依赖 pydantic-settings，避免与旧版 pydantic 组合冲突。
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache


def _bool_env(key: str, default: bool) -> bool:
    v = os.environ.get(key)
    if v is None:
        return default
    return v.strip().lower() in ("1", "true", "yes", "on")


@dataclass(frozen=True)
class Settings:
    """应用级设置，环境变量前缀 HERMES_。"""

    app_name: str
    debug: bool
    llm_api_base: str
    llm_api_key: str


@lru_cache
def get_settings() -> Settings:
    """解析环境变量并缓存。"""
    return Settings(
        app_name=os.environ.get("HERMES_APP_NAME", "Hermes Data Platform"),
        debug=_bool_env("HERMES_DEBUG", False),
        llm_api_base=os.environ.get("HERMES_LLM_API_BASE", ""),
        llm_api_key=os.environ.get("HERMES_LLM_API_KEY", ""),
    )
