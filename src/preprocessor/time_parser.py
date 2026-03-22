"""时间解析模块 - 统一解析多种日期时间格式"""

from datetime import datetime, timezone
from typing import Optional, List, Tuple, Any

import pandas as pd

from ..utils import parse_timestamp as utils_parse_timestamp


class TimeParser:
    """时间解析器"""

    # 常见日期格式列表
    DATETIME_FORMATS = [
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M:%S.%f",
        "%Y-%m-%d %H:%M:%S.%f%z",
        "%Y-%m-%d %H:%M",
        "%Y/%m/%d %H:%M:%S",
        "%Y/%m/%d %H:%M:%S.%f",
        "%Y/%m/%d %H:%M",
        "%Y-%m-%d",
        "%Y/%m/%d",
        "%Y%m%d %H:%M:%S",
        "%Y%m%d%H:%M:%S",
        "%Y%m%d",
        "%d/%m/%Y %H:%M:%S",
        "%d/%m/%Y",
        "%m/%d/%Y %H:%M:%S",
        "%m/%d/%Y",
        "%Y年%m月%d日 %H:%M:%S",
        "%Y年%m月%d日 %H:%M",
        "%Y年%m月%d日",
        "%Y年%m月%d",
    ]

    def __init__(self, default_timezone: str = "Asia/Shanghai"):
        """
        初始化时间解析器

        Args:
            default_timezone: 默认时区（用于解析不带时区的时间戳）
        """
        self.default_timezone = default_timezone

    def parse(self, value: Any) -> Optional[datetime]:
        """
        解析单个时间值

        Args:
            value: 待解析的值（字符串、数字或 datetime 对象）

        Returns:
            解析后的 datetime 对象，解析失败返回 None
        """
        if pd.isna(value):
            return None

        if isinstance(value, datetime):
            return value

        if isinstance(value, str):
            parsed, _ = self.try_parse_formats(value)
            if parsed:
                return parsed

        return utils_parse_timestamp(value)

    def parse_series(self, series: pd.Series) -> pd.Series:
        """
        解析 Series 中的所有时间值

        Args:
            series: pandas Series

        Returns:
            解析后的 datetime Series
        """
        return series.apply(lambda x: self.parse(x))

    def try_parse_formats(self, value: str) -> Tuple[Optional[datetime], Optional[str]]:
        """
        尝试用多种格式解析时间字符串

        Args:
            value: 时间字符串

        Returns:
            (解析后的 datetime, 成功匹配的格式)
        """
        if not isinstance(value, str):
            return None, None

        value = value.strip()

        for fmt in self.DATETIME_FORMATS:
            try:
                parsed = datetime.strptime(value, fmt)
                return parsed, fmt
            except ValueError:
                continue

        return None, None

    def parse_flexible(self, value: Any) -> Optional[datetime]:
        """
        灵活解析时间值，尝试多种策略

        策略顺序：
        1. 如果已是 datetime 对象，直接返回
        2. 如果是数字，尝试作为时间戳解析
        3. 尝试字符串解析（常见格式）
        4. 尝试 pandas 自动解析

        Args:
            value: 待解析的值

        Returns:
            解析后的 datetime 对象，解析失败返回 None
        """
        if pd.isna(value):
            return None

        # 已经是 datetime
        if isinstance(value, datetime):
            return value

        # 数字类型（时间戳）
        if isinstance(value, (int, float)):
            return self._parse_numeric_timestamp(value)

        # 字符串类型
        if isinstance(value, str):
            return self._parse_string_timestamp(value)

        # 其他类型尝试 pandas 解析
        try:
            return pd.to_datetime(value).to_pydatetime()
        except Exception:
            return None

    def _parse_numeric_timestamp(self, value: float) -> Optional[datetime]:
        """解析数值类型的时间戳"""
        try:
            # 毫秒级时间戳
            if value > 1e12:
                return datetime.fromtimestamp(value / 1000, tz=self._get_tz())
            # 秒级时间戳
            return datetime.fromtimestamp(value, tz=self._get_tz())
        except (ValueError, OSError, OverflowError):
            return None

    def _parse_string_timestamp(self, value: str) -> Optional[datetime]:
        """解析字符串类型的时间戳"""
        value = value.strip()

        # 先尝试常见格式
        parsed, _ = self.try_parse_formats(value)
        if parsed:
            return parsed

        # 尝试 pandas 自动解析
        try:
            return pd.to_datetime(value).to_pydatetime()
        except Exception:
            return None

    def _get_tz(self):
        """获取默认时区"""
        try:
            import pytz
            return pytz.timezone(self.default_timezone)
        except ImportError:
            return timezone.utc

    def batch_parse(
        self,
        values: List[Any],
        skip_errors: bool = True
    ) -> Tuple[List[Optional[datetime]], List[int]]:
        """
        批量解析时间值

        Args:
            values: 待解析的值列表
            skip_errors: 是否跳过解析失败的值

        Returns:
            (解析结果列表, 失败索引列表)
        """
        results = []
        failed_indices = []

        for i, value in enumerate(values):
            parsed = self.parse_flexible(value)
            if parsed is None:
                failed_indices.append(i)
                if skip_errors:
                    results.append(None)
                else:
                    raise ValueError(f"无法解析索引 {i} 的时间值: {value}")
            else:
                results.append(parsed)

        return results, failed_indices

    def detect_format(self, series: pd.Series) -> Optional[str]:
        """
        检测 Series 中时间值的格式

        Args:
            series: pandas Series

        Returns:
            检测到的时间格式字符串，未检测到返回 None
        """
        sample = series.dropna().head(10)

        if len(sample) == 0:
            return None

        # 尝试从样本中检测格式
        for value in sample:
            if isinstance(value, str):
                _, fmt = self.try_parse_formats(value)
                if fmt:
                    return fmt

        # 检查是否是数值型时间戳
        if pd.api.types.is_numeric_dtype(series):
            return "timestamp"

        return None
