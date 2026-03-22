"""FastAPI Web API 服务主文件"""

import io
import tempfile
import os
from pathlib import Path
from typing import Optional, List, Dict, Any
from datetime import datetime

from fastapi import FastAPI, File, UploadFile, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded

import pandas as pd

from ..config import config
from ..log import setup_logger
from ..loaders.csv_loader import CSVDataLoader
from ..loaders.excel_loader import ExcelDataLoader
from ..loaders.json_loader import JSONDataLoader
from ..preprocessor.cleaner import DataCleaner
from ..preprocessor.time_parser import TimeParser
from ..preprocessor.normalizer import TimeNormalizer
from ..analyzers.interval_analyzer import IntervalAnalyzer
from ..analyzers.duration_analyzer import DurationAnalyzer
from ..analyzers.sequence_analyzer import SequenceAnalyzer
from ..analyzers.time_distribution_analyzer import TimeDistributionAnalyzer
from ..analyzers.scorer import AnomalyScorer
from .errors import (
    APIError,
    ValidationError,
    FileTypeError,
    AnalysisError,
    RateLimitError,
    RequestLoggingMiddleware,
    api_error_handler,
    http_exception_handler,
    generic_exception_handler,
)

# 速率限制器
limiter = Limiter(key_func=get_remote_address)

# 请求日志记录器
request_logger = setup_logger(
    name="emr_api",
    level=20,  # INFO
    log_file=str(config.LOGS_DIR / "api_requests.log"),
)


# ============== Pydantic 模型 ==============

class AnalyzeRequest(BaseModel):
    """分析请求参数"""
    timestamp_column: Optional[str] = Field(None, description="时间戳列名（可选，自动检测）")
    record_id_column: Optional[str] = Field(None, description="记录ID列名（可选）")
    weights: Optional[Dict[str, float]] = Field(None, description="各维度权重")
    thresholds: Optional[Dict[str, float]] = Field(None, description="异常阈值")


class BatchAnalyzeRequest(BaseModel):
    """批量分析请求参数"""
    file_paths: List[str] = Field(..., description="文件路径列表")
    timestamp_column: Optional[str] = Field(None, description="时间戳列名")
    record_id_column: Optional[str] = Field(None, description="记录ID列名")


class AnalyzeResponse(BaseModel):
    """分析响应"""
    success: bool
    message: str
    data: Optional[Dict[str, Any]] = None
    error: Optional[str] = None


class HealthResponse(BaseModel):
    """健康检查响应"""
    status: str
    version: str
    timestamp: str


# ============== FastAPI 应用 ==============

