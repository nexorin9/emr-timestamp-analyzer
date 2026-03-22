# 贡献指南

感谢您对本项目的兴趣！我们欢迎任何形式的贡献，包括但不限于代码优化、功能扩展、文档完善和 Bug 修复。

## 如何贡献

### 报告问题

如果您发现任何问题或有任何建议，请通过 GitHub Issues 提交。请包含以下信息：
- 清晰的问题描述
- 复现步骤（如适用）
- 预期行为与实际行为
- 环境信息（Python 版本、操作系统等）

### 代码贡献

1. **Fork 本仓库**
2. **创建您的特性分支** (`git checkout -b feature/amazing-feature`)
3. **提交您的更改** (`git commit -m 'Add some amazing feature'`)
4. **推送到分支** (`git push origin feature/amazing-feature`)
5. **创建 Pull Request**

### 开发环境设置

```bash
# 克隆仓库
git clone <repo-url>
cd emr-timestamp-analyzer

# 创建虚拟环境
python -m venv .venv
source .venv/bin/activate  # Linux/Mac
# 或
.venv\Scripts\activate   # Windows

# 安装依赖
pip install -r requirements.txt

# 安装开发依赖
pip install pytest pytest-cov ruff mypy

# 运行测试
pytest

# 代码检查
ruff check .
mypy src/
```

### 代码规范

- 遵循 PEP 8 代码风格
- 使用有意义的变量和函数命名
- 为新功能添加单元测试
- 更新相关文档

### Pull Request 指南

- PR 描述应清楚说明所做的更改
- 确保所有测试通过
- 确保代码通过 lint 检查
- 如有 API 变更，更新 API 文档

## 功能建议

如果您有新功能的想法，欢迎提交 Feature Request。好的功能建议应该：
- 清晰描述功能目标和用途
- 说明该功能如何解决实际问题
- 提供可能的技术实现思路（可选）

## 许可

通过贡献代码，您同意您的代码将按照项目 LICENSE（Apache 2.0）授权。
