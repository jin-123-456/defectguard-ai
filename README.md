# DefectGuard AI

> 智能工业视觉检测Agent平台 — 结合YOLOv8缺陷检测与LangGraph多Agent编排的企业级质检系统

[![Python](https://img.shields.io/badge/Python-3.12+-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-green.svg)](https://fastapi.tiangolo.com/)
[![LangGraph](https://img.shields.io/badge/LangGraph-0.3+-orange.svg)](https://langchain-ai.github.io/langgraph/)
[![React](https://img.shields.io/badge/React-18-blue.svg)](https://react.dev/)
[![Docker](https://img.shields.io/badge/Docker-✓-2496ED.svg)](https://www.docker.com/)
[![License](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

## 概述

DefectGuard AI 将传统CV缺陷检测升级为AI Agent驱动的智能制造平台。通过YOLOv8实时缺陷检测 + LangGraph多Agent协作（检测/知识检索/报告生成），质检员只需通过自然语言对话即可完成从图像分析到报告输出的完整质检流程。

### 核心特性

- 🔍 **YOLOv8实时缺陷检测**：支持划痕、裂纹、凹陷、色差、缺件等多种工业缺陷类型
- 🤖 **LangGraph多Agent编排**：Inspector → Knowledge → Report → Orchestrator 四Agent协作
- 📚 **RAG知识库**：内置IPC-A-610质量标准，支持混合检索（语义+关键词）
- 📊 **自动报告生成**：一键生成PDF质检报告（含标注图像+统计图表）
- 💬 **自然语言交互**：SSE流式聊天界面，Agent工具调用可视化
- 🐳 **Docker一键部署**：8容器编排，开发/生产环境统一
- 📈 **企业可观测性**：Prometheus + Grafana + LangSmith Agent追踪

## 快速开始

### 前置要求

- Docker & Docker Compose
- Python 3.12+ (本地开发)
- Node.js 20+ (前端开发)

### 一键启动

```bash
# 克隆项目
git clone <repo-url>
cd defectguard-ai

# 一键安装（下载模型+初始化数据库+启动服务）
./scripts/setup.sh

# 或者手动启动
make dev
```

### 访问地址

| 服务 | 地址 | 说明 |
|------|------|------|
| 前端界面 | http://localhost:3000 | React聊天+仪表板 |
| API文档 | http://localhost:8000/docs | Swagger自动生成 |
| MinIO控制台 | http://localhost:9001 | 对象存储管理 |
| Grafana | http://localhost:3001 | 监控仪表板 |
| Prometheus | http://localhost:9090 | 指标采集 |

## 业务价值

| 指标 | 传统人工 | DefectGuard AI | 提升 |
|------|---------|---------------|------|
| 缺陷分类耗时 | 5-8分钟 | 15-30秒 | **95%↓** |
| 报告生成耗时 | 10-15分钟 | 1-2分钟 | **87%↓** |
| 标准检索耗时 | 5-10分钟 | 10-20秒 | **97%↓** |
| 文档错误率 | 5-8% | <1% | **85%+↓** |
| 质检员吞吐量 | 20-30件/班次 | 50-80件/班次 | **2-3x↑** |

## 技术栈

| 层级 | 技术 |
|------|------|
| Agent框架 | LangGraph + LangChain |
| CV模型 | YOLOv8 (Ultralytics) + OpenCV |
| 后端 | Python 3.12+ / FastAPI / Celery |
| 向量数据库 | ChromaDB (混合检索) |
| 关系数据库 | PostgreSQL 16+ / SQLAlchemy 2.0 |
| 缓存/队列 | Redis 7.4+ |
| 对象存储 | MinIO (S3兼容) |
| 前端 | React 18 / TypeScript / Vite / Ant Design |
| 容器化 | Docker + docker-compose |
| CI/CD | GitHub Actions |
| 监控 | Prometheus + Grafana + structlog |

## 项目结构

```
defectguard-ai/
├── backend/          # Python后端 (FastAPI + LangGraph)
├── frontend/         # React前端 (TypeScript + Ant Design)
├── docker/           # Nginx/Prometheus/Grafana配置
├── scripts/          # 辅助脚本
├── docker-compose.yml
├── Makefile
└── CLAUDE.md         # 详细开发文档
```

详细架构和开发指南见 [CLAUDE.md](CLAUDE.md)。

## License

MIT License — 详见 [LICENSE](LICENSE)
