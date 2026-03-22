"""Excel 格式导出器 - 导出详细报告为 Excel，含可视化图表"""

from pathlib import Path
from typing import Optional, Dict, Any, List
from datetime import datetime

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.chart import BarChart, PieChart, Reference
from openpyxl.utils.dataframe import dataframe_to_rows

from ..analyzers.scorer import ScorerResult, RecordAnomalyReport, DimensionScore, AnomalyLevel


class ExcelExporter:
    """Excel 格式导出器

    支持将分析结果导出为 Excel 格式，包含：
    - 汇总表（整体统计信息）
    - 异常报告表（每份病历的异常分数）
    - 维度分析表（各维度的详细分析）
    - 可视化图表
    """

    def __init__(self, scorer_result: ScorerResult):
        """
        初始化 Excel 导出器

        Args:
            scorer_result: 综合评分结果
        """
        self.result = scorer_result

    def export(self, output_path: str, include_charts: bool = True) -> str:
        """
        导出为 Excel 文件（多 sheet）

        Args:
            output_path: 输出文件路径
            include_charts: 是否包含可视化图表

        Returns:
            导出文件路径
        """
        output_file = Path(output_path)
        output_file.parent.mkdir(parents=True, exist_ok=True)

        wb = Workbook()

        # Sheet 1: 汇总信息
        self._create_summary_sheet(wb)

        # Sheet 2: 异常报告表
        self._create_report_sheet(wb)

        # Sheet 3: 维度分析表
        self._create_dimension_sheet(wb)

        # Sheet 4: 可疑记录详情
        self._create_suspicious_detail_sheet(wb)

        # Sheet 5: 图表（可选）
        if include_charts:
            self._create_charts_sheet(wb)

        wb.save(output_file)
        return str(output_file)

    def _create_summary_sheet(self, wb: Workbook) -> None:
        """创建汇总表"""
        ws = wb.active
        ws.title = "汇总信息"

        # 样式定义
        header_fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
        header_font = Font(bold=True, color="FFFFFF")
        title_font = Font(bold=True, size=14)
        border = Border(
            left=Side(style="thin"),
            right=Side(style="thin"),
            top=Side(style="thin"),
            bottom=Side(style="thin")
        )

        # 标题
        ws["A1"] = "病历时间戳异常检测报告"
        ws["A1"].font = title_font
        ws.merge_cells("A1:D1")

        ws["A2"] = f"生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
        ws["A3"] = ""

        # 整体统计
        ws["A4"] = "整体统计"
        ws["A4"].font = Font(bold=True, size=12)

        summary_data = [
            ("总病历数", len(self.result.reports)),
            ("整体异常分数", f"{self.result.overall_anomaly_score:.4f}"),
            ("正常数量", self.result.level_distribution.get("normal", 0)),
            ("疑似异常数量", self.result.level_distribution.get("suspected", 0)),
            ("高度疑似数量", self.result.level_distribution.get("highly_suspected", 0)),
            ("可疑比例", f"{self.result.summary.get('suspicious_ratio', 0):.2%}"),
        ]

        for idx, (label, value) in enumerate(summary_data, start=5):
            ws[f"A{idx}"] = label
            ws[f"B{idx}"] = value
            ws[f"A{idx}"].border = border
            ws[f"B{idx}"].border = border

        # 维度统计
        ws["A12"] = "各维度统计"
        ws["A12"].font = Font(bold=True, size=12)

        headers = ["维度", "记录数", "平均分数", "最高分数", "最低分数", "权重"]
        for col, header in enumerate(headers, start=1):
            cell = ws.cell(row=13, column=col, value=header)
            cell.fill = header_fill
            cell.font = header_font
            cell.border = border

        row = 14
        for dim_name, dim_data in self.result.dimension_summary.items():
            ws.cell(row=row, column=1, value=dim_name).border = border
            ws.cell(row=row, column=2, value=dim_data.get("count", 0)).border = border
            ws.cell(row=row, column=3, value=dim_data.get("mean_score", 0)).border = border
            ws.cell(row=row, column=4, value=dim_data.get("max_score", 0)).border = border
            ws.cell(row=row, column=5, value=dim_data.get("min_score", 0)).border = border
            ws.cell(row=row, column=6, value=dim_data.get("weight", 0)).border = border
            row += 1

        # 权重配置
        ws[f"A{row + 1}"] = "权重配置"
        ws[f"A{row + 1}"].font = Font(bold=True, size=12)

        row += 2
        ws.cell(row=row, column=1, value="维度").fill = header_fill
        ws.cell(row=row, column=1, value="维度").font = header_font
        ws.cell(row=row, column=2, value="权重").fill = header_fill
        ws.cell(row=row, column=2, value="权重").font = header_font

        row += 1
        for dim_name, weight in self.result.weights_used.items():
            ws.cell(row=row, column=1, value=dim_name).border = border
            ws.cell(row=row, column=2, value=weight).border = border
            row += 1

        # 设置列宽
        ws.column_dimensions["A"].width = 20
        ws.column_dimensions["B"].width = 15
        ws.column_dimensions["C"].width = 15
        ws.column_dimensions["D"].width = 15
        ws.column_dimensions["E"].width = 15
        ws.column_dimensions["F"].width = 10

    def _create_report_sheet(self, wb: Workbook) -> None:
        """创建异常报告表"""
        ws = wb.create_sheet("异常报告")

        # 样式
        header_fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
        header_font = Font(bold=True, color="FFFFFF")
        border = Border(
            left=Side(style="thin"),
            right=Side(style="thin"),
            top=Side(style="thin"),
            bottom=Side(style="thin")
        )
        # 异常级别颜色
        level_fills = {
            "normal": PatternFill(start_color="C6EFCE", end_color="C6EFCE", fill_type="solid"),
            "suspected": PatternFill(start_color="FFEB9C", end_color="FFEB9C", fill_type="solid"),
            "highly_suspected": PatternFill(start_color="FFC7CE", end_color="FFC7CE", fill_type="solid"),
        }

        # 表头
        headers = [
            "病历ID", "综合分数", "异常级别", "是否可疑",
            "时间间隔分数", "书写时长分数", "操作序列分数", "时间分布分数",
            "主要可疑因素"
        ]

        for col, header in enumerate(headers, start=1):
            cell = ws.cell(row=1, column=col, value=header)
            cell.fill = header_fill
            cell.font = header_font
            cell.border = border
            cell.alignment = Alignment(horizontal="center")

        # 数据行
        for row_idx, report in enumerate(self.result.reports, start=2):
            ws.cell(row=row_idx, column=1, value=str(report.record_id)).border = border

            score_cell = ws.cell(row=row_idx, column=2, value=report.overall_score)
            score_cell.border = border
            score_cell.number_format = "0.0000"

            level_cell = ws.cell(row=row_idx, column=3, value=report.anomaly_level.value)
            level_cell.border = border
            level_cell.fill = level_fills.get(report.anomaly_level.value, PatternFill())

            ws.cell(row=row_idx, column=4, value="是" if report.is_suspicious else "否").border = border

            # 各维度分数
            for col_idx, dim_name in enumerate(["interval", "duration", "sequence", "distribution"], start=5):
                dim_score = getattr(report, f"{dim_name}_score")
                value = dim_score.score if dim_score else None
                cell = ws.cell(row=row_idx, column=col_idx, value=value)
                cell.border = border
                if value is not None:
                    cell.number_format = "0.0000"

            # 可疑因素
            factors_text = "; ".join(report.primary_factors) if report.primary_factors else ""
            ws.cell(row=row_idx, column=9, value=factors_text).border = border

        # 设置列宽
        ws.column_dimensions["A"].width = 30
        ws.column_dimensions["B"].width = 12
        ws.column_dimensions["C"].width = 15
        ws.column_dimensions["D"].width = 10
        ws.column_dimensions["E"].width = 15
        ws.column_dimensions["F"].width = 15
        ws.column_dimensions["G"].width = 15
        ws.column_dimensions["H"].width = 15
        ws.column_dimensions["I"].width = 50

    def _create_dimension_sheet(self, wb: Workbook) -> None:
        """创建维度分析表"""
        ws = wb.create_sheet("维度分析")

        header_fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
        header_font = Font(bold=True, color="FFFFFF")
        border = Border(
            left=Side(style="thin"),
            right=Side(style="thin"),
            top=Side(style="thin"),
            bottom=Side(style="thin")
        )

        # 时间间隔维度详情
        row = 1
        ws.cell(row=row, column=1, value="时间间隔维度分析").font = Font(bold=True, size=12)
        row += 1

        headers = ["病历ID", "分数", "最小间隔(秒)", "最大间隔(秒)", "平均间隔(秒)", "短间隔次数", "长间隔次数"]
        for col, header in enumerate(headers, start=1):
            cell = ws.cell(row=row, column=col, value=header)
            cell.fill = header_fill
            cell.font = header_font
            cell.border = border

        row += 1
        for report in self.result.reports:
            if report.interval_score and report.interval_score.details:
                details = report.interval_score.details
                ws.cell(row=row, column=1, value=str(report.record_id)).border = border
                ws.cell(row=row, column=2, value=report.interval_score.score).border = border
                ws.cell(row=row, column=3, value=details.get("min_interval")).border = border
                ws.cell(row=row, column=4, value=details.get("max_interval")).border = border
                ws.cell(row=row, column=5, value=details.get("avg_interval")).border = border
                ws.cell(row=row, column=6, value=details.get("short_interval_count")).border = border
                ws.cell(row=row, column=7, value=details.get("long_interval_count")).border = border
                row += 1

        # 书写时长维度详情
        row += 2
        ws.cell(row=row, column=1, value="书写时长维度分析").font = Font(bold=True, size=12)
        row += 1

        headers = ["病历ID", "分数", "总时长(秒)", "格式化时长", "是否过短", "字数", "写作速度(字/分)"]
        for col, header in enumerate(headers, start=1):
            cell = ws.cell(row=row, column=col, value=header)
            cell.fill = header_fill
            cell.font = header_font
            cell.border = border

        row += 1
        for report in self.result.reports:
            if report.duration_score and report.duration_score.details:
                details = report.duration_score.details
                ws.cell(row=row, column=1, value=str(report.record_id)).border = border
                ws.cell(row=row, column=2, value=report.duration_score.score).border = border
                ws.cell(row=row, column=3, value=details.get("total_duration")).border = border
                ws.cell(row=row, column=4, value=details.get("duration_formatted")).border = border
                ws.cell(row=row, column=5, value="是" if details.get("is_too_short") else "否").border = border
                ws.cell(row=row, column=6, value=details.get("char_count")).border = border
                ws.cell(row=row, column=7, value=details.get("writing_speed")).border = border
                row += 1

        # 操作序列维度详情
        row += 2
        ws.cell(row=row, column=1, value="操作序列维度分析").font = Font(bold=True, size=12)
        row += 1

        headers = ["病历ID", "分数", "快速保存次数", "快速保存比例", "连续快速组数", "重复模式次数", "位置变化比例"]
        for col, header in enumerate(headers, start=1):
            cell = ws.cell(row=row, column=col, value=header)
            cell.fill = header_fill
            cell.font = header_font
            cell.border = border

        row += 1
        for report in self.result.reports:
            if report.sequence_score and report.sequence_score.details:
                details = report.sequence_score.details
                ws.cell(row=row, column=1, value=str(report.record_id)).border = border
                ws.cell(row=row, column=2, value=report.sequence_score.score).border = border
                ws.cell(row=row, column=3, value=details.get("rapid_save_count")).border = border
                ws.cell(row=row, column=4, value=details.get("rapid_save_ratio")).border = border
                ws.cell(row=row, column=5, value=details.get("consecutive_rapid_groups")).border = border
                ws.cell(row=row, column=6, value=details.get("repeated_pattern_count")).border = border
                ws.cell(row=row, column=7, value=details.get("position_change_ratio")).border = border
                row += 1

        # 时间分布维度详情
        row += 2
        ws.cell(row=row, column=1, value="时间分布维度分析").font = Font(bold=True, size=12)
        row += 1

        headers = ["病历ID", "分数", "夜间次数", "夜间比例", "周末次数", "周末比例", "夜间异常", "周末异常"]
        for col, header in enumerate(headers, start=1):
            cell = ws.cell(row=row, column=col, value=header)
            cell.fill = header_fill
            cell.font = header_font
            cell.border = border

        row += 1
        for report in self.result.reports:
            if report.distribution_score and report.distribution_score.details:
                details = report.distribution_score.details
                ws.cell(row=row, column=1, value=str(report.record_id)).border = border
                ws.cell(row=row, column=2, value=report.distribution_score.score).border = border
                ws.cell(row=row, column=3, value=details.get("night_count")).border = border
                ws.cell(row=row, column=4, value=details.get("night_ratio")).border = border
                ws.cell(row=row, column=5, value=details.get("weekend_count")).border = border
                ws.cell(row=row, column=6, value=details.get("weekend_ratio")).border = border
                ws.cell(row=row, column=7, value="是" if details.get("is_night_anomaly") else "否").border = border
                ws.cell(row=row, column=8, value="是" if details.get("is_weekend_anomaly") else "否").border = border
                row += 1

        # 设置列宽
        for col in range(1, 8):
            ws.column_dimensions[chr(64 + col)].width = 15

    def _create_suspicious_detail_sheet(self, wb: Workbook) -> None:
        """创建可疑记录详情表"""
        ws = wb.create_sheet("可疑记录详情")

        suspicious_reports = [r for r in self.result.reports if r.is_suspicious]

        if not suspicious_reports:
            ws["A1"] = "未发现可疑记录"
            return

        header_fill = PatternFill(start_color="C00000", end_color="C00000", fill_type="solid")
        header_font = Font(bold=True, color="FFFFFF")
        border = Border(
            left=Side(style="thin"),
            right=Side(style="thin"),
            top=Side(style="thin"),
            bottom=Side(style="thin")
        )

        row = 1
        ws.cell(row=row, column=1, value=f"可疑记录详情 (共{len(suspicious_reports)}条)").font = Font(bold=True, size=12)
        row += 1

        # 表头
        headers = ["病历ID", "综合分数", "异常级别", "时间间隔", "书写时长", "操作序列", "时间分布", "可疑因素"]
        for col, header in enumerate(headers, start=1):
            cell = ws.cell(row=row, column=col, value=header)
            cell.fill = header_fill
            cell.font = header_font
            cell.border = border

        row += 1
        for report in suspicious_reports:
            ws.cell(row=row, column=1, value=str(report.record_id)).border = border

            score_cell = ws.cell(row=row, column=2, value=report.overall_score)
            score_cell.border = border
            score_cell.number_format = "0.0000"

            ws.cell(row=row, column=3, value=report.anomaly_level.value).border = border

            # 各维度分数
            for col_idx, dim_name in enumerate(["interval", "duration", "sequence", "distribution"], start=4):
                dim_score = getattr(report, f"{dim_name}_score")
                value = dim_score.score if dim_score else None
                cell = ws.cell(row=row, column=col_idx, value=value)
                cell.border = border
                if value is not None:
                    cell.number_format = "0.0000"

            factors_text = "; ".join(report.primary_factors) if report.primary_factors else ""
            ws.cell(row=row, column=8, value=factors_text).border = border

            row += 1

        # 设置列宽
        ws.column_dimensions["A"].width = 30
        ws.column_dimensions["B"].width = 12
        ws.column_dimensions["C"].width = 15
        ws.column_dimensions["D"].width = 12
        ws.column_dimensions["E"].width = 12
        ws.column_dimensions["F"].width = 12
        ws.column_dimensions["G"].width = 12
        ws.column_dimensions["H"].width = 60

    def _create_charts_sheet(self, wb: Workbook) -> None:
        """创建图表表"""
        ws = wb.create_sheet("可视化图表")

        # 准备数据 - 异常级别分布
        row = 1
        ws.cell(row=row, column=1, value="异常级别分布").font = Font(bold=True, size=12)
        row += 1

        ws.cell(row=row, column=1, value="级别")
        ws.cell(row=row, column=2, value="数量")
        row += 1

        for level, count in self.result.level_distribution.items():
            ws.cell(row=row, column=1, value=level)
            ws.cell(row=row, column=2, value=count)
            row += 1

        # 创建饼图
        pie = PieChart()
        labels = Reference(ws, min_col=1, min_row=3, max_row=5)
        data = Reference(ws, min_col=2, min_row=2, max_row=5)
        pie.add_data(data, titles_from_data=True)
        pie.set_categories(labels)
        pie.title = "异常级别分布"
        ws.add_chart(pie, "D3")

        # 准备数据 - 各维度平均分数
        row += 2
        ws.cell(row=row, column=1, value="各维度平均分数").font = Font(bold=True, size=12)
        row += 1

        ws.cell(row=row, column=1, value="维度")
        ws.cell(row=row, column=2, value="平均分数")
        row += 1

        for dim_name, dim_data in self.result.dimension_summary.items():
            ws.cell(row=row, column=1, value=dim_name)
            ws.cell(row=row, column=2, value=dim_data.get("mean_score", 0))
            row += 1

        # 创建柱状图
        chart = BarChart()
        chart.type = "col"
        chart.style = 10
        chart.title = "各维度平均异常分数"
        chart.y_axis.title = "分数"
        chart.x_axis.title = "维度"

        cats = Reference(ws, min_col=1, min_row=23, max_row=26)
        data = Reference(ws, min_col=2, min_row=22, max_row=26)
        chart.add_data(data, titles_from_data=True)
        chart.set_categories(cats)
        ws.add_chart(chart, "D18")

        # 准备数据 - 分数分布直方图
        row += 2
        ws.cell(row=row, column=1, value="综合分数分布").font = Font(bold=True, size=12)
        row += 1

        # 创建分数区间
        score_ranges = [(0, 0.2), (0.2, 0.4), (0.4, 0.6), (0.6, 0.8), (0.8, 1.0)]
        range_labels = ["0-0.2", "0.2-0.4", "0.4-0.6", "0.6-0.8", "0.8-1.0"]
        range_counts = [0] * 5

        for report in self.result.reports:
            for idx, (low, high) in enumerate(score_ranges):
                if low <= report.overall_score < high:
                    range_counts[idx] += 1
                    break

        ws.cell(row=row, column=1, value="分数区间")
        ws.cell(row=row, column=2, value="数量")
        row += 1

        for label, count in zip(range_labels, range_counts):
            ws.cell(row=row, column=1, value=label)
            ws.cell(row=row, column=2, value=count)
            row += 1

        # 设置列宽
        ws.column_dimensions["A"].width = 15
        ws.column_dimensions["B"].width = 15

    def export_simple(self, output_path: str) -> str:
        """
        导出为简单的 Excel 文件（单个 sheet）

        Args:
            output_path: 输出文件路径

        Returns:
            导出文件路径
        """
        output_file = Path(output_path)
        output_file.parent.mkdir(parents=True, exist_ok=True)

        # 使用 pandas 快速导出
        data = []
        for report in self.result.reports:
            row = {
                "病历ID": str(report.record_id),
                "综合分数": report.overall_score,
                "异常级别": report.anomaly_level.value,
                "是否可疑": "是" if report.is_suspicious else "否",
            }

            for dim_name in ["interval", "duration", "sequence", "distribution"]:
                dim_score = getattr(report, f"{dim_name}_score")
                row[f"{dim_name}_分数"] = dim_score.score if dim_score else None

            row["可疑因素"] = "; ".join(report.primary_factors) if report.primary_factors else ""
            data.append(row)

        df = pd.DataFrame(data)
        df.to_excel(output_file, index=False, engine="openpyxl")

        return str(output_file)
