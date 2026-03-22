"""书写时长分析器单元测试"""

import pytest
from datetime import datetime, timedelta

import pandas as pd
import numpy as np

from src.analyzers.duration_analyzer import (
    DurationAnalyzer,
    DurationResult,
    DurationRecord,
)


class TestDurationAnalyzer:
    """DurationAnalyzer 测试类"""

    @pytest.fixture
    def normal_duration_data(self):
        """正常时长的病历数据"""
        base_time = datetime(2024, 1, 1, 8, 0, 0)
        return pd.DataFrame({
            "record_id": ["R001"] * 5,
            "timestamp": [base_time + timedelta(minutes=i * 10) for i in range(5)],
        })

    @pytest.fixture
    def short_duration_data(self):
        """异常短时长的病历数据（<5分钟）"""
        base_time = datetime(2024, 1, 1, 8, 0, 0)
        return pd.DataFrame({
            "record_id": ["R002"] * 3,
            "timestamp": [
                base_time,
                base_time + timedelta(seconds=30),
                base_time + timedelta(seconds=60),
            ],
        })

    @pytest.fixture
    def long_duration_data(self):
        """正常长时长的病历数据"""
        base_time = datetime(2024, 1, 1, 8, 0, 0)
        return pd.DataFrame({
            "record_id": ["R003"] * 3,
            "timestamp": [
                base_time,
                base_time + timedelta(hours=1),
                base_time + timedelta(hours=2),
            ],
        })

    @pytest.fixture
    def multi_record_data(self):
        """多记录病历数据"""
        records = []
        base_time = datetime(2024, 1, 1, 8, 0, 0)

        # 正常记录 R001 - 60分钟
        for i in range(4):
            records.append({
                "record_id": "R001",
                "timestamp": base_time + timedelta(minutes=i * 20)
            })

        # 异常短记录 R002 - 1分钟
        records.append({"record_id": "R002", "timestamp": base_time})
        records.append({"record_id": "R002", "timestamp": base_time + timedelta(seconds=60)})

        # 长记录 R003 - 4小时
        records.append({"record_id": "R003", "timestamp": base_time})
        records.append({"record_id": "R003", "timestamp": base_time + timedelta(hours=4)})

        return pd.DataFrame(records)

    @pytest.fixture
    def data_with_char_count(self):
        """包含字数数据的病历"""
        base_time = datetime(2024, 1, 1, 8, 0, 0)
        return pd.DataFrame({
            "record_id": ["R001"] * 3,
            "timestamp": [base_time, base_time + timedelta(minutes=30), base_time + timedelta(minutes=60)],
            "char_count": [2000, 2000, 2000],  # 2000字病历用时60分钟
        })

    @pytest.fixture
    def fast_writing_data(self):
        """异常快写作速度的数据"""
        base_time = datetime(2024, 1, 1, 8, 0, 0)
        return pd.DataFrame({
            "record_id": ["R001"] * 2,
            "timestamp": [base_time, base_time + timedelta(minutes=1)],
            "char_count": [5000, 5000],  # 5000字1分钟完成，极不合理
        })

    # ===== 基本功能测试 =====

    def test_analyze_normal_duration(self, normal_duration_data):
        """测试分析正常时长数据"""
        analyzer = DurationAnalyzer(
            normal_duration_data,
            timestamp_column="timestamp",
            record_id_column="record_id"
        )
        result = analyzer.analyze()

        assert isinstance(result, DurationResult)
        assert len(result.records) == 1

        record = result.records[0]
        # 40分钟 = 2400秒
        assert record.total_duration == 2400.0
        assert record.anomaly_score < 0.3  # 正常数据应该低分

    def test_analyze_short_duration(self, short_duration_data):
        """测试分析异常短时长数据"""
        analyzer = DurationAnalyzer(
            short_duration_data,
            timestamp_column="timestamp",
            record_id_column="record_id"
        )
        result = analyzer.analyze()

        assert len(result.records) == 1
        record = result.records[0]

        # 60秒，远低于5分钟阈值
        assert record.total_duration == 60.0
        assert record.is_too_short is True
        assert record.anomaly_score > 0.3

    def test_analyze_long_duration(self, long_duration_data):
        """测试分析正常长时长数据"""
        analyzer = DurationAnalyzer(
            long_duration_data,
            timestamp_column="timestamp",
            record_id_column="record_id"
        )
        result = analyzer.analyze()

        record = result.records[0]
        # 2小时 = 7200秒
        assert record.total_duration == 7200.0
        assert record.is_too_short is False
        assert record.anomaly_score < 0.3

    def test_analyze_multi_records(self, multi_record_data):
        """测试多记录分析"""
        analyzer = DurationAnalyzer(
            multi_record_data,
            timestamp_column="timestamp",
            record_id_column="record_id"
        )
        result = analyzer.analyze()

        assert len(result.records) == 3

        # 找到 R002（异常短）
        r002 = next(r for r in result.records if r.record_id == "R002")
        assert r002.is_too_short is True
        assert r002.anomaly_score > 0.3

    # ===== 字数与写作速度测试 =====

    def test_writing_speed_calculation(self, data_with_char_count):
        """测试写作速度计算"""
        analyzer = DurationAnalyzer(
            data_with_char_count,
            timestamp_column="timestamp",
            record_id_column="record_id",
            char_count_column="char_count"
        )
        result = analyzer.analyze()

        record = result.records[0]
        # 2000字 / 3600秒 ≈ 0.56 字符/秒
        assert record.writing_speed is not None
        assert record.char_count == 2000
        # 时长1小时，速度应该很慢（正常范围）

    def test_fast_writing_speed_anomaly(self, fast_writing_data):
        """测试异常快写作速度检测"""
        analyzer = DurationAnalyzer(
            fast_writing_data,
            timestamp_column="timestamp",
            record_id_column="record_id",
            char_count_column="char_count"
        )
        result = analyzer.analyze()

        record = result.records[0]
        # 5000字 / 60秒 ≈ 83 字符/秒，异常快
        assert record.writing_speed is not None
        assert record.writing_speed > 50  # 超过异常快阈值
        assert record.anomaly_score > 0.3

    # ===== 基线对比测试 =====

    def test_baseline_comparison(self):
        """测试与基线对比功能"""
        # 创建一份手术记录（通过record_id推断类型）
        base_time = datetime(2024, 1, 1, 8, 0, 0)
        df = pd.DataFrame({
            "record_id": ["手术记录_R001"] * 2,
            "timestamp": [base_time, base_time + timedelta(seconds=30)],
        })

        analyzer = DurationAnalyzer(
            df,
            timestamp_column="timestamp",
            record_id_column="record_id"
        )
        result = analyzer.analyze()

        record = result.records[0]
        # 手术记录基线20分钟，30秒远低于基线
        assert record.is_too_short_baseline is True

    def test_no_baseline_for_unknown_type(self):
        """测试未知类型病历使用默认基线"""
        base_time = datetime(2024, 1, 1, 8, 0, 0)
        df = pd.DataFrame({
            "record_id": ["XYZ123"] * 2,
            "timestamp": [base_time, base_time + timedelta(seconds=30)],
        })

        analyzer = DurationAnalyzer(
            df,
            timestamp_column="timestamp",
            record_id_column="record_id"
        )
        result = analyzer.analyze()

        record = result.records[0]
        # 默认基线10分钟，30秒远低于基线
        assert record.is_too_short_baseline is True

    # ===== 自定义阈值测试 =====

    def test_custom_min_threshold(self, short_duration_data):
        """测试自定义最小时长阈值"""
        analyzer = DurationAnalyzer(
            short_duration_data,
            timestamp_column="timestamp",
            record_id_column="record_id",
            min_duration_threshold=10.0  # 10秒阈值
        )
        result = analyzer.analyze()

        record = result.records[0]
        # 60秒 > 10秒阈值，不算过短
        assert record.is_too_short is False

    # ===== 辅助方法测试 =====

    def test_get_anomaly_records(self, multi_record_data):
        """测试获取异常记录"""
        analyzer = DurationAnalyzer(
            multi_record_data,
            timestamp_column="timestamp",
            record_id_column="record_id"
        )

        anomaly_records = analyzer.get_anomaly_records()
        assert len(anomaly_records) >= 1

        high_threshold_records = analyzer.get_anomaly_records(threshold=0.9)
        assert len(high_threshold_records) <= len(anomaly_records)

    def test_to_dataframe(self, multi_record_data):
        """测试结果转换为DataFrame"""
        analyzer = DurationAnalyzer(
            multi_record_data,
            timestamp_column="timestamp",
            record_id_column="record_id"
        )

        df = analyzer.to_dataframe()

        assert isinstance(df, pd.DataFrame)
        assert "record_id" in df.columns
        assert "anomaly_score" in df.columns
        assert "total_duration" in df.columns
        assert "duration_formatted" in df.columns
        assert len(df) == 3

    # ===== 边界条件测试 =====

    def test_single_timestamp(self):
        """测试单条时间戳（无法计算时长）"""
        df = pd.DataFrame({
            "record_id": ["R001"],
            "timestamp": [datetime(2024, 1, 1, 8, 0, 0)],
        })

        analyzer = DurationAnalyzer(
            df,
            timestamp_column="timestamp",
            record_id_column="record_id"
        )
        result = analyzer.analyze()

        assert len(result.records) == 1
        record = result.records[0]
        assert record.total_duration == 0.0
        assert record.anomaly_score == 0.0

    def test_empty_dataframe(self):
        """测试空DataFrame"""
        df = pd.DataFrame(columns=["record_id", "timestamp"])

        analyzer = DurationAnalyzer(
            df,
            timestamp_column="timestamp",
            record_id_column="record_id"
        )
        result = analyzer.analyze()

        assert len(result.records) == 0
        assert result.overall_anomaly_score == 0.0

    def test_no_record_id_column(self, normal_duration_data):
        """测试无record_id列（全局分析）"""
        df = normal_duration_data.drop(columns=["record_id"])

        analyzer = DurationAnalyzer(
            df,
            timestamp_column="timestamp"
        )
        result = analyzer.analyze()

        assert len(result.records) == 1
        assert result.records[0].record_id == "single_record"

    def test_missing_timestamp_column(self):
        """测试缺少时间戳列"""
        df = pd.DataFrame({
            "record_id": ["R001", "R002"],
            "value": [1, 2],
        })

        analyzer = DurationAnalyzer(
            df,
            timestamp_column="timestamp",
            record_id_column="record_id"
        )
        result = analyzer.analyze()

        assert "error" in result.summary

    def test_no_char_count_column(self, normal_duration_data):
        """测试无字数列的情况"""
        analyzer = DurationAnalyzer(
            normal_duration_data,
            timestamp_column="timestamp",
            record_id_column="record_id",
            char_count_column="char_count"  # 列不存在
        )
        result = analyzer.analyze()

        record = result.records[0]
        assert record.char_count is None
        assert record.writing_speed is None

    # ===== 分数计算测试 =====

    def test_extreme_short_duration_penalty(self):
        """测试极端短时长的惩罚"""
        base_time = datetime(2024, 1, 1, 8, 0, 0)
        df = pd.DataFrame({
            "record_id": ["R001"] * 2,
            "timestamp": [base_time, base_time + timedelta(seconds=5)],
        })

        analyzer = DurationAnalyzer(
            df,
            timestamp_column="timestamp",
            record_id_column="record_id"
        )
        result = analyzer.analyze()

        record = result.records[0]
        # 5秒，极端短
        assert record.is_too_short is True
        assert record.anomaly_score > 0.5

    def test_duration_formatted_output(self, normal_duration_data):
        """测试格式化时长输出"""
        analyzer = DurationAnalyzer(
            normal_duration_data,
            timestamp_column="timestamp",
            record_id_column="record_id"
        )
        result = analyzer.analyze()

        record = result.records[0]
        # 40分钟 = 2400秒
        assert "40.0分钟" in record.duration_formatted or "2400" in record.duration_formatted


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
