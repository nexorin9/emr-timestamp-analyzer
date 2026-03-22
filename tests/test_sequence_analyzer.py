"""操作序列分析器单元测试"""

import pytest
from datetime import datetime, timedelta

import pandas as pd
import numpy as np

from src.analyzers.sequence_analyzer import (
    SequenceAnalyzer,
    SequenceResult,
    SequenceRecord,
    AnomalyLevel,
)


class TestSequenceAnalyzer:
    """SequenceAnalyzer 测试类"""

    @pytest.fixture
    def normal_sequence(self):
        """正常操作序列数据（无快速连续保存）"""
        base_time = datetime(2024, 1, 1, 8, 0, 0)
        timestamps = [base_time + timedelta(minutes=i) for i in range(1, 11)]
        return pd.DataFrame({
            "record_id": ["R001"] * 10,
            "timestamp": timestamps,
            "operation_type": ["save"] * 10,
        })

    @pytest.fixture
    def rapid_save_sequence(self):
        """包含连续快速保存的操作序列"""
        base_time = datetime(2024, 1, 1, 8, 0, 0)
        timestamps = [
            base_time,
            base_time + timedelta(seconds=2),   # 快速保存
            base_time + timedelta(seconds=4),   # 快速保存
            base_time + timedelta(seconds=6),   # 快速保存
            base_time + timedelta(minutes=30),
            base_time + timedelta(minutes=31),
            base_time + timedelta(minutes=32),
        ]
        return pd.DataFrame({
            "record_id": ["R002"] * 7,
            "timestamp": timestamps,
            "operation_type": ["save"] * 7,
        })

    @pytest.fixture
    def copy_paste_sequence(self):
        """包含复制粘贴模式的操作序列"""
        base_time = datetime(2024, 1, 1, 8, 0, 0)
        timestamps = [base_time + timedelta(seconds=i) for i in range(10)]
        return pd.DataFrame({
            "record_id": ["R003"] * 10,
            "timestamp": timestamps,
            "operation_type": ["copy", "paste", "copy", "paste", "save",
                               "copy", "paste", "copy", "paste", "save"],
        })

    @pytest.fixture
    def multi_record_sequence(self):
        """多记录操作序列数据"""
        records = []
        base_time = datetime(2024, 1, 1, 8, 0, 0)

        # 正常记录
        for i in range(5):
            records.append({
                "record_id": "N001",
                "timestamp": base_time + timedelta(minutes=i),
                "operation_type": "save"
            })

        # 快速保存异常记录
        for i in range(6):
            records.append({
                "record_id": "A001",
                "timestamp": base_time + timedelta(seconds=i * 2),
                "operation_type": "save"
            })

        # 复制粘贴异常记录
        for i, op in enumerate(["copy", "paste"] * 3):
            records.append({
                "record_id": "A002",
                "timestamp": base_time + timedelta(seconds=i),
                "operation_type": op
            })

        return pd.DataFrame(records)

    @pytest.fixture
    def position_change_sequence(self):
        """包含编辑位置变化的操作序列"""
        base_time = datetime(2024, 1, 1, 8, 0, 0)
        timestamps = [base_time + timedelta(seconds=i) for i in range(10)]
        return pd.DataFrame({
            "record_id": ["R004"] * 10,
            "timestamp": timestamps,
            "operation_type": ["save"] * 10,
            "edit_position": [1, 2, 3, 4, 5, 6, 7, 8, 9, 10],  # 持续变化
        })

    @pytest.fixture
    def same_position_sequence(self):
        """编辑位置不变的操作序列（疑似机械复制）"""
        base_time = datetime(2024, 1, 1, 8, 0, 0)
        timestamps = [base_time + timedelta(seconds=i) for i in range(10)]
        return pd.DataFrame({
            "record_id": ["R005"] * 10,
            "timestamp": timestamps,
            "operation_type": ["save"] * 10,
            "edit_position": [1] * 10,  # 位置不变
        })

    # ===== 基本功能测试 =====

    def test_analyze_normal_data(self, normal_sequence):
        """测试分析正常操作序列"""
        analyzer = SequenceAnalyzer(
            normal_sequence,
            timestamp_column="timestamp",
            record_id_column="record_id",
            operation_type_column="operation_type"
        )
        result = analyzer.analyze()

        assert isinstance(result, SequenceResult)
        assert len(result.records) == 1
        record = result.records[0]

        # 正常数据应该有较低的异常分数
        assert record.anomaly_score < 0.3
        assert record.rapid_save_count == 0
        assert record.repeated_pattern_count == 0

    def test_analyze_rapid_saves(self, rapid_save_sequence):
        """测试检测连续快速保存"""
        analyzer = SequenceAnalyzer(
            rapid_save_sequence,
            timestamp_column="timestamp",
            record_id_column="record_id",
            operation_type_column="operation_type"
        )
        result = analyzer.analyze()

        assert len(result.records) == 1
        record = result.records[0]

        # 应该检测到多个快速保存
        assert record.rapid_save_count >= 3
        assert record.rapid_save_ratio > 0
        assert record.anomaly_score > 0

    def test_analyze_copy_paste_patterns(self, copy_paste_sequence):
        """测试检测复制粘贴模式"""
        analyzer = SequenceAnalyzer(
            copy_paste_sequence,
            timestamp_column="timestamp",
            record_id_column="record_id",
            operation_type_column="operation_type"
        )
        result = analyzer.analyze()

        assert len(result.records) == 1
        record = result.records[0]

        # 应该检测到复制粘贴模式
        assert record.repeated_pattern_count > 0
        assert len(record.repeated_patterns) > 0
        assert record.anomaly_score > 0

    def test_analyze_multi_records(self, multi_record_sequence):
        """测试多记录分析"""
        analyzer = SequenceAnalyzer(
            multi_record_sequence,
            timestamp_column="timestamp",
            record_id_column="record_id",
            operation_type_column="operation_type"
        )
        result = analyzer.analyze()

        # 应该有3条记录：N001, A001, A002
        assert len(result.records) == 3

        # 找到异常记录
        anomaly_records = analyzer.get_anomaly_records()
        assert len(anomaly_records) >= 2

    def test_analyze_position_changes(self, position_change_sequence):
        """测试编辑位置变化分析"""
        analyzer = SequenceAnalyzer(
            position_change_sequence,
            timestamp_column="timestamp",
            record_id_column="record_id",
            operation_type_column="operation_type",
            edit_position_column="edit_position"
        )
        result = analyzer.analyze()

        assert len(result.records) == 1
        record = result.records[0]

        # 位置持续变化
        assert record.unique_positions == 10
        assert record.edit_position_changes == 9

    def test_analyze_same_position(self, same_position_sequence):
        """测试同一位置编辑（疑似机械复制）"""
        analyzer = SequenceAnalyzer(
            same_position_sequence,
            timestamp_column="timestamp",
            record_id_column="record_id",
            operation_type_column="operation_type",
            edit_position_column="edit_position"
        )
        result = analyzer.analyze()

        assert len(result.records) == 1
        record = result.records[0]

        # 位置始终不变
        assert record.unique_positions == 1
        assert record.edit_position_changes == 0
        # 位置变化率为0可能触发异常分数
        assert record.position_change_ratio == 0.0

    # ===== 功能方法测试 =====

    def test_get_anomaly_records(self, multi_record_sequence):
        """测试获取异常记录"""
        analyzer = SequenceAnalyzer(
            multi_record_sequence,
            timestamp_column="timestamp",
            record_id_column="record_id",
            operation_type_column="operation_type"
        )

        # 默认阈值
        anomaly_records = analyzer.get_anomaly_records()
        assert len(anomaly_records) >= 1

        # 高阈值
        high_threshold_records = analyzer.get_anomaly_records(threshold=0.9)
        assert len(high_threshold_records) <= len(anomaly_records)

    def test_get_records_by_level(self, multi_record_sequence):
        """测试按异常级别获取记录"""
        analyzer = SequenceAnalyzer(
            multi_record_sequence,
            timestamp_column="timestamp",
            record_id_column="record_id",
            operation_type_column="operation_type"
        )

        normal_records = analyzer.get_records_by_level(AnomalyLevel.NORMAL)
        suspected_records = analyzer.get_records_by_level(AnomalyLevel.SUSPECTED)
        highly_suspected_records = analyzer.get_records_by_level(AnomalyLevel.HIGHLY_SUSPECTED)

        # 所有记录应该被分类
        total = len(normal_records) + len(suspected_records) + len(highly_suspected_records)
        assert total == 3

        # 级别之间不应该有重叠
        assert len(set(r.record_id for r in normal_records) &
                   set(r.record_id for r in suspected_records)) == 0

    def test_to_dataframe(self, multi_record_sequence):
        """测试结果转换为DataFrame"""
        analyzer = SequenceAnalyzer(
            multi_record_sequence,
            timestamp_column="timestamp",
            record_id_column="record_id",
            operation_type_column="operation_type"
        )

        df = analyzer.to_dataframe()

        assert isinstance(df, pd.DataFrame)
        assert "record_id" in df.columns
        assert "anomaly_score" in df.columns
        assert "rapid_save_count" in df.columns
        assert len(df) == 3  # 3条记录

    # ===== 边界条件测试 =====

    def test_single_operation(self):
        """测试单条操作（无法计算序列）"""
        df = pd.DataFrame({
            "record_id": ["R001"],
            "timestamp": [datetime(2024, 1, 1, 8, 0, 0)],
            "operation_type": ["save"],
        })

        analyzer = SequenceAnalyzer(
            df,
            timestamp_column="timestamp",
            record_id_column="record_id",
            operation_type_column="operation_type"
        )
        result = analyzer.analyze()

        assert len(result.records) == 1
        record = result.records[0]
        assert record.total_operations == 1
        assert record.anomaly_score == 0.0

    def test_empty_dataframe(self):
        """测试空DataFrame"""
        df = pd.DataFrame(columns=["record_id", "timestamp", "operation_type"])

        analyzer = SequenceAnalyzer(
            df,
            timestamp_column="timestamp",
            record_id_column="record_id",
            operation_type_column="operation_type"
        )
        result = analyzer.analyze()

        assert len(result.records) == 0
        assert result.overall_anomaly_score == 0.0

    def test_no_operation_type_column(self, normal_sequence):
        """测试无操作类型列（使用默认save）"""
        df = normal_sequence.drop(columns=["operation_type"])

        analyzer = SequenceAnalyzer(
            df,
            timestamp_column="timestamp",
            record_id_column="record_id"
        )
        result = analyzer.analyze()

        # 应该使用默认的save操作类型
        assert len(result.records) == 1
        assert result.records[0].total_operations == 10

    def test_missing_timestamp_column(self):
        """测试缺少时间戳列"""
        df = pd.DataFrame({
            "record_id": ["R001", "R002"],
            "value": [1, 2],
        })

        analyzer = SequenceAnalyzer(
            df,
            timestamp_column="timestamp",
            record_id_column="record_id"
        )
        result = analyzer.analyze()

        # 应该返回错误
        assert "error" in result.summary

    # ===== 异常检测逻辑测试 =====

    def test_consecutive_rapid_saves(self):
        """测试连续快速保存组检测"""
        base_time = datetime(2024, 1, 1, 8, 0, 0)
        timestamps = [
            base_time,
            base_time + timedelta(seconds=1),
            base_time + timedelta(seconds=2),
            base_time + timedelta(seconds=3),
            base_time + timedelta(seconds=4),
            base_time + timedelta(minutes=10),
        ]
        df = pd.DataFrame({
            "record_id": ["R001"] * 6,
            "timestamp": timestamps,
            "operation_type": ["save"] * 6,
        })

        analyzer = SequenceAnalyzer(
            df,
            timestamp_column="timestamp",
            record_id_column="record_id",
            operation_type_column="operation_type"
        )
        result = analyzer.analyze()

        record = result.records[0]
        # 应该检测到4个连续快速保存（索引1-4）
        assert record.rapid_save_count == 4
        assert record.max_consecutive_rapid == 4

    def test_mixed_anomaly_score(self):
        """测试混合异常的高分数"""
        base_time = datetime(2024, 1, 1, 8, 0, 0)
        timestamps = [
            base_time,
            base_time + timedelta(seconds=1),  # 快速
            base_time + timedelta(seconds=2),  # 快速
            base_time + timedelta(seconds=3),  # 快速
            base_time + timedelta(seconds=4),  # 快速
            base_time + timedelta(seconds=5),  # 快速
        ]
        df = pd.DataFrame({
            "record_id": ["R001"] * 6,
            "timestamp": timestamps,
            "operation_type": ["copy", "paste"] * 3,
        })

        analyzer = SequenceAnalyzer(
            df,
            timestamp_column="timestamp",
            record_id_column="record_id",
            operation_type_column="operation_type"
        )
        result = analyzer.analyze()

        record = result.records[0]
        # 既有快速保存又有复制粘贴模式，应该有较高分数
        assert record.rapid_save_count >= 4
        assert record.repeated_pattern_count > 0
        assert record.anomaly_score >= 0.5


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
