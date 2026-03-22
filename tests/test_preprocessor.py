"""数据预处理模块单元测试"""

import pytest
from datetime import datetime, timedelta
from typing import Optional

import pandas as pd
import numpy as np

from src.preprocessor import DataCleaner, TimeParser, TimeNormalizer


class TestDataCleaner:
    """DataCleaner 测试类"""

    @pytest.fixture
    def sample_df(self):
        """创建测试用 DataFrame"""
        timestamps = pd.date_range("2024-01-01", periods=10, freq="1H")
        data = {
            "record_id": [f"R{i:03d}" for i in range(10)],
            "create_time": timestamps,
            "content": [f"内容{i}" for i in range(10)],
        }
        return pd.DataFrame(data)

    @pytest.fixture
    def df_with_duplicates(self):
        """创建包含重复记录的 DataFrame"""
        timestamps = pd.date_range("2024-01-01", periods=5, freq="1h")
        # 确保 create_time 也有 5 个元素，其中 R001 和 R002 有重复时间戳
        create_times = [timestamps[0], timestamps[1], timestamps[0], timestamps[3], timestamps[1]]
        data = {
            "record_id": ["R001", "R002", "R001", "R003", "R002"],
            "create_time": create_times,
            "content": ["A", "B", "A", "C", "B"],
        }
        return pd.DataFrame(data)

    @pytest.fixture
    def df_with_missing(self):
        """创建包含缺失值的 DataFrame"""
        timestamps = pd.date_range("2024-01-01", periods=5, freq="1H")
        data = {
            "record_id": ["R001", None, "R003", "R004", "R005"],
            "create_time": list(timestamps[:2]) + [None] + list(timestamps[3:]),
            "content": ["A", "B", None, "D", "E"],
        }
        return pd.DataFrame(data)

    def test_remove_duplicates_by_record_id(self, df_with_duplicates):
        """测试按记录ID去重"""
        cleaner = DataCleaner(df_with_duplicates, record_id_column="record_id")
        result, removed = cleaner.remove_duplicates(keep="first")

        assert len(result) == 3
        assert removed == 2
        assert list(result["record_id"]) == ["R001", "R002", "R003"]

    def test_remove_duplicates_by_timestamp(self, df_with_duplicates):
        """测试按时间戳去重"""
        cleaner = DataCleaner(df_with_duplicates, timestamp_column="create_time")
        result, removed = cleaner.remove_duplicates(keep="last")

        # 有2对重复时间戳: timestamps[0] 和 timestamps[1]，每对保留最后一个
        # 所以结果是 5 - 2 = 3 行
        assert len(result) == 3
        assert removed == 2

    def test_handle_missing_values_drop(self, df_with_missing):
        """测试删除缺失值策略"""
        cleaner = DataCleaner(df_with_missing)
        result, stats = cleaner.handle_missing_values(strategy="drop")

        # 默认情况下 dropna(subset=None) 会删除任何列包含 NaN 的行
        # df_with_missing 有 5 行，其中 row1(record_id=None) 和 row2(create_time=None) 会被删除
        assert len(result) == 3  # 剩下 3 行
        assert stats["removed_count"] == 2

    def test_handle_missing_values_fill(self, df_with_missing):
        """测试填充缺失值策略"""
        cleaner = DataCleaner(df_with_missing)
        result, stats = cleaner.handle_missing_values(
            strategy="fill",
            fill_value="UNKNOWN",
            columns=["record_id"]
        )

        assert len(result) == 5
        assert result.loc[1, "record_id"] == "UNKNOWN"
        assert result.loc[2, "content"] is None or pd.isna(result.loc[2, "content"])

    def test_remove_invalid_timestamps(self, sample_df):
        """测试删除无效时间戳"""
        df = sample_df.copy()
        df.loc[2, "create_time"] = "invalid-time"
        df.loc[4, "create_time"] = None

        cleaner = DataCleaner(df, timestamp_column="create_time")
        result, removed = cleaner.remove_invalid_timestamps()

        assert removed == 2
        assert len(result) == 8

    def test_remove_impossible_timestamps(self, sample_df):
        """测试删除不可能的时间戳"""
        df = sample_df.copy()
        # 添加一个太早的时间（1980年）
        old_date = datetime(1980, 1, 1, 0, 0, 0)
        df.loc[2, "create_time"] = old_date

        cleaner = DataCleaner(df, timestamp_column="create_time")
        result, removed = cleaner.remove_impossible_timestamps(min_year=2000)

        assert removed == 1  # 1980年太早，应被删除

        # 测试太晚的时间
        df2 = sample_df.copy()
        future_date = datetime.now() + timedelta(days=365 * 10)  # 10年后
        df2.loc[2, "create_time"] = future_date

        cleaner2 = DataCleaner(df2, timestamp_column="create_time")
        result2, removed2 = cleaner2.remove_impossible_timestamps(max_year=2030)
        assert removed2 == 1

    def test_clean_full_pipeline(self, df_with_duplicates):
        """测试完整清洗流程"""
        df = df_with_duplicates.copy()
        df.loc[3, "create_time"] = "invalid"

        cleaner = DataCleaner(df, timestamp_column="create_time")
        result = cleaner.clean()

        # 验证流程：先删无效时间戳，再去重
        assert len(result) >= 2

    def test_get_summary(self, sample_df):
        """测试获取清洗摘要"""
        cleaner = DataCleaner(sample_df, timestamp_column="create_time")
        summary = cleaner.get_summary()

        assert summary["total_rows"] == 10
        assert summary["timestamp_column"] == "create_time"
        assert summary["valid_timestamps"] == 10
        assert summary["null_timestamps"] == 0


