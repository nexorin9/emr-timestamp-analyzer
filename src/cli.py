"""CLI 客户端 - 病历时间戳异常检测工具命令行接口"""

import sys
import json
import os
from pathlib import Path
from typing import Optional, List, Dict, Any

import fire
from tqdm import tqdm

# 添加 src 目录到路径以支持直接运行
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.loaders import CSVDataLoader, ExcelDataLoader, JSONDataLoader
from src.preprocessor import DataCleaner, TimeParser, TimeNormalizer
from src.analyzers import (
    IntervalAnalyzer,
    DurationAnalyzer,
    SequenceAnalyzer,
    TimeDistributionAnalyzer,
    AnomalyScorer,
)
from src.exporters import JSONExporter, ExcelExporter, CSVExporter
from src.config import config
from src.log import setup_logger
from src.utils import detect_file_type, validate_dataframe

logger = setup_logger("cli")


def load_data(file_path: str, **kwargs) -> Optional[Any]:
    """
    根据文件类型加载数据

    Args:
        file_path: 文件路径
        **kwargs: 额外参数

    Returns:
        DataFrame 或 None
    """
    file_type = detect_file_type(file_path)

    if file_type == "csv":
        loader = CSVDataLoader(file_path)
        df = loader.load(**kwargs)
    elif file_type in ("excel", "xlsx", "xls"):
        loader = ExcelDataLoader(file_path)
        df = loader.load(**kwargs)
    elif file_type in ("json", "jsonl"):
        loader = JSONDataLoader(file_path)
        df = loader.load(**kwargs)
    else:
        logger.error(f"不支持的文件类型: {file_type}")
        return None

    return df


def analyze_data(
    df,
    timestamp_column: Optional[str] = None,
    record_id_column: Optional[str] = None,
    weights: Optional[Dict[str, float]] = None,
    thresholds: Optional[Dict[str, float]] = None,
    **kwargs
) -> Dict[str, Any]:
    """
    对数据进行完整分析

    Args:
        df: DataFrame
        timestamp_column: 时间戳列名
        record_id_column: 记录ID列名
        weights: 权重配置
        thresholds: 阈值配置
        **kwargs: 额外参数

    Returns:
        分析结果字典
    """
    # 自动检测时间戳列（如果未指定）
    if timestamp_column is None:
        from src.utils import detect_timestamp_column
        timestamp_column = detect_timestamp_column(df)

    # 数据预处理
    cleaner = DataCleaner(df, timestamp_column=timestamp_column, record_id_column=record_id_column)
    df_clean, removed = cleaner.remove_duplicates()
    df_clean, removed_nulls = cleaner.handle_missing_values(strategy="drop", columns=[timestamp_column])

    logger.info(f"数据清洗完成: 删除重复 {removed} 条, 删除空值 {removed_nulls} 条")

    # 时间解析和归一化
    if timestamp_column and timestamp_column in df_clean.columns:
        ts_series = df_clean[timestamp_column]
        parser = TimeParser()
        parsed_series = parser.parse_series(ts_series)
        df_clean = df_clean.copy()
        df_clean[timestamp_column] = parsed_series

        normalizer = TimeNormalizer()
        df_clean[timestamp_column] = normalizer.normalize_series(df_clean[timestamp_column])

    df_normalized = df_clean

    # 执行各维度分析
    logger.info("开始时间间隔分析...")
    interval_analyzer = IntervalAnalyzer(
        df_normalized,
        timestamp_column=timestamp_column,
        record_id_column=record_id_column,
    )
    interval_result = interval_analyzer.analyze()

    logger.info("开始书写时长分析...")
    duration_analyzer = DurationAnalyzer(
        df_normalized,
        timestamp_column=timestamp_column,
        record_id_column=record_id_column,
    )
    duration_result = duration_analyzer.analyze()

    logger.info("开始操作序列分析...")
    sequence_analyzer = SequenceAnalyzer(
        df_normalized,
        timestamp_column=timestamp_column,
        record_id_column=record_id_column,
    )
    sequence_result = sequence_analyzer.analyze()

    logger.info("开始时间分布分析...")
    distribution_analyzer = TimeDistributionAnalyzer(
        df_normalized,
        timestamp_column=timestamp_column,
        record_id_column=record_id_column,
    )
    distribution_result = distribution_analyzer.analyze()

    # 综合评分
    logger.info("计算综合异常分数...")
    scorer = AnomalyScorer(
        df_normalized,
        weights=weights,
        thresholds=thresholds,
        record_id_column=record_id_column,
        interval_result=interval_result,
        duration_result=duration_result,
        sequence_result=sequence_result,
        distribution_result=distribution_result,
    )
    scorer_result = scorer.score()

    return {
        "scorer_result": scorer_result,
        "df": df_normalized,
        "record_id_column": record_id_column,
        "timestamp_column": timestamp_column,
    }


