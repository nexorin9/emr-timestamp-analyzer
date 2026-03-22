"""JSON 格式导出器 - 导出异常报告为 JSON"""

import json
from pathlib import Path
from typing import Optional, Dict, Any, List
from datetime import datetime

from ..analyzers.scorer import ScorerResult, RecordAnomalyReport, DimensionScore, AnomalyLevel


class JSONExporter:
    """JSON 格式导出器

    支持将分析结果导出为 JSON 格式，包含：
    - 完整报告（包含所有详细信息）
    - 摘要报告（仅包含汇总信息）
    - 按科室/时间段分组的报告
    """

    def __init__(self, scorer_result: ScorerResult):
        """
        初始化 JSON 导出器

        Args:
            scorer_result: 综合评分结果
        """
        self.result = scorer_result

    def export(
        self,
        output_path: str,
        include_details: bool = True,
        include_raw_records: bool = False,
        indent: int = 2
    ) -> str:
        """
        导出为 JSON 文件

        Args:
            output_path: 输出文件路径
            include_details: 是否包含详细分数信息
            include_raw_records: 是否包含原始记录数据
            indent: JSON 缩进空格数

        Returns:
            导出文件路径
        """
        data = self._build_export_data(include_details, include_raw_records)

        output_file = Path(output_path)
        output_file.parent.mkdir(parents=True, exist_ok=True)

        with open(output_file, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=indent, default=self._json_serializer)

        return str(output_file)

    def export_summary(self, output_path: str, indent: int = 2) -> str:
        """
        导出摘要报告为 JSON 文件

        Args:
            output_path: 输出文件路径
            indent: JSON 缩进空格数

        Returns:
            导出文件路径
        """
        summary_data = {
            "export_time": datetime.now().isoformat(),
            "overall_anomaly_score": self.result.overall_anomaly_score,
            "total_records": len(self.result.reports),
            "level_distribution": self.result.level_distribution,
            "dimension_summary": self.result.dimension_summary,
            "weights_used": self.result.weights_used,
            "suspicious_summary": {
                "total_suspicious": self.result.summary.get("suspicious_count", 0),
                "total_highly_suspected": self.result.summary.get("highly_suspected_count", 0),
                "suspicious_ratio": self.result.summary.get("suspicious_ratio", 0),
            }
        }

        output_file = Path(output_path)
        output_file.parent.mkdir(parents=True, exist_ok=True)

        with open(output_file, "w", encoding="utf-8") as f:
            json.dump(summary_data, f, ensure_ascii=False, indent=indent, default=self._json_serializer)

        return str(output_file)

    def export_by_level(
        self,
        output_dir: str,
        include_details: bool = True
    ) -> Dict[str, str]:
        """
        按异常级别分别导出 JSON 文件

        Args:
            output_dir: 输出目录
            include_details: 是否包含详细分数信息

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

            level_data = {
                "export_time": datetime.now().isoformat(),
                "level": level.value,
                "total_count": len(level_reports),
                "records": []
            }

            for report in level_reports:
                level_data["records"].append(
                    self._report_to_dict(report, include_details, False)
                )

            level_filename = f"{level.value}_reports.json"
            level_path = output_path / level_filename

            with open(level_path, "w", encoding="utf-8") as f:
                json.dump(level_data, f, ensure_ascii=False, indent=2, default=self._json_serializer)

            exported_files[level.value] = str(level_path)

        return exported_files

    def export_grouped_by_department(
        self,
        output_path: str,
        department_key: str = "department",
        include_details: bool = True
    ) -> str:
        """
        按科室分组导出 JSON 文件

        Args:
            output_path: 输出文件路径
            department_key: 科室信息在 details 中的键名
            include_details: 是否包含详细分数信息

        Returns:
            导出文件路径
        """
        grouped: Dict[str, List] = {}

        for report in self.result.reports:
            dept = report.details.get(department_key, "未知科室")
            if dept not in grouped:
                grouped[dept] = []
            grouped[dept].append(self._report_to_dict(report, include_details, False))

        data = {
            "export_time": datetime.now().isoformat(),
            "total_records": len(self.result.reports),
            "department_count": len(grouped),
            "grouped_reports": grouped
        }

        output_file = Path(output_path)
        output_file.parent.mkdir(parents=True, exist_ok=True)

        with open(output_file, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2, default=self._json_serializer)

        return str(output_file)

    def _build_export_data(
        self,
        include_details: bool,
        include_raw_records: bool
    ) -> Dict[str, Any]:
        """构建导出数据结构"""
        data = {
            "export_time": datetime.now().isoformat(),
            "overall_anomaly_score": self.result.overall_anomaly_score,
            "total_records": len(self.result.reports),
            "level_distribution": self.result.level_distribution,
            "dimension_summary": self.result.dimension_summary,
            "weights_used": self.result.weights_used,
            "summary": self.result.summary,
            "records": [
                self._report_to_dict(r, include_details, include_raw_records)
                for r in self.result.reports
            ]
        }
        return data

    def _report_to_dict(
        self,
        report: RecordAnomalyReport,
        include_details: bool,
        include_raw_records: bool
    ) -> Dict[str, Any]:
        """将报告转换为字典"""
        result = {
            "record_id": report.record_id,
            "overall_score": report.overall_score,
            "anomaly_level": report.anomaly_level.value,
            "is_suspicious": report.is_suspicious,
            "primary_factors": report.primary_factors,
        }

        if include_details:
            result["dimension_scores"] = {}

            for dim_name in ["interval", "duration", "sequence", "distribution"]:
                dim_score = getattr(report, f"{dim_name}_score")
                if dim_score:
                    result["dimension_scores"][dim_name] = self._dimension_score_to_dict(dim_score)

            result["details"] = report.details

        if include_raw_records:
            for rec_name in ["interval_record", "duration_record", "sequence_record", "distribution_record"]:
                rec = getattr(report, rec_name)
                if rec:
                    result[rec_name] = self._raw_record_to_dict(rec)

        return result

    def _dimension_score_to_dict(self, dim_score: DimensionScore) -> Dict[str, Any]:
        """将维度分数转换为字典"""
        return {
            "dimension": dim_score.dimension,
            "score": dim_score.score,
            "weight": dim_score.weight,
            "weighted_score": dim_score.weighted_score,
            "label": dim_score.label,
            "details": dim_score.details,
        }

    def _raw_record_to_dict(self, record: Any) -> Dict[str, Any]:
        """将原始记录转换为字典"""
        result = {}
        for key in dir(record):
            if key.startswith("_"):
                continue
            try:
                value = getattr(record, key)
                if not callable(value):
                    result[key] = value
            except Exception:
                pass
        return result

    @staticmethod
    def _json_serializer(obj: Any) -> Any:
        """JSON 序列化回调"""
        if isinstance(obj, datetime):
            return obj.isoformat()
        if hasattr(obj, "__dict__"):
            return obj.__dict__
        try:
            return str(obj)
        except Exception:
            return repr(obj)