class TestTimeParser:
    """TimeParser 测试类"""

    @pytest.fixture
    def parser(self):
        """创建 TimeParser 实例"""
        return TimeParser()

    def test_parse_datetime_object(self, parser):
        """测试解析 datetime 对象"""
        dt = datetime(2024, 1, 15, 10, 30, 0)
        result = parser.parse(dt)
        assert result == dt

    def test_parse_string_standard_format(self, parser):
        """测试解析标准格式字符串"""
        result = parser.parse("2024-01-15 10:30:00")
        assert result is not None
        assert result.year == 2024
        assert result.month == 1
        assert result.day == 15
        assert result.hour == 10
        assert result.minute == 30

    def test_parse_string_chinese_format(self, parser):
        """测试解析中文格式字符串"""
        result = parser.parse("2024年01月15日 10:30:00")
        assert result is not None
        assert result.year == 2024

    def test_parse_numeric_timestamp_seconds(self, parser):
        """测试解析秒级时间戳"""
        timestamp = 1705315800  # 2024-01-15 10:30:00 UTC
        result = parser.parse(timestamp)
        assert result is not None

    def test_parse_numeric_timestamp_milliseconds(self, parser):
        """测试解析毫秒级时间戳"""
        timestamp = 1705315800000  # 2024-01-15 10:30:00 UTC
        result = parser.parse(timestamp)
        assert result is not None

    def test_parse_invalid_value(self, parser):
        """测试解析无效值"""
        assert parser.parse("invalid") is None
        assert parser.parse(None) is None
        assert parser.parse(np.nan) is None

    def test_parse_series(self, parser):
        """测试解析 Series"""
        series = pd.Series(["2024-01-15 10:30:00", "2024-01-16 11:00:00", None])
        result = parser.parse_series(series)
        assert result[0] is not None
        assert pd.isna(result[2]) or result[2] is None

    def test_try_parse_formats(self, parser):
        """测试多格式解析"""
        dt, fmt = parser.try_parse_formats("2024-01-15 10:30:00")
        assert dt is not None
        assert fmt == "%Y-%m-%d %H:%M:%S"

        dt, fmt = parser.try_parse_formats("invalid")
        assert dt is None

    def test_parse_flexible(self, parser):
        """测试灵活解析"""
        # datetime 对象
        dt = datetime(2024, 1, 15)
        assert parser.parse_flexible(dt) == dt

        # 数字时间戳
        assert parser.parse_flexible(1705315800) is not None

        # 字符串
        assert parser.parse_flexible("2024-01-15") is not None

        # 无效值
        assert parser.parse_flexible("invalid") is None

    def test_batch_parse(self, parser):
        """测试批量解析"""
        values = ["2024-01-15", "invalid", "2024-01-16", None]
        results, failed = parser.batch_parse(values, skip_errors=True)

        assert results[0] is not None
        assert results[1] is None
        assert results[2] is not None
        assert results[3] is None
        assert failed == [1, 3]

    def test_batch_parse_raise_on_error(self, parser):
        """测试批量解析失败时抛出异常"""
        values = ["2024-01-15", "invalid"]

        with pytest.raises(ValueError):
            parser.batch_parse(values, skip_errors=False)

    def test_detect_format(self, parser):
        """测试格式检测"""
        series = pd.Series(["2024-01-15 10:30:00", "2024-01-16 11:00:00"])
        fmt = parser.detect_format(series)
        assert fmt == "%Y-%m-%d %H:%M:%S"

        numeric_series = pd.Series([1705315800, 1705402200])
        fmt = parser.detect_format(numeric_series)
        assert fmt == "timestamp"


