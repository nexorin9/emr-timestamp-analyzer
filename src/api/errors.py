"""统一错误响应处理模块"""

from typing import Any, Dict, Optional
from datetime import datetime
from fastapi import Request, HTTPException
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
import time
import uuid


class APIError(Exception):
    """统一 API 错误基类"""

    def __init__(
        self,
        message: str,
        code: str = "API_ERROR",
        details: Optional[Dict[str, Any]] = None,
        status_code: int = 500,
    ):
        self.message = message
        self.code = code
        self.details = details or {}
        self.status_code = status_code
        super().__init__(self.message)


class ValidationError(APIError):
    """数据验证错误"""

    def __init__(self, message: str, details: Optional[Dict[str, Any]] = None):
        super().__init__(
            message=message,
            code="VALIDATION_ERROR",
            details=details,
            status_code=422,
        )


class FileTypeError(APIError):
    """不支持的文件类型"""

    def __init__(self, message: str = "不支持的文件类型"):
        super().__init__(
            message=message,
            code="FILE_TYPE_ERROR",
            status_code=415,
        )


class AnalysisError(APIError):
    """分析过程错误"""

    def __init__(self, message: str, details: Optional[Dict[str, Any]] = None):
        super().__init__(
            message=message,
            code="ANALYSIS_ERROR",
            details=details,
            status_code=500,
        )


class RateLimitError(APIError):
    """请求频率超限"""

    def __init__(self, message: str = "请求过于频繁，请稍后再试"):
        super().__init__(
            message=message,
            code="RATE_LIMIT_EXCEEDED",
            status_code=429,
        )


class ErrorResponse:
    """统一错误响应格式"""

    @staticmethod
    def format(
        message: str,
        code: str = "API_ERROR",
        details: Optional[Dict[str, Any]] = None,
        request_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """格式化错误响应"""
        response = {
            "success": False,
            "error": {
                "message": message,
                "code": code,
                "timestamp": datetime.now().isoformat(),
            },
        }
        if details:
            response["error"]["details"] = details
        if request_id:
            response["error"]["request_id"] = request_id
        return response

    @staticmethod
    def from_exception(exc: APIError, request_id: Optional[str] = None) -> Dict[str, Any]:
        """从 APIError 异常创建错误响应"""
        return ErrorResponse.format(
            message=exc.message,
            code=exc.code,
            details=exc.details,
            request_id=request_id,
        )


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    """请求日志记录中间件"""

    def __init__(self, app, logger=None):
        super().__init__(app)
        self.logger = logger

    async def dispatch(self, request: Request, call_next):
        # 生成请求 ID
        request_id = str(uuid.uuid4())[:8]
        request.state.request_id = request_id

        # 记录开始时间
        start_time = time.time()

        # 获取客户端信息
        client_ip = request.client.host if request.client else "unknown"
        user_agent = request.headers.get("user-agent", "unknown")

        # 记录请求
        if self.logger:
            self.logger.info(
                f"[{request_id}] {request.method} {request.url.path} - "
                f"Client: {client_ip} - UA: {user_agent[:50]}"
            )

        try:
            response = await call_next(request)

            # 计算耗时
            duration = time.time() - start_time

            # 记录响应
            if self.logger:
                self.logger.info(
                    f"[{request_id}] {request.method} {request.url.path} - "
                    f"Status: {response.status_code} - Duration: {duration:.3f}s"
                )

            # 将请求 ID 添加到响应头
            response.headers["X-Request-ID"] = request_id

            return response

        except Exception as e:
            duration = time.time() - start_time
            if self.logger:
                self.logger.error(
                    f"[{request_id}] {request.method} {request.url.path} - "
                    f"Error: {str(e)} - Duration: {duration:.3f}s"
                )
            raise


async def api_error_handler(request: Request, exc: APIError) -> JSONResponse:
    """API 错误异常处理器"""
    request_id = getattr(request.state, "request_id", None)
    return JSONResponse(
        status_code=exc.status_code,
        content=ErrorResponse.from_exception(exc, request_id=request_id),
    )


async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
    """HTTP 异常处理器（将 HTTPException 转换为统一格式）"""
    request_id = getattr(request.state, "request_id", None)
    return JSONResponse(
        status_code=exc.status_code,
        content=ErrorResponse.format(
            message=exc.detail,
            code="HTTP_ERROR",
            request_id=request_id,
        ),
    )


async def generic_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """通用异常处理器（捕获所有未处理的异常）"""
    request_id = getattr(request.state, "request_id", None)

    # 记录详细错误信息
    import traceback
    error_detail = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))

    # 不向客户端暴露内部错误细节
    return JSONResponse(
        status_code=500,
        content=ErrorResponse.format(
            message="服务器内部错误，请联系管理员或查看服务器日志",
            code="INTERNAL_ERROR",
            details={"request_id": request_id} if request_id else {},
            request_id=request_id,
        ),
    )
