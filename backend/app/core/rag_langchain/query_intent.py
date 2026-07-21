"""
问数意图粗分类：非数据类短句可走轻量回复，数据类问题进入强制工具/SQL 链路。
"""
from __future__ import annotations

import re
from typing import Tuple

_DATA_HINTS = re.compile(
    r"(查|统计|多少|几个|汇总|分组|排序|top|排名|占比|趋势|同比|环比|"
    r"select|where|from|join|表|字段|列|数据|记录|条数|金额|数量|平均|最大|最小)",
    re.IGNORECASE,
)
_CHITCHAT_ONLY = re.compile(
    r"^(你好|您好|在吗|谢谢|多谢|辛苦了|再见|拜拜|ok|好的|嗯|哦|哈喽|hi|hello)\s*[!！。.?？]*$",
    re.IGNORECASE,
)


def is_data_query_intent(question: str) -> Tuple[bool, str]:
    """
    Returns:
        (是否走完整问数/SQL 链路, 原因标签)
    """
    q = (question or "").strip()
    if not q:
        return False, "empty"
    if len(q) <= 6 and _CHITCHAT_ONLY.match(q):
        return False, "chitchat_short"
    if _DATA_HINTS.search(q):
        return True, "data_keywords"
    if len(q) >= 8:
        return True, "default_assume_data"
    return False, "ambiguous_short"