class TestTimeNormalizer:
    """TimeNormalizer 测试类"""

    @pytest.fixture
    def normalizer(self):
        """创建 TimeNormalizer 实例"""
        return TimeNormalizer(target_timezone="Asia/Shanghai")

    def test_normalize_naive_datetime(self, normalizer):
        """测试归一化不带时区的 datetime"""
        dt = datetime(2024, 1, 15, 10, 30, 0)
        result = normalizer.normalize(dt)

        # 不带时区的 datetime 应该能正常处理
        assert result is not None

    def test_normalize_aware_datetime(self, normalizer):
        """测试归一化带时区的 datetime"""
        from datetime import timezone
        dt = datetime(2024, 1, 15, 10, 30, 0, tzinfo=timezone.utc)
        result = normalizer.normalize(dt)

        assert result is not None

    def test_normalize_none(self, normalizer):
        """测试归一化 None 值"""
        assert normalizer.normalize(None) is None

    def test_normalize_series(self, normalizer):
        """测试归一化 Series"""
        series = pd.Series([
            datetime(2024, 1, 15, 10, 30, 0),
            datetime(2024, 1, 16, 11, 0, 0),
            None
        ])
        result = normalizer.normalize_series(series)

        assert result[0] is not None
        # None values are preserved as-is in the Series
        assert pd.isna(result[2])

    def test_normalize_to_utc(self, normalizer):
        """测试转换为 UTC"""
        dt = datetime(2024, 1, 15, 10, 30, 0)
        result = normalizer.normalize_to_utc(dt)

        assert result is not None

    def test_normalize_to_local(self, normalizer):
        """测试转换为本地时区"""
        from datetime import timezone
        dt = datetime(2024, 1, 15, 10, 30, 0, tzinfo=timezone.utc)
        result = normalizer.normalize_to_local(dt)

        assert result is not None

    def test_get_utc_offset(self, normalizer):
        """测试获取 UTC 偏移量"""
        offset = normalizer.get_utc_offset()
        assert offset == 8  # Asia/Shanghai 是 UTC+8

    def test_batch_normalize(self, normalizer):
        """测试批量归一化"""
        timestamps = [
            datetime(2024, 1, 15, 10, 30, 0),
            datetime(2024, 1, 16, 11, 0, 0),
            None
        ]
        results = normalizer.batch_normalize(timestamps)

        assert results[0] is not None
        assert results[2] is None
        assert len(results) == 3


class TestPreprocessorIntegration:
    """预处理模块集成测试"""

    def test_full_preprocessing_pipeline(self):
        """测试完整预处理流程"""
        # 1. 准备原始数据
        timestamps = pd.date_range("2024-01-01", periods=10, freq="1H").tolist()
        timestamps[3] = "invalid-time"  # 添加无效时间戳
        timestamps[5] = None  # 添加 None

        data = {
            "record_id": [f"R{i:03d}" for i in range(10)],
            "create_time": timestamps,
            "content": [f"内容{i}" for i in range(10)],
        }
        df = pd.DataFrame(data)

        # 2. 清洗数据
        cleaner = DataCleaner(df, timestamp_column="create_time")
        df_cleaned = cleaner.clean()

        # 3. 解析时间
        parser = TimeParser()
        df_cleaned["parsed_time"] = parser.parse_series(df_cleaned["create_time"])

        # 4. 归一化时间
        normalizer = TimeNormalizer()
        df_cleaned["normalized_time"] = normalizer.normalize_series(df_cleaned["parsed_time"])

        # 验证结果
        assert df_cleaned is not None
        assert len(df_cleaned) > 0

    def test_preprocessor_with_real_timestamp_column(self):
        """测试使用真实时间戳列名的预处理"""
        timestamps = pd.date_range("2024-01-01", periods=5, freq="1H")

        # 使用多种可能的时间戳列名
        for col_name in ["create_time", "createTime", "书写时间", "timestamp"]:
            data = {
                col_name: timestamps,
                "content": [f"内容{i}" for i in range(5)],
            }
            df = pd.DataFrame(data)

            cleaner = DataCleaner(df)
            assert cleaner.timestamp_column == col_name

            df_cleaned = cleaner.clean()
            assert len(df_cleaned) == 5
