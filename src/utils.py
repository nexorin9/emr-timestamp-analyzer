"""通用工具函数模块"""

import re
from datetime import datetime
from pathlib import Path
from typing import Optional, List, Tuple, Any

import pandas as pd

from .config import config


def parse_timestamp(value: Any) -> Optional[datetime]:
    """
    解析多种日期时间格式

    Args:
        value: 待解析的值

    Returns:
        解析后的 datetime 对象，解析失败返回 None
    """
    if pd.isna(value):
        return None

    if isinstance(value, datetime):
        return value

    if isinstance(value, (int, float)):
        # 尝试作为时间戳解析
        try:
            return datetime.fromtimestamp(value)
        except (ValueError, OSError):
            try:
                return datetime.fromtimestamp(value / 1000)
            except (ValueError, OSError):
                return None

    # 尝试字符串解析
    str_value = str(value).strip()

    # 常见日期格式
    formats = [
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M:%S.%f",
        "%Y/%m/%d %H:%M:%S",
        "%Y/%m/%d %H:%M:%S.%f",
        "%Y-%m-%d",
        "%Y/%m/%d",
        "%Y%m%d %H:%M:%S",
        "%Y%m%d%H:%M:%S",
        "%d/%m/%Y %H:%M:%S",
        "%m/%d/%Y %H:%M:%S",
    ]

    for fmt in formats:
        try:
            return datetime.strptime(str_value, fmt)
        except ValueError:
            continue

    return None


def detect_timestamp_column(df: pd.DataFrame) -> Optional[str]:
    """
    自动检测时间戳列

    Args:
        df: pandas DataFrame

    Returns:
        时间戳列名，未检测到返回 None
    """
    for col in df.columns:
        col_lower = col.lower()
        # 检查列名是否匹配候选列表
        for candidate in config.TIMESTAMP_COLUMN_CANDIDATES:
            if candidate.lower() == col_lower:
                # 验证该列是否可以解析为日期
                sample = df[col].dropna().head(10)
                parsed_count = sum(1 for v in sample if parse_timestamp(v) is not None)
                if parsed_count / len(sample) > 0.5:
                    return col
                break

        # 检查数据类型是否为日期时间
        if pd.api.types.is_datetime64_any_dtype(df[col]):
            return col

    return None


def detect_file_type(file_path: str) -> str:
    """
    检测文件类型

    Args:
        file_path: 文件路径

    Returns:
        文件类型：csv, excel, json, jsonl, 或 unknown
    """
    path = Path(file_path)
    suffix = path.suffix.lower()

    if suffix == ".csv":
        return "csv"
    elif suffix in [".xlsx", ".xls"]:
        return "excel"
    elif suffix == ".json":
        return "json"
    elif suffix == ".jsonl":
        return "jsonl"
    else:
        return "unknown"


def validate_dataframe(df: pd.DataFrame) -> Tuple[bool, List[str]]:
    """
    验证 DataFrame 是否包含必要的数据

    Args:
        df: 待验证的 DataFrame

    Returns:
        (是否有效, 错误信息列表)
    """
    errors = []

    if df is None or df.empty:
        errors.append("数据为空")
        return False, errors

    # 检查是否包含时间戳列
    timestamp_col = detect_timestamp_column(df)
    if timestamp_col is None:
        errors.append("未检测到时间戳列")

    # 检查行数
    if len(df) < 2:
        errors.append("数据行数过少（少于2行），无法进行时间间隔分析")

    return len(errors) == 0, errors


def format_duration(seconds: float) -> str:
    """
    将秒数格式化为人类可读的时间字符串

    Args:
        seconds: 秒数

    Returns:
        格式化后的字符串，如 "2小时30分钟"
    """
    if seconds < 60:
        return f"{seconds:.0f}秒"
    elif seconds < 3600:
        minutes = seconds / 60
        return f"{minutes:.1f}分钟"
    elif seconds < 86400:
        hours = seconds / 3600
        return f"{hours:.1f}小时"
    else:
        days = seconds / 86400
        return f"{days:.1f}天"


def calculate_writing_speed(char_count: int, duration_seconds: float) -> float:
    """
    计算写作速度（字符/秒）

    Args:
        char_count: 字符数
        duration_seconds: 时长（秒）

    Returns:
        写作速度（字符/秒）
    """
    if duration_seconds <= 0:
        return 0.0
    return char_count / duration_seconds
