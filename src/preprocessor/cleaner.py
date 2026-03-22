"""数据清洗模块 - 去重、空值处理、异常值过滤"""

from typing import Optional, List, Tuple
import pandas as pd
import numpy as np

from ..utils import detect_timestamp_column


class DataCleaner:
    """数据清洗器"""

    def __init__(
        self,
        df: pd.DataFrame,
        timestamp_column: Optional[str] = None,
        record_id_column: Optional[str] = None
    ):
        """
        初始化数据清洗器

        Args:
            df: 待清洗的 DataFrame
            timestamp_column: 时间戳列名（可选，会自动检测）
            record_id_column: 病历记录ID列名（用于去重，可选）
        """
        self.df = df.copy()
        self.timestamp_column = timestamp_column or detect_timestamp_column(df)
        self.record_id_column = record_id_column

    def remove_duplicates(self, keep: str = "first") -> Tuple[pd.DataFrame, int]:
        """
        删除重复记录

        Args:
            keep: 保留策略，'first' 保留第一条，'last' 保留最后一条，False 删除所有重复

        Returns:
            (清洗后的 DataFrame, 删除的重复记录数)
        """
        original_count = len(self.df)

        # 同时使用 record_id 和 timestamp 进行去重，以保留同一记录的时间线
        # 例如：同一 record_id 的多条编辑记录应该全部保留
        dedup_columns = []
        if self.record_id_column and self.record_id_column in self.df.columns:
            dedup_columns.append(self.record_id_column)
        if self.timestamp_column and self.timestamp_column in self.df.columns:
            dedup_columns.append(self.timestamp_column)

        if len(dedup_columns) >= 2:
            # 按 record_id + timestamp 组合去重，保留所有不同的编辑时间点
            self.df = self.df.drop_duplicates(subset=dedup_columns, keep=keep)
        elif self.record_id_column and self.record_id_column in self.df.columns:
            # 只有 record_id 时，按 record_id 去重
            self.df = self.df.drop_duplicates(subset=[self.record_id_column], keep=keep)
        elif self.timestamp_column and self.timestamp_column in self.df.columns:
            # 只有 timestamp 时，按 timestamp 去重
            self.df = self.df.drop_duplicates(subset=[self.timestamp_column], keep=keep)
        else:
            # 全行去重
            self.df = self.df.drop_duplicates(keep=keep)

        removed_count = original_count - len(self.df)
        return self.df, removed_count

    def handle_missing_values(
        self,
        strategy: str = "drop",
        fill_value: Optional[any] = None,
        columns: Optional[List[str]] = None
    ) -> Tuple[pd.DataFrame, dict]:
        """
        处理缺失值

        Args:
            strategy: 处理策略
                - 'drop': 删除包含缺失值的行
                - 'fill': 使用 fill_value 填充
                - 'forward': 前向填充
                - 'backward': 后向填充
            fill_value: 填充值（当 strategy='fill' 时使用）
            columns: 指定要处理的列（None 表示所有列）

        Returns:
            (清洗后的 DataFrame, 处理统计信息)
        """
        stats = {}

        if columns is None:
            columns = self.df.columns.tolist()

        original_count = len(self.df)

        if strategy == "drop":
            self.df = self.df.dropna(subset=columns)
        elif strategy == "fill":
            if fill_value is not None:
                self.df = self.df.fillna({col: fill_value for col in columns})
        elif strategy == "forward":
            self.df = self.df.ffill()
        elif strategy == "backward":
            self.df = self.df.bfill()

        stats["original_count"] = original_count
        stats["final_count"] = len(self.df)
        stats["removed_count"] = original_count - len(self.df)

        return self.df, stats

    def remove_outliers(
        self,
        column: str,
        method: str = "iqr",
        threshold: float = 1.5
    ) -> Tuple[pd.DataFrame, int]:
        """
        移除异常值

        Args:
            column: 要检查的列名
            method: 异常检测方法
                - 'iqr': 使用四分位距（IQR）方法
                - 'zscore': 使用 Z-score 方法
            threshold: 阈值
                - IQR 方法: multiplier of IQR (default 1.5)
                - Z-score 方法: Z-score threshold (default 3.0)

        Returns:
            (清洗后的 DataFrame, 删除的异常值数量)
        """
        if column not in self.df.columns:
            return self.df, 0

        original_count = len(self.df)
        numeric_col = pd.to_numeric(self.df[column], errors="coerce")

        if method == "iqr":
            Q1 = numeric_col.quantile(0.25)
            Q3 = numeric_col.quantile(0.75)
            IQR = Q3 - Q1
            lower_bound = Q1 - threshold * IQR
            upper_bound = Q3 + threshold * IQR
            mask = (numeric_col >= lower_bound) & (numeric_col <= upper_bound) | numeric_col.isna()
        elif method == "zscore":
            mean = numeric_col.mean()
            std = numeric_col.std()
            z_scores = np.abs((numeric_col - mean) / std)
            mask = (z_scores < threshold) | numeric_col.isna()
        else:
            mask = pd.Series([True] * len(self.df))

        self.df = self.df[mask]
        removed_count = original_count - len(self.df)

        return self.df, removed_count

    def remove_invalid_timestamps(self) -> Tuple[pd.DataFrame, int]:
        """
        删除无法解析为有效时间戳的行

        Returns:
            (清洗后的 DataFrame, 删除的无效记录数)
        """
        if self.timestamp_column is None or self.timestamp_column not in self.df.columns:
            return self.df, 0

        original_count = len(self.df)

        # 转换并标记无效时间戳
        self.df[self.timestamp_column] = pd.to_datetime(
            self.df[self.timestamp_column],
            errors="coerce"
        )

        # 删除 NaT 值
        self.df = self.df.dropna(subset=[self.timestamp_column])

        # 删除负数时间戳（如果原始值是数值类型）
        numeric_timestamps = pd.to_numeric(
            self.df[self.timestamp_column].astype("int64"),
            errors="coerce"
        )
        if numeric_timestamps.notna().any():
            self.df = self.df[numeric_timestamps >= 0]

        removed_count = original_count - len(self.df)
        return self.df, removed_count

    def remove_impossible_timestamps(
        self,
        min_year: int = 2000,
        max_year: int = 2030
    ) -> Tuple[pd.DataFrame, int]:
        """
        删除时间戳不可能的记录（如未来时间或太早的时间）

        Args:
            min_year: 最小允许年份
            max_year: 最大允许年份

        Returns:
            (清洗后的 DataFrame, 删除的记录数)
        """
        if self.timestamp_column is None or self.timestamp_column not in self.df.columns:
            return self.df, 0

        original_count = len(self.df)

        # 确保是 datetime 类型
        ts_col = pd.to_datetime(self.df[self.timestamp_column], errors="coerce")

        # 删除 NaT
        valid_mask = ts_col.notna()

        # 删除时间范围外的
        valid_mask &= (ts_col.dt.year >= min_year) & (ts_col.dt.year <= max_year)

        self.df = self.df[valid_mask]

        removed_count = original_count - len(self.df)
        return self.df, removed_count

    def clean(self) -> pd.DataFrame:
        """
        执行完整清洗流程

        Returns:
            清洗后的 DataFrame
        """
        # 1. 删除无效时间戳
        self.df, _ = self.remove_invalid_timestamps()

        # 2. 删除重复记录
        self.df, _ = self.remove_duplicates(keep="first")

        # 3. 删除时间戳不可能的记录
        self.df, _ = self.remove_impossible_timestamps()

        return self.df

    def get_summary(self) -> dict:
        """
        获取数据清洗摘要信息

        Returns:
            包含各项统计信息的字典
        """
        total_rows = len(self.df)

        summary = {
            "total_rows": total_rows,
            "timestamp_column": self.timestamp_column,
        }

        if self.timestamp_column and self.timestamp_column in self.df.columns:
            ts_col = self.df[self.timestamp_column]
            summary["null_timestamps"] = int(ts_col.isna().sum())
            summary["valid_timestamps"] = int(ts_col.notna().sum())

            if not ts_col.empty:
                ts_col_dt = pd.to_datetime(ts_col, errors="coerce")
                summary["min_timestamp"] = str(ts_col_dt.min())
                summary["max_timestamp"] = str(ts_col_dt.max())

        return summary