app = FastAPI(
    title="EMR 时间戳异常检测 API",
    description="""
病历时间戳异常检测工具的 Web API 服务。

## 功能特性

- **单文件分析**：上传 CSV/Excel/JSON 文件，分析病历时间戳异常
- **批量分析**：一次最多分析 50 个文件
- **多维度检测**：时间间隔异常、书写时长异常、操作序列异常、时间分布异常
- **综合评分**：基于机器学习和统计方法的综合异常评分
- **结果导出**：支持 JSON 和 CSV 格式导出

## 认证说明

本 API 目前无需认证，请合理使用避免滥用。

## 速率限制

- 单 IP 每分钟最多 60 次请求
- 单次上传文件大小不超过 50MB
- 批量分析最多 50 个文件
    """,
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

# 添加 slowapi 状态
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# 添加自定义中间件（按添加顺序，后添加的先执行）
app.add_middleware(RequestLoggingMiddleware, logger=request_logger)

# CORS 配置
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # 生产环境应限制为具体域名
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 注册统一异常处理器
app.add_exception_handler(APIError, api_error_handler)
app.add_exception_handler(HTTPException, http_exception_handler)
app.add_exception_handler(Exception, generic_exception_handler)


# ============== 辅助函数 ==============

def detect_file_type(filename: str) -> str:
    """根据文件名检测文件类型"""
    ext = Path(filename).suffix.lower()
    if ext == ".csv":
        return "csv"
    elif ext in [".xlsx", ".xls"]:
        return "excel"
    elif ext in [".json", ".jsonl"]:
        return "json"
    return "unknown"


def load_data(file_path: str, timestamp_column: Optional[str] = None) -> pd.DataFrame:
    """
    根据文件类型加载数据

    Args:
        file_path: 文件路径
        timestamp_column: 时间戳列名

    Returns:
        加载的 DataFrame
    """
    file_type = detect_file_type(file_path)

    if file_type == "csv":
        loader = CSVDataLoader(file_path, timestamp_column=timestamp_column)
    elif file_type == "excel":
        loader = ExcelDataLoader(file_path, timestamp_column=timestamp_column)
    elif file_type == "json":
        loader = JSONDataLoader(file_path, timestamp_column=timestamp_column)
    else:
        raise ValueError(f"不支持的文件类型: {file_type}")

    return loader.load()


def run_analysis(
    df: pd.DataFrame,
    timestamp_column: Optional[str] = None,
    record_id_column: Optional[str] = None,
    weights: Optional[Dict[str, float]] = None,
    thresholds: Optional[Dict[str, float]] = None,
) -> Dict[str, Any]:
    """
    运行完整的分析流程

    Args:
        df: 数据 DataFrame
        timestamp_column: 时间戳列名
        record_id_column: 记录ID列名
        weights: 权重配置
        thresholds: 阈值配置

    Returns:
        分析结果字典
    """
    # 自动检测时间戳列
    if timestamp_column is None:
        from ..utils import detect_timestamp_column
        timestamp_column = detect_timestamp_column(df)

    # 数据预处理
    cleaner = DataCleaner(df, timestamp_column=timestamp_column, record_id_column=record_id_column)
    df = cleaner.clean()

    # 时间解析和归一化（直接作用于列）
    if timestamp_column and timestamp_column in df.columns:
        ts_series = df[timestamp_column]
        parser = TimeParser()
        parsed_series = parser.parse_series(ts_series)
        df[timestamp_column] = parsed_series

        normalizer = TimeNormalizer()
        df[timestamp_column] = normalizer.normalize_series(df[timestamp_column])

    # 执行各维度分析
    interval_analyzer = IntervalAnalyzer(
        df, timestamp_column=timestamp_column, record_id_column=record_id_column
    )
    interval_result = interval_analyzer.analyze()

    duration_analyzer = DurationAnalyzer(
        df, timestamp_column=timestamp_column, record_id_column=record_id_column
    )
    duration_result = duration_analyzer.analyze()

    sequence_analyzer = SequenceAnalyzer(
        df, timestamp_column=timestamp_column, record_id_column=record_id_column
    )
    sequence_result = sequence_analyzer.analyze()

    distribution_analyzer = TimeDistributionAnalyzer(
        df, timestamp_column=timestamp_column, record_id_column=record_id_column
    )
    distribution_result = distribution_analyzer.analyze()

    # 综合评分
    scorer = AnomalyScorer(
        df,
        weights=weights,
        thresholds=thresholds,
        record_id_column=record_id_column,
        interval_result=interval_result,
        duration_result=duration_result,
        sequence_result=sequence_result,
        distribution_result=distribution_result,
    )
    scorer_result = scorer.score()

    # 转换为可序列化格式
    return format_scorer_result(scorer_result)


def format_scorer_result(result) -> Dict[str, Any]:
    """将 ScorerResult 转换为可序列化的字典"""
    reports = []
    for report in result.reports:
        report_dict = {
            "record_id": str(report.record_id) if report.record_id else None,
            "overall_score": report.overall_score,
            "anomaly_level": report.anomaly_level.value if report.anomaly_level else None,
            "is_suspicious": report.is_suspicious,
            "primary_factors": report.primary_factors,
            "interval_score": None,
            "duration_score": None,
            "sequence_score": None,
            "distribution_score": None,
        }

        if report.interval_score:
            report_dict["interval_score"] = {
                "score": report.interval_score.score,
                "weight": report.interval_score.weight,
                "weighted_score": report.interval_score.weighted_score,
                "details": report.interval_score.details,
            }

        if report.duration_score:
            report_dict["duration_score"] = {
                "score": report.duration_score.score,
                "weight": report.duration_score.weight,
                "weighted_score": report.duration_score.weighted_score,
                "details": report.duration_score.details,
            }

        if report.sequence_score:
            report_dict["sequence_score"] = {
                "score": report.sequence_score.score,
                "weight": report.sequence_score.weight,
                "weighted_score": report.sequence_score.weighted_score,
                "details": report.sequence_score.details,
            }

        if report.distribution_score:
            report_dict["distribution_score"] = {
                "score": report.distribution_score.score,
                "weight": report.distribution_score.weight,
                "weighted_score": report.distribution_score.weighted_score,
                "details": report.distribution_score.details,
            }

        reports.append(report_dict)

    return {
        "reports": reports,
        "overall_anomaly_score": result.overall_anomaly_score,
        "dimension_summary": result.dimension_summary,
        "level_distribution": result.level_distribution,
        "summary": result.summary,
        "weights_used": result.weights_used,
    }


# ============== API 路由 ==============

@app.get("/health", response_model=HealthResponse, tags=["系统"])
async def health_check():
    """健康检查接口"""
    return HealthResponse(
        status="healthy",
        version="1.0.0",
        timestamp=datetime.now().isoformat(),
    )


@app.post("/analyze", response_model=AnalyzeResponse, tags=["分析"])
@limiter.limit("60/minute")
async def analyze_file(
    request: Request,
    file: UploadFile = File(..., description="上传文件（支持 CSV、Excel、JSON）"),
    timestamp_column: Optional[str] = Query(None, description="时间戳列名（可选，自动检测）"),
    record_id_column: Optional[str] = Query(None, description="记录ID列名（可选）"),
    weights_interval: Optional[float] = Query(None, ge=0, le=1, description="间隔维度权重"),
    weights_duration: Optional[float] = Query(None, ge=0, le=1, description="时长维度权重"),
    weights_sequence: Optional[float] = Query(None, ge=0, le=1, description="序列维度权重"),
    weights_distribution: Optional[float] = Query(None, ge=0, le=1, description="分布维度权重"),
):
    """
    上传文件并进行分析

    - **file**: 要分析的文件（CSV、Excel、JSON）
    - **timestamp_column**: 时间戳列名（可选）
    - **record_id_column**: 记录ID列名（可选）
    - **weights_***: 各维度权重（0-1）
    """
    # 检查文件类型
    if file.filename:
        file_type = detect_file_type(file.filename)
        if file_type == "unknown":
            return AnalyzeResponse(
                success=False,
                message="不支持的文件类型",
                error="只支持 CSV、Excel、JSON 文件",
            )

    # 读取文件内容到临时文件
    try:
        contents = await file.read()

        # 保存到临时文件（因为加载器需要文件路径）
        with tempfile.NamedTemporaryFile(delete=False, suffix=Path(file.filename or ".tmp").suffix) as tmp:
            tmp.write(contents)
            tmp_path = tmp.name

    except Exception as e:
        return AnalyzeResponse(
            success=False,
            message="读取文件失败",
            error=str(e),
        )

    try:
        # 构建权重字典
        weights = None
        if any(w is not None for w in [weights_interval, weights_duration, weights_sequence, weights_distribution]):
            weights = {}
            if weights_interval is not None:
                weights["interval"] = weights_interval
            if weights_duration is not None:
                weights["duration"] = weights_duration
            if weights_sequence is not None:
                weights["sequence"] = weights_sequence
            if weights_distribution is not None:
                weights["distribution"] = weights_distribution

        # 加载数据
        df = load_data(tmp_path, timestamp_column=timestamp_column)

        # 运行分析
        result = run_analysis(
            df=df,
            timestamp_column=timestamp_column,
            record_id_column=record_id_column,
            weights=weights,
        )

        return AnalyzeResponse(
            success=True,
            message="分析完成",
            data=result,
        )

    except Exception as e:
        return AnalyzeResponse(
            success=False,
            message="分析失败",
            error=str(e),
        )

    finally:
        # 清理临时文件
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)


