"""API 接口集成测试"""

import io
import json
import pytest
from fastapi.testclient import TestClient

from src.api.main import app


client = TestClient(app)


class TestHealthEndpoint:
    """健康检查接口测试"""

    def test_health_check(self):
        """测试健康检查接口返回正确状态"""
        response = client.get("/health")
        assert response.status_code == 200

        data = response.json()
        assert data["status"] == "healthy"
        assert "version" in data
        assert "timestamp" in data


class TestAnalyzeEndpoint:
    """单文件分析接口测试"""

    def test_analyze_csv_success(self):
        """测试 CSV 文件分析成功"""
        # 创建测试 CSV 数据
        csv_content = """record_id,timestamp,content
1,2024-01-01 08:00:00,开始书写
1,2024-01-01 08:00:30,继续书写
1,2024-01-01 08:01:00,完成
2,2024-01-01 09:00:00,开始
2,2024-01-01 09:00:05,快速复制
2,2024-01-01 09:00:06,粘贴完成
"""

        files = {"file": ("test.csv", io.BytesIO(csv_content.encode("utf-8")), "text/csv")}

        response = client.post(
            "/analyze",
            files=files,
            data={"timestamp_column": "timestamp", "record_id_column": "record_id"},
        )

        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert "data" in data
        assert "reports" in data["data"]

    def test_analyze_unsupported_file_type(self):
        """测试不支持的文件类型"""
        files = {"file": ("test.txt", io.BytesIO(b"some content"), "text/plain")}

        response = client.post("/analyze", files=files)

        assert response.status_code == 200
        data = response.json()
        assert data["success"] is False
        assert "只支持" in data["error"] and "CSV" in data["error"]

    def test_analyze_with_weights(self):
        """测试带权重参数的分析"""
        csv_content = """timestamp
2024-01-01 08:00:00
2024-01-01 08:00:30
2024-01-01 08:01:00
"""

        files = {"file": ("test.csv", io.BytesIO(csv_content.encode("utf-8")), "text/csv")}

        response = client.post(
            "/analyze",
            files=files,
            data={
                "timestamp_column": "timestamp",
                "weights_interval": 0.5,
                "weights_duration": 0.3,
                "weights_sequence": 0.1,
                "weights_distribution": 0.1,
            },
        )

        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True

    def test_analyze_invalid_csv(self):
        """测试无效 CSV 文件"""
        csv_content = """col1,col2
"""

        files = {"file": ("test.csv", io.BytesIO(csv_content.encode("utf-8")), "text/csv")}

        response = client.post("/analyze", files=files)

        # 应该返回成功但分析失败（因为没有时间戳列）
        data = response.json()
        assert data["success"] is False
        assert data["error"] is not None


class TestBatchAnalyzeEndpoint:
    """批量分析接口测试"""

    def test_batch_analyze_empty(self):
        """测试空文件列表"""
        response = client.post("/batch_analyze", files=[])

        # FastAPI 会返回 422（验证错误）
        assert response.status_code == 422

    def test_batch_analyze_too_many_files(self):
        """测试文件数量超出限制"""
        csv_content = """timestamp
2024-01-01 08:00:00
"""

        # 创建 51 个文件
        files = [
            ("files", (f"test{i}.csv", io.BytesIO(csv_content.encode("utf-8")), "text/csv"))
            for i in range(51)
        ]

        response = client.post("/batch_analyze", files=files)

        data = response.json()
        assert data["success"] is False
        assert "50" in data["error"]

    def test_batch_analyze_two_files(self):
        """测试批量分析两个文件"""
        csv_content = """timestamp,record_id
2024-01-01 08:00:00,1
2024-01-01 08:00:30,1
2024-01-01 09:00:00,2
2024-01-01 09:00:30,2
"""

        files = [
            ("files", ("test1.csv", io.BytesIO(csv_content.encode("utf-8")), "text/csv")),
            ("files", ("test2.csv", io.BytesIO(csv_content.encode("utf-8")), "text/csv")),
        ]

        response = client.post(
            "/batch_analyze",
            files=files,
            data={"timestamp_column": "timestamp", "record_id_column": "record_id"},
        )

        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["data"]["total_files"] == 2
        assert data["data"]["successful"] == 2


class TestExportEndpoints:
    """导出接口测试"""

    def test_export_json_invalid_data(self):
        """测试导出无效 JSON 数据"""
        response = client.get(
            "/export/json",
            params={"data": "not valid json", "filename": "test.json"},
        )

        assert response.status_code == 400

    def test_export_json_valid_data(self):
        """测试导出有效 JSON 数据"""
        test_data = {
            "reports": [
                {
                    "record_id": "1",
                    "overall_score": 0.5,
                    "anomaly_level": "suspected",
                    "is_suspicious": True,
                    "primary_factors": ["时间间隔异常"],
                }
            ],
            "overall_anomaly_score": 0.5,
        }

        response = client.get(
            "/export/json",
            params={"data": json.dumps(test_data), "filename": "test.json"},
        )

        assert response.status_code == 200
        assert response.headers["content-type"] == "application/json"

    def test_export_csv_valid_data(self):
        """测试导出 CSV 数据"""
        test_data = {
            "reports": [
                {
                    "record_id": "1",
                    "overall_score": 0.5,
                    "anomaly_level": "suspected",
                }
            ],
        }

        response = client.get(
            "/export/csv",
            params={"data": json.dumps(test_data), "filename": "test.csv"},
        )

        assert response.status_code == 200
        assert "text/csv" in response.headers["content-type"]


class TestCORSConfiguration:
    """CORS 配置测试"""

    def test_cors_headers(self):
        """测试 CORS 中间件已配置（通过检查 app 是否有 middleware）"""
        # FastAPI TestClient 不实际添加 CORS 头，检查 middleware 配置即可
        assert len(app.user_middleware) > 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
