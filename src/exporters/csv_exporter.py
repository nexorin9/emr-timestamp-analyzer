"""CSV 格式导出器 - 导出汇总数据为 CSV"""

from pathlib import Path
from typing import Optional, Dict, Any, List
from datetime import datetime

import pandas as pd

from ..analyzers.scorer import ScorerResult, RecordAnomalyReport, DimensionScore, AnomalyLevel


class CSVExporter:
    """CSV 格式导出器

    支持将分析结果导出为 CSV 格式，包含：
    - 异常报告汇总 CSV
    - 维度分数详情 CSV
    - 可疑记录 CSV
    - 摘要统计 CSV
    """

    def __init__(self, scorer_result: ScorerResult):
        """
        初始化 CSV 导出器

        Args:
            scorer_result: 综合评分结果
        """
        self.result = scorer_result

    def export(
        self,
        output_dir: str,
        include_summary: bool = True,
        include_details: bool = True,
        include_suspicious_only: bool = False
    ) -> Dict[str, str]:
        """
        导出为多个 CSV 文件

        Args:
            output_dir: 输出目录
            include_summary: 是否包含摘要统计 CSV
            include_details: 是否包含维度详情 CSV
            include_suspicious_only: 是否只导出可疑记录

        Returns:
            导出文件路径字典
        """
        output_path = Path(output_dir)
        output_path.mkdir(parents=True, exist_ok=True)

        exported_files = {}

        # 导出异常报告汇总
        if include_summary or include_suspicious_only:
            reports_file = self._export_reports_csv(output_path, include_suspicious_only)
            exported_files["reports"] = reports_file

        # 导出维度详情
        if include_details:
            dimension_file = self._export_dimension_csv(output_path)
            exported_files["dimension_details"] = dimension_file

        # 导出摘要统计
        if include_summary:
            summary_file = self._export_summary_csv(output_path)
            exported_files["summary"] = summary_file

        return exported_files

    def _export_reports_csv(
        self,
        output_dir: Path,
        suspicious_only: bool = False
    ) -> str:
        """导出异常报告 CSV"""
        reports = self.result.reports
        if suspicious_only:
            reports = [r for r in reports if r.is_suspicious]

        data = []
        for report in reports:
            row = {
                "record_id": str(report.record_id),
                "overall_score": round(report.overall_score, 4),
                "anomaly_level": report.anomaly_level.value,
                "is_suspicious": report.is_suspicious,
            }

            # 各维度分数
            for dim_name in ["interval", "duration", "sequence", "distribution"]:
                dim_score = getattr(report, f"{dim_name}_score")
                if dim_score:
                    row[f"{dim_name}_score"] = round(dim_score.score, 4)
                    row[f"{dim_name}_weighted"] = round(dim_score.weighted_score, 4)
                else:
                    row[f"{dim_name}_score"] = None
                    row[f"{dim_name}_weighted"] = None

            # 可疑因素
            row["primary_factors"] = "; ".join(report.primary_factors) if report.primary_factors else ""

            data.append(row)

        df = pd.DataFrame(data)
        output_file = output_dir / "anomaly_reports.csv"
        df.to_csv(output_file, index=False, encoding="utf-8-sig")

        return str(output_file)

    def _export_dimension_csv(self, output_dir: Path) -> str:
        """导出维度详情 CSV"""
        data = []

        for report in self.result.reports:
            base_record_id = str(report.record_id)

            # 时间间隔维度
            if report.interval_score and report.interval_score.details:
                details = report.interval_score.details
                row = {
                    "record_id": base_record_id,
                    "dimension": "interval",
                    "score": round(report.interval_score.score, 4),
                    "weight": report.interval_score.weight,
                    **details
                }
                data.append(row)

            # 书写时长维度
            if report.duration_score and report.duration_score.details:
                details = report.duration_score.details
                row = {
                    "record_id": base_record_id,
                    "dimension": "duration",
                    "score": round(report.duration_score.score, 4),
                    "weight": report.duration_score.weight,
                    **details
                }
                data.append(row)

            # 操作序列维度
            if report.sequence_score and report.sequence_score.details:
                details = report.sequence_score.details
                row = {
                    "record_id": base_record_id,
                    "dimension": "sequence",
                    "score": round(report.sequence_score.score, 4),
                    "weight": report.sequence_score.weight,
                    **details
                }
                data.append(row)

            # 时间分布维度
            if report.distribution_score and report.distribution_score.details:
                details = report.distribution_score.details
                row = {
                    "record_id": base_record_id,
                    "dimension": "distribution",
                    "score": round(report.distribution_score.score, 4),
                    "weight": report.distribution_score.weight,
                    **details
                }
                data.append(row)

        df = pd.DataFrame(data)
        output_file = output_dir / "dimension_details.csv"
        df.to_csv(output_file, index=False, encoding="utf-8-sig")

        return str(output_file)

    def _export_summary_csv(self, output_dir: Path) -> str:
        """导出摘要统计 CSV"""
        summary_data = {
            "metric": [
                "total_records",
                "overall_anomaly_score",
                "normal_count",
                "suspected_count",
                "highly_suspected_count",
                "suspicious_count",
                "suspicious_ratio",
                "interval_mean_score",
                "duration_mean_score",
                "sequence_mean_score",
                "distribution_mean_score",
            ],
            "value": [
                len(self.result.reports),
                round(self.result.overall_anomaly_score, 4),
                self.result.level_distribution.get("normal", 0),
                self.result.level_distribution.get("suspected", 0),
                self.result.level_distribution.get("highly_suspected", 0),
                self.result.summary.get("suspicious_count", 0),
                round(self.result.summary.get("suspicious_ratio", 0), 4),
                round(self.result.dimension_summary.get("interval", {}).get("mean_score", 0), 4),
                round(self.result.dimension_summary.get("duration", {}).get("mean_score", 0), 4),
                round(self.result.dimension_summary.get("sequence", {}).get("mean_score", 0), 4),
                round(self.result.dimension_summary.get("distribution", {}).get("mean_score", 0), 4),
            ]
        }

        df = pd.DataFrame(summary_data)
        output_file = output_dir / "summary_statistics.csv"
        df.to_csv(output_file, index=False, encoding="utf-8-sig")

        return str(output_file)

    def export_suspicious(self, output_path: str) -> str:
        """
        导出可疑记录为单个 CSV 文件

        Args:
            output_path: 输出文件路径

        Returns:
            导出文件路径
        """
        output_file = Path(output_path)
        output_file.parent.mkdir(parents=True, exist_ok=True)

        suspicious_reports = [r for r in self.result.reports if r.is_suspicious]

        data = []
        for report in suspicious_reports:
            row = {
                "record_id": str(report.record_id),
                "overall_score": round(report.overall_score, 4),
                "anomaly_level": report.anomaly_level.value,
            }

            # 各维度分数
            for dim_name in ["interval", "duration", "sequence", "distribution"]:
                dim_score = getattr(report, f"{dim_name}_score")
                row[f"{dim_name}_score"] = round(dim_score.score, 4) if dim_score else None

            # 可疑因素
            row["primary_factors"] = "; ".join(report.primary_factors) if report.primary_factors else ""

            data.append(row)

        df = pd.DataFrame(data)
        df.to_csv(output_file, index=False, encoding="utf-8-sig")

        return str(output_file)

    def export_highly_suspected(self, output_path: str) -> str:
        """
        导出高度疑似记录为单个 CSV 文件

        Args:
            output_path: 输出文件路径

        Returns:
            导出文件路径
        """
        output_file = Path(output_path)
        output_file.parent.mkdir(parents=True, exist_ok=True)

        highly_suspected = [
            r for r in self.result.reports
            if r.anomaly_level == AnomalyLevel.HIGHLY_SUSPECTED
        ]

        data = []
        for report in highly_suspected:
            row = {
                "record_id": str(report.record_id),
                "overall_score": round(report.overall_score, 4),
                "anomaly_level": report.anomaly_level.value,
            }

            # 各维度分数
            for dim_name in ["interval", "duration", "sequence", "distribution"]:
                dim_score = getattr(report, f"{dim_name}_score")
                row[f"{dim_name}_score"] = round(dim_score.score, 4) if dim_score else None

            # 可疑因素
            row["primary_factors"] = "; ".join(report.primary_factors) if report.primary_factors else ""

            data.append(row)

        df = pd.DataFrame(data)
        df.to_csv(output_file, index=False, encoding="utf-8-sig")

        return str(output_file)

    def export_by_level(self, output_dir: str) -> Dict[str, str]:
        """
        按异常级别分别导出 CSV 文件

        Args:
            output_dir: 输出目录

        Returns:
            各级别对应的导出文件路径字典
        """
        output_path = Path(output_dir)
        output_path.mkdir(parents=True, exist_ok=True)

        exported_files = {}

        for level in AnomalyLevel:
            level_reports = [r for r in self.result.reports if r.anomaly_level == level]

            if not level_reports:
                continue

            data = []
            for report in level_reports:
                row = {
                    "record_id": str(report.record_id),
                    "overall_score": round(report.overall_score, 4),
                    "is_suspicious": report.is_suspicious,
                }

                for dim_name in ["interval", "duration", "sequence", "distribution"]:
                    dim_score = getattr(report, f"{dim_name}_score")
                    row[f"{dim_name}_score"] = round(dim_score.score, 4) if dim_score else None

                row["primary_factors"] = "; ".join(report.primary_factors) if report.primary_factors else ""
                data.append(row)

            df = pd.DataFrame(data)
            filename = f"{level.value}_reports.csv"
            output_file = output_path / filename
            df.to_csv(output_file, index=False, encoding="utf-8-sig")
            exported_files[level.value] = str(output_file)

        return exported_files