@app.post("/batch_analyze", response_model=AnalyzeResponse, tags=["分析"])
@limiter.limit("60/minute")
async def batch_analyze(
    request: Request,
    files: List[UploadFile] = File(..., description="上传多个文件（支持 CSV、Excel、JSON）"),
    timestamp_column: Optional[str] = Query(None, description="时间戳列名（可选，自动检测）"),
    record_id_column: Optional[str] = Query(None, description="记录ID列名（可选）"),
):
    """
    批量上传文件并进行分析

    - **files**: 要分析的文件列表（最多 50 个）
    - **timestamp_column**: 时间戳列名（可选）
    - **record_id_column**: 记录ID列名（可选）
    """
    if len(files) > 50:
        return AnalyzeResponse(
            success=False,
            message="文件数量超出限制",
            error="最多支持 50 个文件批量分析",
        )

    all_results = []
    errors = []

    for i, file in enumerate(files):
        # 检查文件类型
        if file.filename:
            file_type = detect_file_type(file.filename)
            if file_type == "unknown":
                errors.append(f"文件 {i+1} ({file.filename}): 不支持的文件类型")
                continue

        # 读取文件
        try:
            contents = await file.read()
            with tempfile.NamedTemporaryFile(delete=False, suffix=Path(file.filename or ".tmp").suffix) as tmp:
                tmp.write(contents)
                tmp_path = tmp.name

            # 加载和分析
            df = load_data(tmp_path, timestamp_column=timestamp_column)
            result = run_analysis(
                df=df,
                timestamp_column=timestamp_column,
                record_id_column=record_id_column,
            )
            result["_file"] = file.filename
            all_results.append(result)

        except Exception as e:
            errors.append(f"文件 {i+1} ({file.filename}): {str(e)}")

        finally:
            if os.path.exists(tmp_path):
                os.unlink(tmp_path)

    if not all_results and errors:
        return AnalyzeResponse(
            success=False,
            message="批量分析失败",
            error="; ".join(errors),
        )

    # 合并结果
    merged = {
        "total_files": len(files),
        "successful": len(all_results),
        "failed": len(errors),
        "results": all_results,
        "errors": errors if errors else None,
    }

    return AnalyzeResponse(
        success=True,
        message=f"批量分析完成（成功 {len(all_results)}/{len(files)}）",
        data=merged,
    )


