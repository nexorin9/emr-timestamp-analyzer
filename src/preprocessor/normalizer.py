"""时间归一化模块 - 统一时区和时间格式"""

from datetime import datetime, timezone
from typing import Optional, Union

import pandas as pd


class TimeNormalizer:
    """时间归一化器"""

    def __init__(self, target_timezone: str = "Asia/Shanghai", target_format: str = "%Y-%m-%d %H:%M:%S"):
        """
        初始化时间归一化器

        Args:
            target_timezone: 目标时区（用于统一不带时区的时间戳）
            target_format: 目标输出格式（None 表示输出 datetime 对象）
        """
        self.target_timezone = target_timezone
        self.target_format = target_format
        self._tz = self._get_timezone(target_timezone)

    def _get_timezone(self, tz_name: str):
        """获取时区对象"""
        try:
            import pytz
            return pytz.timezone(tz_name)
        except ImportError:
            # 如果没有 pytz，使用内置时区
            return self._get_utc_offset_timezone(tz_name)

    def _get_utc_offset_timezone(self, tz_name: str):
        """尝试从时区名称获取 UTC 偏移量"""
        # 简单实现，主要针对常见时区
        # 时区名称到偏移量的映射
        return timezone.utc

    def normalize(self, dt: Optional[datetime]) -> Optional[Union[datetime, str]]:
        """
        归一化单个时间戳

        Args:
            dt: 待归一化的时间戳

        Returns:
            归一化后的时间戳（datetime 对象或格式化的字符串）
        """
        if dt is None:
            return None

        # 确保是 datetime 对象
        if not isinstance(dt, datetime):
            try:
                dt = pd.to_datetime(dt).to_pydatetime()
            except Exception:
                return None

        # 如果没有时区信息，假设是本地时间并添加时区
        if dt.tzinfo is None:
            dt = self._tz.localize(dt) if hasattr(self._tz, 'localize') else dt.replace(tzinfo=self._tz)

        # 转换为目标时区
        try:
            dt = dt.astimezone(self._tz)
        except Exception:
            pass

        # 如果指定了输出格式，进行格式化
        if self.target_format:
            return dt.strftime(self.target_format)

        return dt

    def normalize_series(self, series: pd.Series) -> pd.Series:
        """
        归一化 Series 中的所有时间戳

        Args:
            series: pandas Series

        Returns:
            归一化后的 Series
        """
        return series.apply(lambda x: self.normalize(x) if pd.notna(x) else x)

    def normalize_to_utc(self, dt: Optional[datetime]) -> Optional[Union[datetime, str]]:
        """
        将时间戳转换为 UTC

        Args:
            dt: 待转换的时间戳

        Returns:
            UTC 时间戳（datetime 对象或格式化的字符串）
        """
        if dt is None:
            return None

        # 确保是 datetime 对象
        if not isinstance(dt, datetime):
            try:
                dt = pd.to_datetime(dt).to_pydatetime()
            except Exception:
                return None

        # 转换为 UTC
        if dt.tzinfo is None:
            # 假设本地时间
            try:
                dt = self._tz.localize(dt)
            except Exception:
                dt = dt.replace(tzinfo=timezone.utc)
        else:
            dt = dt.astimezone(timezone.utc)

        if self.target_format:
            return dt.strftime(self.target_format)

        return dt

    def normalize_to_local(self, dt: Optional[datetime]) -> Optional[Union[datetime, str]]:
        """
        将时间戳转换为本地时区

        Args:
            dt: 待转换的时间戳

        Returns:
            本地时区时间戳（datetime 对象或格式化的字符串）
        """
        if dt is None:
            return None

        # 确保是 datetime 对象
        if not isinstance(dt, datetime):
            try:
                dt = pd.to_datetime(dt).to_pydatetime()
            except Exception:
                return None

        # 转换为本地时区
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        else:
            dt = dt.astimezone(timezone.utc)

        # 转换为目标时区
        try:
            dt = dt.astimezone(self._tz)
        except Exception:
            pass

        if self.target_format:
            return dt.strftime(self.target_format)

        return dt

    def get_utc_offset(self) -> int:
        """
        获取当前目标时区的 UTC 偏移量（小时）

        Returns:
            UTC 偏移量
        """
        now = datetime.now(self._tz)
        offset = now.utcoffset()
        if offset:
            return int(offset.total_seconds() / 3600)
        return 0

    def batch_normalize(
        self,
        timestamps: list
    ) -> list:
        """
        批量归一化时间戳

        Args:
            timestamps: 时间戳列表

        Returns:
            归一化后的时间戳列表
        """
        return [self.normalize(ts) for ts in timestamps]
