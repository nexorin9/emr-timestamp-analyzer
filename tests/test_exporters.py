"""导出模块测试"""

import json
import os
import tempfile
from pathlib import Path

import pytest

from src.analyzers.scorer import (
    AnomalyScorer,
    AnomalyLevel,
    ScorerResult,
    RecordAnomalyReport,
    DimensionScore,
)
from src.exporters import JSONExporter, ExcelExporter, CSVExporter


def create_mock_scorer_result():
    """创建模拟评分结果用于测试"""
    reports = []

    # 正常记录
    for i in range(5):
        report = RecordAnomalyReport(
            record_id=f"normal_{i}",
            overall_score=0.1 + i * 0.02,
            anomaly_level=AnomalyLevel.NORMAL,
            is_suspicious=False,
            primary_factors=[],
            interval_score=DimensionScore(
                dimension="interval",
                score=0.1,
                weight=0.25,
                weighted_score=0.025,
                label="时间间隔异常",
                details={"min_interval": 60, "max_interval": 3600, "avg_interval": 600}
            ),
            duration_score=DimensionScore(
                dimension="duration",
                score=0.15,
                weight=0.25,
                weighted_score=0.0375,
                label="书写时长异常",
                details={"total_duration": 1800, "is_too_short": False}
            ),
            sequence_score=DimensionScore(
                dimension="sequence",
                score=0.1,
                weight=0.25,
                weighted_score=0.025,
                label="操作序列异常",
                details={"rapid_save_count": 0}
            ),
            distribution_score=DimensionScore(
                dimension="distribution",
                score=0.08,
                weight=0.25,
                weighted_score=0.02,
                label="时间分布异常",
                details={"night_count": 0, "is_night_anomaly": False}
            ),
        )
        reports.append(report)

    # 疑似异常记录
    for i in range(3):
        report = RecordAnomalyReport(
            record_id=f"suspected_{i}",
            overall_score=0.45,
            anomaly_level=AnomalyLevel.SUSPECTED,
            is_suspicious=True,
            primary_factors=["时间间隔存在轻微异常", "时间分布存在轻微异常"],
            interval_score=DimensionScore(
                dimension="interval",
                score=0.4,
                weight=0.25,
                weighted_score=0.1,
                label="时间间隔异常",
                details={"min_interval": 10, "max_interval": 7200, "avg_interval": 300}
            ),
            duration_score=DimensionScore(
                dimension="duration",
                score=0.35,
                weight=0.25,
                weighted_score=0.0875,
                label="书写时长异常",
                details={"total_duration": 120, "is_too_short": True}
            ),
            sequence_score=None,
            distribution_score=DimensionScore(
                dimension="distribution",
                score=0.5,
                weight=0.25,
                weighted_score=0.125,
                label="时间分布异常",
                details={"night_count": 2, "night_ratio": 0.4, "is_night_anomaly": True}
            ),
        )
        reports.append(report)

    # 高度疑似记录
    for i in range(2):
        report = RecordAnomalyReport(
            record_id=f"highly_suspected_{i}",
            overall_score=0.75,
            anomaly_level=AnomalyLevel.HIGHLY_SUSPECTED,
            is_suspicious=True,
            primary_factors=["时间间隔异常（可能存在快速编辑或长时间中断）", "书写时长异常（可能存在后补病历）"],
            interval_score=DimensionScore(
                dimension="interval",
                score=0.85,
                weight=0.25,
                weighted_score=0.2125,
                label="时间间隔异常",
                details={"min_interval": 2, "max_interval": 86400, "avg_interval": 50}
            ),
            duration_score=DimensionScore(
                dimension="duration",
                score=0.9,
                weight=0.25,
                weighted_score=0.225,
                label="书写时长异常",
                details={"total_duration": 60, "is_too_short": True}
            ),
            sequence_score=DimensionScore(
                dimension="sequence",
                score=0.6,
                weight=0.25,
                weighted_score=0.15,
                label="操作序列异常",
                details={"rapid_save_count": 10, "consecutive_rapid_groups": 3}
            ),
            distribution_score=DimensionScore(
                dimension="distribution",
                score=0.65,
                weight=0.25,
                weighted_score=0.1625,
                label="时间分布异常",
                details={"night_count": 5, "night_ratio": 0.8, "is_night_anomaly": True}
            ),
        )
        reports.append(report)

    result = ScorerResult(
        reports=reports,
        overall_anomaly_score=0.35,
        dimension_summary={
            "interval": {"count": 10, "mean_score": 0.3, "max_score": 0.85, "min_score": 0.1, "weight": 0.25},
            "duration": {"count": 10, "mean_score": 0.35, "max_score": 0.9, "min_score": 0.15, "weight": 0.25},
            "sequence": {"count": 7, "mean_score": 0.25, "max_score": 0.6, "min_score": 0.1, "weight": 0.25},
            "distribution": {"count": 10, "mean_score": 0.32, "max_score": 0.65, "min_score": 0.08, "weight": 0.25},
        },
        level_distribution={"normal": 5, "suspected": 3, "highly_suspected": 2},
        summary={
            "total_records": 10,
            "suspicious_count": 5,
            "suspicious_ratio": 0.5,
            "highly_suspected_count": 2,
        },
        weights_used={"interval": 0.25, "duration": 0.25, "sequence": 0.25, "distribution": 0.25},
    )

    return result