@app.get("/export/json", tags=["导出"])
async def export_json(
    data: str = Query(..., description="分析结果 JSON 字符串（URL 编码）"),
    filename: str = Query("analysis_result.json", description="导出文件名"),
):
    """
    导出分析结果为 JSON 文件

    - **data**: 分析结果的 JSON 字符串
    - **filename**: 导出的文件名
    """
    try:
        # 解析 JSON 数据并重新格式化
        import json
        result_data = json.loads(data)
        export_content = json.dumps(result_data, ensure_ascii=False, indent=2)

        return StreamingResponse(
            io.BytesIO(export_content.encode("utf-8")),
            media_type="application/json",
            headers={
                "Content-Disposition": f"attachment; filename*=UTF-8''{filename}"
            },
        )

    except Exception as e:
        raise HTTPException(status_code=400, detail=f"导出失败: {str(e)}")


@app.get("/export/csv", tags=["导出"])
async def export_csv(
    data: str = Query(..., description="分析结果 JSON 字符串（URL 编码）"),
    filename: str = Query("analysis_result.csv", description="导出文件名"),
):
    """
    导出分析结果为 CSV 文件

    - **data**: 分析结果的 JSON 字符串
    - **filename**: 导出的文件名
    """
    try:
        import json
        result_data = json.loads(data)

        # 从 reports 列表构建 CSV
        reports = result_data.get("reports", [])
        if not reports:
            # 如果没有 reports，导出整个数据
            csv_content = json.dumps(result_data, ensure_ascii=False, indent=2)
        else:
            # 将 reports 转换为 DataFrame 再导出 CSV
            rows = []
            for report in reports:
                row = {
                    "record_id": report.get("record_id", ""),
                    "overall_score": report.get("overall_score", ""),
                    "anomaly_level": report.get("anomaly_level", ""),
                    "is_suspicious": report.get("is_suspicious", ""),
                }
                # 添加各维度分数
                for dim in ["interval_score", "duration_score", "sequence_score", "distribution_score"]:
                    dim_data = report.get(dim)
                    if dim_data:
                        row[f"{dim}_score"] = dim_data.get("score", "")
                        row[f"{dim}_weighted"] = dim_data.get("weighted_score", "")
                    else:
                        row[f"{dim}_score"] = ""
                        row[f"{dim}_weighted"] = ""
                row["primary_factors"] = "; ".join(report.get("primary_factors", []) or [])
                rows.append(row)

            df = pd.DataFrame(rows)
            csv_content = df.to_csv(index=False, encoding="utf-8-sig")

        return StreamingResponse(
            io.BytesIO(csv_content.encode("utf-8")),
            media_type="text/csv",
            headers={
                "Content-Disposition": f"attachment; filename*=UTF-8''{filename}"
            },
        )

    except Exception as e:
        raise HTTPException(status_code=400, detail=f"导出失败: {str(e)}")


# ============== 启动入口 ==============

def run_server(host: str = None, port: int = None):
    """启动 API 服务器（用于命令行启动）"""
    import uvicorn

    host = host or config.API_HOST
    port = port or config.API_PORT

    uvicorn.run(
        "src.api.main:app",
        host=host,
        port=port,
        reload=False,
    )


if __name__ == "__main__":
    run_server()
