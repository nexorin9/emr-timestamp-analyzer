# EMR 时间戳异常检测 API 文档

## 概述

EMR 时间戳异常检测 API 提供病历书写时间戳的异常检测功能，帮助医院质控科和医务科识别疑似后补病历，降低医疗文书风险。

**Base URL**: `http://localhost:8000`

**API 文档**: `http://localhost:8000/docs` (Swagger UI) / `http://localhost:8000/redoc` (ReDoc)

---

## 认证与限制

| 限制类型 | 阈值 |
|---------|------|
| 请求频率 | 单 IP 每分钟 60 次 |
| 单文件大小 | 最大 50MB |
| 批量文件数 | 最多 50 个文件 |

---

## 接口列表

### 健康检查

#### `GET /health`

检查服务是否正常运行。

**响应示例**:

```json
{
  "status": "healthy",
  "version": "1.0.0",
  "timestamp": "2024-01-15T10:30:00"
}
```

---

### 单文件分析

#### `POST /analyze`

上传并分析单个文件。

**请求**:

- Content-Type: `multipart/form-data`
- 文件: `file` (必需)

**参数**:

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| file | file | 是 | 上传文件（CSV/Excel/JSON） |
| timestamp_column | string | 否 | 时间戳列名（自动检测） |
| record_id_column | string | 否 | 记录ID列名（自动检测） |
| weights_interval | float | 否 | 时间间隔维度权重 (0-1) |
| weights_duration | float | 否 | 书写时长维度权重 (0-1) |
| weights_sequence | float | 否 | 操作序列维度权重 (0-1) |
| weights_distribution | float | 否 | 时间分布维度权重 (0-1) |

**响应示例**:

```json
{
  "success": true,
  "message": "分析完成",
  "data": {
    "reports": [
      {
        "record_id": "1",
        "overall_score": 0.75,
        "anomaly_level": "高度疑似",
        "is_suspicious": true,
        "primary_factors": ["时间间隔异常", "操作序列异常"],
        "interval_score": {
          "score": 0.8,
          "weight": 0.25,
          "weighted_score": 0.2,
          "details": {}
        }
      }
    ],
    "overall_anomaly_score": 0.75,
    "level_distribution": {
      "normal": 5,
      "suspected": 3,
      "highly_suspected": 2
    }
  }
}
```

**异常级别说明**:

| 级别 | 分数范围 | 说明 |
|------|---------|------|
| normal | < 0.3 | 正常 |
| suspected | 0.3 - 0.6 | 疑似异常 |
| highly_suspected | > 0.6 | 高度疑似异常 |

---

### 批量分析

#### `POST /batch_analyze`

批量上传并分析多个文件。

**请求**:

- Content-Type: `multipart/form-data`
- 文件列表: `files` (必需，最多 50 个)

**参数**:

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| files | List[file] | 是 | 文件列表（最多 50 个） |
| timestamp_column | string | 否 | 时间戳列名 |
| record_id_column | string | 否 | 记录ID列名 |

**响应示例**:

```json
{
  "success": true,
  "message": "批量分析完成（成功 2/3）",
  "data": {
    "total_files": 3,
    "successful": 2,
    "failed": 1,
    "results": [...],
    "errors": ["文件 3 (data.xlsx): 不支持的文件类型"]
  }
}
```

---

### 导出 JSON

#### `GET /export/json`

将分析结果导出为 JSON 文件。

**参数**:

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| data | string | 是 | 分析结果的 JSON 字符串（URL 编码） |
| filename | string | 否 | 导出文件名（默认: analysis_result.json） |

---

### 导出 CSV

#### `GET /export/csv`

将分析结果导出为 CSV 文件。

**参数**:

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| data | string | 是 | 分析结果的 JSON 字符串（URL 编码） |
| filename | string | 否 | 导出文件名（默认: analysis_result.csv） |

---

## 错误响应格式

所有错误均返回统一格式：

```json
{
  "success": false,
  "error": {
    "message": "错误描述",
    "code": "ERROR_CODE",
    "timestamp": "2024-01-15T10:30:00",
    "request_id": "abc12345",
    "details": {}
  }
}
```

**错误码说明**:

| 错误码 | HTTP 状态码 | 说明 |
|--------|-------------|------|
| VALIDATION_ERROR | 422 | 请求参数验证失败 |
| FILE_TYPE_ERROR | 415 | 不支持的文件类型 |
| ANALYSIS_ERROR | 500 | 分析过程出错 |
| RATE_LIMIT_EXCEEDED | 429 | 请求频率超限 |
| HTTP_ERROR | - | 其他 HTTP 错误 |
| INTERNAL_ERROR | 500 | 服务器内部错误 |

---

## 使用示例

### cURL

```bash
# 健康检查
curl http://localhost:8000/health

# 分析 CSV 文件
curl -X POST http://localhost:8000/analyze \
  -F "file=@data/sample_normal.csv"

# 带参数分析
curl -X POST http://localhost:8000/analyze \
  -F "file=@data/sample_normal.csv" \
  -F "timestamp_column=timestamp" \
  -F "record_id_column=record_id" \
  -F "weights_interval=0.5"

# 导出 JSON
curl "http://localhost:8000/export/json?data=%7B%22reports%22%3A%5B%5D%7D&filename=test.json"
```

### Python

```python
import requests

# 健康检查
resp = requests.get("http://localhost:8000/health")
print(resp.json())

# 分析文件
with open("data/sample_normal.csv", "rb") as f:
    resp = requests.post(
        "http://localhost:8000/analyze",
        files={"file": f},
        data={"timestamp_column": "timestamp"}
    )
print(resp.json())

# 批量分析
files = [
    ("files", ("a.csv", open("a.csv", "rb"), "text/csv")),
    ("files", ("b.csv", open("b.csv", "rb"), "text/csv")),
]
resp = requests.post("http://localhost:8000/batch_analyze", files=files)
print(resp.json())
```

---

## 启动服务

```bash
# 使用 uvicorn 直接启动
uvicorn src.api.main:app --host 0.0.0.0 --port 8000

# 或使用项目脚本
./scripts/run_api.sh
.\scripts\run_api.bat
```