class TestJSONExporter:
    """JSON 导出器测试"""

    def setup_method(self):
        """测试前准备"""
        self.mock_result = create_mock_scorer_result()
        self.exporter = JSONExporter(self.mock_result)
        self.temp_dir = tempfile.mkdtemp()

    def test_export_full(self):
        """测试完整导出"""
        output_path = os.path.join(self.temp_dir, "full_export.json")
        result_path = self.exporter.export(output_path, include_details=True)

        assert os.path.exists(result_path)

        with open(result_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        assert data["total_records"] == 10
        assert "records" in data
        assert len(data["records"]) == 10
        assert "overall_anomaly_score" in data
        assert "level_distribution" in data

    def test_export_summary(self):
        """测试摘要导出"""
        output_path = os.path.join(self.temp_dir, "summary_export.json")
        result_path = self.exporter.export_summary(output_path)

        assert os.path.exists(result_path)

        with open(result_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        assert "overall_anomaly_score" in data
        assert "total_records" in data
        assert "level_distribution" in data

    def test_export_by_level(self):
        """测试按级别导出"""
        exported = self.exporter.export_by_level(self.temp_dir)

        assert "normal" in exported
        assert "suspected" in exported
        assert "highly_suspected" in exported

        # 验证 normal 文件
        with open(exported["normal"], "r", encoding="utf-8") as f:
            normal_data = json.load(f)
        assert normal_data["total_count"] == 5
        assert normal_data["level"] == "normal"

        # 验证 suspected 文件
        with open(exported["suspected"], "r", encoding="utf-8") as f:
            suspected_data = json.load(f)
        assert suspected_data["total_count"] == 3

        # 验证 highly_suspected 文件
        with open(exported["highly_suspected"], "r", encoding="utf-8") as f:
            highly_data = json.load(f)
        assert highly_data["total_count"] == 2

    def test_export_without_details(self):
        """测试不包含详情的导出"""
        output_path = os.path.join(self.temp_dir, "no_details_export.json")
        result_path = self.exporter.export(output_path, include_details=False)

        with open(result_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        # 验证记录不包含 dimension_scores
        for record in data["records"]:
            assert "dimension_scores" not in record
            assert "details" not in record


class TestExcelExporter:
    """Excel 导出器测试"""

    def setup_method(self):
        """测试前准备"""
        self.mock_result = create_mock_scorer_result()
        self.exporter = ExcelExporter(self.mock_result)
        self.temp_dir = tempfile.mkdtemp()

    def test_export(self):
        """测试完整导出"""
        output_path = os.path.join(self.temp_dir, "full_export.xlsx")
        result_path = self.exporter.export(output_path, include_charts=True)

        assert os.path.exists(result_path)
        assert result_path.endswith(".xlsx")

    def test_export_simple(self):
        """测试简单导出"""
        output_path = os.path.join(self.temp_dir, "simple_export.xlsx")
        result_path = self.exporter.export_simple(output_path)

        assert os.path.exists(result_path)
        assert result_path.endswith(".xlsx")


class TestCSVExporter:
    """CSV 导出器测试"""

    def setup_method(self):
        """测试前准备"""
        self.mock_result = create_mock_scorer_result()
        self.exporter = CSVExporter(self.mock_result)
        self.temp_dir = tempfile.mkdtemp()

    def test_export_all(self):
        """测试导出所有 CSV"""
        exported = self.exporter.export(
            self.temp_dir,
            include_summary=True,
            include_details=True,
            include_suspicious_only=False
        )

        assert "reports" in exported
        assert "dimension_details" in exported
        assert "summary" in exported

        # 验证各文件存在
        assert os.path.exists(exported["reports"])
        assert os.path.exists(exported["dimension_details"])
        assert os.path.exists(exported["summary"])

    def test_export_suspicious_only(self):
        """测试只导出可疑记录"""
        exported = self.exporter.export(
            self.temp_dir,
            include_summary=True,
            include_details=False,
            include_suspicious_only=True
        )

        assert "reports" in exported
        import pandas as pd
        reports_df = pd.read_csv(exported["reports"])

        # 所有记录都应该是可疑的
        assert all(reports_df["is_suspicious"] == True)

    def test_export_suspicious(self):
        """测试导出可疑记录"""
        output_path = os.path.join(self.temp_dir, "suspicious_only.csv")
        result_path = self.exporter.export_suspicious(output_path)

        assert os.path.exists(result_path)

        import pandas as pd
        df = pd.read_csv(result_path)
        assert len(df) == 5  # 3 suspected + 2 highly_suspected

    def test_export_highly_suspected(self):
        """测试导出高度疑似记录"""
        output_path = os.path.join(self.temp_dir, "highly_suspected.csv")
        result_path = self.exporter.export_highly_suspected(output_path)

        assert os.path.exists(result_path)

        import pandas as pd
        df = pd.read_csv(result_path)
        assert len(df) == 2

    def test_export_by_level(self):
        """测试按级别导出"""
        exported = self.exporter.export_by_level(self.temp_dir)

        assert "normal" in exported
        assert "suspected" in exported
        assert "highly_suspected" in exported

        import pandas as pd

        normal_df = pd.read_csv(exported["normal"])
        assert len(normal_df) == 5

        suspected_df = pd.read_csv(exported["suspected"])
        assert len(suspected_df) == 3

        highly_df = pd.read_csv(exported["highly_suspected"])
        assert len(highly_df) == 2


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