def export_result(
    result: Dict[str, Any],
    output_path: str,
    output_format: str = "json",
    **kwargs
) -> None:
    """
    导出分析结果

    Args:
        result: 分析结果字典
        output_path: 输出文件路径
        output_format: 输出格式 (json, excel, csv)
        **kwargs: 额外参数
    """
    scorer_result = result["scorer_result"]
    df = result["df"]

    if output_format == "json":
        exporter = JSONExporter(scorer_result)
        exporter.export(output_path)
    elif output_format in ("excel", "xlsx"):
        exporter = ExcelExporter(scorer_result)
        exporter.export(output_path)
    elif output_format == "csv":
        exporter = CSVExporter(scorer_result)
        exporter.export(output_path)
    else:
        logger.error(f"不支持的导出格式: {output_format}")
        return

    logger.info(f"结果已导出到: {output_path}")


class CLICommands:
    """CLI 命令类"""

    def analyze(
        self,
        input: str,
        output: Optional[str] = None,
        format: str = "json",
        timestamp_column: Optional[str] = None,
        record_id_column: Optional[str] = None,
        threshold: float = 0.6,
        weights: Optional[str] = None,
        threshold_normal: float = 0.3,
        threshold_suspected: float = 0.6,
        verbose: bool = False,
    ):
        """
        分析单个病历时间戳数据文件

        Args:
            input: 输入文件路径 (CSV, Excel, JSON)
            output: 输出文件路径 (默认与输入文件同名，扩展名为 .report.{format})
            format: 输出格式 (json, excel, csv)，默认 json
            timestamp_column: 时间戳列名 (自动检测)
            record_id_column: 病历记录ID列名 (可选)
            threshold: 综合异常分数阈值 (超过此值视为可疑)，默认 0.6
            weights: 权重 JSON 字符串，格式如 '{"interval":0.3,"duration":0.3,"sequence":0.2,"distribution":0.2}'
            threshold_normal: 正常分数上限，默认 0.3
            threshold_suspected: 高度疑似分数下限，默认 0.6
            verbose: 显示详细输出
        """
        logger.info(f"开始分析文件: {input}")

        # 解析权重
        weight_dict = None
        if weights:
            try:
                weight_dict = json.loads(weights)
            except json.JSONDecodeError:
                logger.error("权重 JSON 格式错误")
                return

        # 解析阈值
        thresholds = {
            "normal": threshold_normal,
            "suspected": threshold_suspected,
        }

        # 加载数据
        df = load_data(input)
        if df is None:
            logger.error("数据加载失败")
            return

        # 验证数据
        is_valid, errors = validate_dataframe(df)
        if not is_valid:
            logger.warning(f"数据验证警告: {', '.join(errors)}")

        # 分析数据
        result = analyze_data(
            df,
            timestamp_column=timestamp_column,
            record_id_column=record_id_column,
            weights=weight_dict,
            thresholds=thresholds,
        )

        # 打印摘要
        scorer_result = result["scorer_result"]
        print("\n" + "=" * 60)
        print("分析结果摘要")
        print("=" * 60)
        print(f"总记录数: {scorer_result.summary.get('total_records', 0)}")
        print(f"整体异常分数: {scorer_result.overall_anomaly_score:.4f}")
        print(f"正常: {scorer_result.level_distribution.get('normal', 0)}")
        print(f"疑似: {scorer_result.level_distribution.get('suspected', 0)}")
        print(f"高度疑似: {scorer_result.level_distribution.get('highly_suspected', 0)}")
        print("=" * 60)

        # 打印可疑记录
        suspicious = [
            r for r in scorer_result.reports
            if r.overall_score >= threshold
        ]
        if suspicious:
            print(f"\n发现 {len(suspicious)} 条可疑记录 (分数 >= {threshold}):")
            for r in suspicious[:10]:  # 最多显示10条
                print(f"  - {r.record_id}: {r.overall_score:.4f} ({r.anomaly_level.value})")
                for factor in r.primary_factors:
                    print(f"      {factor}")
            if len(suspicious) > 10:
                print(f"  ... 还有 {len(suspicious) - 10} 条记录")

        # 导出结果
        if output is None:
            input_path = Path(input)
            output = str(input_path.parent / f"{input_path.stem}.report.{format}")

        export_result(result, output, format)

        print(f"\n详细结果已保存到: {output}")

    def batch(
        self,
        input: str,
        output: Optional[str] = None,
        format: str = "json",
        pattern: str = "*.*",
        timestamp_column: Optional[str] = None,
        record_id_column: Optional[str] = None,
        threshold: float = 0.6,
        weights: Optional[str] = None,
        threshold_normal: float = 0.3,
        threshold_suspected: float = 0.6,
        recursive: bool = False,
    ):
        """
        批量分析多个病历时间戳数据文件

        Args:
            input: 输入目录路径
            output: 输出目录路径 (默认与输入目录同名)
            format: 输出格式 (json, excel, csv)，默认 json
            pattern: 文件匹配模式，默认 *.* (匹配所有支持的文件类型)
            timestamp_column: 时间戳列名 (自动检测)
            record_id_column: 病历记录ID列名 (可选)
            threshold: 综合异常分数阈值，默认 0.6
            weights: 权重 JSON 字符串
            threshold_normal: 正常分数上限，默认 0.3
            threshold_suspected: 高度疑似分数下限，默认 0.6
            recursive: 递归扫描子目录
        """
        input_path = Path(input)
        if not input_path.is_dir():
            logger.error(f"输入路径不是目录: {input}")
            return

        # 支持的文件扩展名
        supported_extensions = {".csv", ".xlsx", ".xls", ".json", ".jsonl"}

        # 收集文件
        files = []
        if recursive:
            for ext in supported_extensions:
                files.extend(input_path.rglob(f"*{ext}"))
        else:
            for ext in supported_extensions:
                files.extend(input_path.glob(f"*{ext}"))

        if not files:
            logger.warning(f"在 {input} 中未找到支持的数据文件")
            return

        print(f"找到 {len(files)} 个文件待分析")

        # 设置输出目录
        if output is None:
            output_path = input_path.parent / f"{input_path.name}_reports"
        else:
            output_path = Path(output)
        output_path.mkdir(parents=True, exist_ok=True)

        # 解析权重
        weight_dict = None
        if weights:
            try:
                weight_dict = json.loads(weights)
            except json.JSONDecodeError:
                logger.error("权重 JSON 格式错误")
                return

        # 解析阈值
        thresholds = {
            "normal": threshold_normal,
            "suspected": threshold_suspected,
        }

        # 批量分析
        all_summaries = []
        with tqdm(total=len(files), desc="分析进度") as pbar:
            for file_path in files:
                try:
                    # 加载数据
                    df = load_data(str(file_path))
                    if df is None:
                        logger.warning(f"跳过无法加载的文件: {file_path}")
                        pbar.update(1)
                        continue

                    # 分析数据
                    result = analyze_data(
                        df,
                        timestamp_column=timestamp_column,
                        record_id_column=record_id_column,
                        weights=weight_dict,
                        thresholds=thresholds,
                    )

                    scorer_result = result["scorer_result"]

                    # 生成输出文件名
                    rel_path = file_path.relative_to(input_path)
                    report_name = str(rel_path.with_suffix(f".report.{format}"))
                    report_path = output_path / report_name

                    # 确保子目录存在
                    report_path.parent.mkdir(parents=True, exist_ok=True)

                    # 导出结果
                    export_result(result, str(report_path), format)

                    # 收集摘要
                    all_summaries.append({
                        "file": str(file_path),
                        "total_records": scorer_result.summary.get("total_records", 0),
                        "overall_score": scorer_result.overall_anomaly_score,
                        "normal": scorer_result.level_distribution.get("normal", 0),
                        "suspected": scorer_result.level_distribution.get("suspected", 0),
                        "highly_suspected": scorer_result.level_distribution.get("highly_suspected", 0),
                    })

                    pbar.update(1)

                except Exception as e:
                    logger.error(f"分析文件 {file_path} 时出错: {e}")
                    pbar.update(1)
                    continue

        # 输出汇总
        print("\n" + "=" * 60)
        print("批量分析汇总")
        print("=" * 60)
        print(f"总文件数: {len(files)}")
        print(f"成功分析: {len(all_summaries)}")
        print(f"输出目录: {output_path}")
        print("=" * 60)

        # 找出异常分数最高的文件
        if all_summaries:
            top_anomalies = sorted(all_summaries, key=lambda x: x["overall_score"], reverse=True)[:5]
            print("\n异常分数最高的 5 个文件:")
            for item in top_anomalies:
                print(f"  {item['file']}: {item['overall_score']:.4f}")

        # 保存汇总报告
        summary_path = output_path / "batch_summary.json"
        with open(summary_path, "w", encoding="utf-8") as f:
            json.dump(all_summaries, f, ensure_ascii=False, indent=2)
        print(f"\n汇总报告已保存到: {summary_path}")

    def serve(
        self,
        host: str = "0.0.0.0",
        port: int = 8000,
        reload: bool = False,
        log_level: str = "info",
    ):
        """
        启动 Web API 服务

        Args:
            host: 服务监听地址，默认 0.0.0.0
            port: 服务监听端口，默认 8000
            reload: 是否启用热重载 (仅开发环境使用)
            log_level: 日志级别 (debug, info, warning, error)
        """
        try:
            import uvicorn
            from src.api.main import app
        except ImportError as e:
            logger.error(f"启动 Web 服务失败，缺少依赖: {e}")
            logger.info("请确保已安装所有依赖: pip install -r requirements.txt")
            return

        logger.info(f"启动 Web API 服务: http://{host}:{port}")
        logger.info(f"API 文档: http://{host}:{port}/docs")

        uvicorn.run(
            "src.api.main:app",
            host=host,
            port=port,
            reload=reload,
            log_level=log_level,
        )

    def info(self):
        """
        显示工具信息和配置
        """
        print("=" * 60)
        print("EMR Timestamp Analyzer - 病历时间戳异常检测工具")
        print("=" * 60)
        print(f"版本: 0.1.0")
        print(f"数据目录: {config.DATA_DIR}")
        print(f"日志目录: {config.LOGS_DIR}")
        print("\n支持的检测维度:")
        print("  - 时间间隔异常 (interval)")
        print("  - 书写时长异常 (duration)")
        print("  - 操作序列异常 (sequence)")
        print("  - 时间分布异常 (distribution)")
        print("\n支持的文件格式:")
        print("  - CSV (.csv)")
        print("  - Excel (.xlsx, .xls)")
        print("  - JSON (.json, .jsonl)")
        print("=" * 60)


def main():
    """CLI 入口函数"""
    fire.Fire(CLICommands)


if __name__ == "__main__":
    main()
