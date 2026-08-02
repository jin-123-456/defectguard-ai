# DefectGuard AI — 智能工业视觉检测Agent平台

## 项目概述

DefectGuard AI 是一个企业级多Agent智能工业视觉检测平台，结合YOLOv8缺陷检测与LangGraph多Agent编排，实现从图像采集、缺陷识别、根因分析到自动生成质检报告的完整AI驱动闭环。

**技术栈**: Python 3.12+ / FastAPI / LangGraph / LangChain / YOLOv8 / OpenCV / ChromaDB / PostgreSQL / Redis / Celery / MinIO / Docker / React 18+ / TypeScript / Ant Design

## 业务场景

制造业（电子/汽车零部件）产线质检自动化：
- 传统流程：质检员手动查看图像 → 分类缺陷 → 查阅标准 → 撰写报告（15-30分钟/事件）
- AI Agent流程：上传图像 → Inspector Agent自动检测 → Knowledge Agent检索标准 → Report Agent生成报告（1-2分钟/事件）
- 核心价值：**缺陷分类耗时降低95%、报告生成降低87%、文档错误率降低85%+**

## 系统架构

```
Nginx → React Frontend / FastAPI REST / SSE Streaming
         ↓
    API Gateway (Auth / Rate Limit / Logger)
         ↓
    ┌────────────┬──────────────┬─────────────┐
    │ LangGraph  │   Celery     │   MinIO/S3  │
    │ Agent RT   │   Task Queue │   Storage   │
    │            │              │             │
    │ 4 Agents:  │  - CV推理   │  - 原始图像 │
    │ Orchestrator│ - 报告生成 │  - 标注图像 │
    │ Inspector  │  - 批处理   │  - PDF报告  │
    │ Knowledge  │              │             │
    │ Report     │              │             │
    └────────────┴──────────────┴─────────────┘
         ↓
    Data Layer: PostgreSQL / ChromaDB / Redis
         ↓
    Observability: Prometheus / Grafana / LangSmith
```

## 多Agent设计

| Agent | 职责 | 关键工具 |
|-------|------|---------|
| **Orchestrator** | 意图分类+路由（显式条件路由） | 正则+embedding匹配 |
| **Inspector** | CV推理、缺陷描述、严重度评估 | YOLOv8推理、OpenCV标注 |
| **Knowledge** | RAG混合检索、标准引用 | ChromaDB语义+BM25检索 |
| **Report** | 质检报告生成 | Jinja2+WeasyPrint (PDF) |

## 项目结构

```
defectguard-ai/
├── backend/
│   ├── app/
│   │   ├── main.py              # FastAPI入口
│   │   ├── config.py            # Pydantic Settings
│   │   ├── api/v1/              # REST API路由
│   │   │   ├── auth.py          # 认证
│   │   │   ├── chat.py          # SSE流式聊天 ★核心★
│   │   │   ├── inspections.py   # 图像上传+检测
│   │   │   ├── knowledge.py     # 知识库
│   │   │   ├── reports.py       # 报告
│   │   │   └── dashboard.py     # 仪表板
│   │   ├── agents/              # LangGraph Agent ★核心★
│   │   │   ├── graph.py         # StateGraph定义
│   │   │   ├── state.py         # AgentState
│   │   │   ├── orchestrator.py  # 编排Agent
│   │   │   ├── inspector.py     # 检测Agent
│   │   │   ├── knowledge_agent.py # 知识Agent
│   │   │   ├── report_agent.py  # 报告Agent
│   │   │   └── tools/           # Agent工具
│   │   ├── core/                # 基础设施
│   │   │   ├── database.py      # SQLAlchemy
│   │   │   ├── security.py      # JWT
│   │   │   ├── storage.py       # S3/MinIO
│   │   │   └── celery_app.py    # Celery
│   │   ├── models/              # ORM模型
│   │   ├── schemas/             # Pydantic Schema
│   │   ├── services/            # 业务逻辑
│   │   └── tasks/               # Celery任务
│   └── tests/                   # 测试
├── frontend/
│   └── src/
│       ├── api/                 # API客户端（SSE流式）
│       ├── components/chat/     # 聊天组件 ★核心★
│       ├── hooks/useChat.ts     # SSE流式Hook ★核心★
│       ├── pages/               # 页面
│       └── stores/              # Zustand状态
├── docker/                      # Nginx/Prometheus/Grafana配置
├── scripts/                     # 辅助脚本
├── docker-compose.yml           # 8容器编排
└── Makefile
```

## 快速开始

```bash
# 1. 克隆项目
git clone <repo-url> && cd defectguard-ai

# 2. 一键启动（需要Docker）
./scripts/setup.sh

# 3. 访问
# 前端: http://localhost:3000
# API文档: http://localhost:8000/docs
# MinIO控制台: http://localhost:9001
# Grafana: http://localhost:3001
```

## 开发命令

```bash
make dev           # 启动开发环境（docker-compose.dev.yml）
make test          # 运行所有测试
make lint          # 代码检查
make migrate       # 运行数据库迁移
make seed          # 填充测试数据
make build         # 构建Docker镜像
```

## 环境变量

复制 `.env.example` 为 `.env` 并配置：

```bash
# LLM配置
LLM_PROVIDER=ollama          # openai | ollama
OPENAI_API_KEY=sk-xxx
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=llama3.2

# 数据库
POSTGRES_DSN=postgresql+asyncpg://defectguard:defectguard@localhost:5432/defectguard

# Redis
REDIS_URL=redis://localhost:6379/0

# MinIO
MINIO_ENDPOINT=localhost:9000
MINIO_ACCESS_KEY=minioadmin
MINIO_SECRET_KEY=minioadmin

# JWT
JWT_SECRET_KEY=your-secret-key-change-in-production
JWT_ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=30
```

## 关键设计决策

1. **显式条件路由**: 使用正则+embedding匹配进行Agent路由，而非LLM自主决定——避免非确定性
2. **PostgreSQL Checkpointing**: Agent状态持久化，支持故障恢复
3. **Celery异步任务**: 进程隔离+自动重试+优先级队列，企业级异步处理模式
4. **ChromaDB嵌入式向量库**: 零基础设施，通过VectorStore接口可随时切换Qdrant/Weaviate
5. **双LLM策略**: OpenAI（生产）+ Ollama（本地免费开发），工厂模式无缝切换
6. **MinIO S3兼容**: boto3代码与AWS S3完全一致，消除环境差异
7. **SSE流式**: Agent响应天然单向流式，比WebSocket更简单、代理友好

## 测试策略

- **单元测试**: pytest + pytest-asyncio（后端服务层、工具函数）
- **集成测试**: Agent路由正确性、RAG检索质量、CV推理精度
- **E2E测试**: Playwright（登录→上传图像→对话→生成报告 关键路径）
- **目标覆盖率**: 后端 >80%，前端 >60%

## Agent开发指南

### 添加新Agent

1. 在 `backend/app/agents/prompts/` 中创建Prompt模板
2. 在 `backend/app/agents/tools/` 中定义工具函数
3. 在 `backend/app/agents/` 中创建Agent节点函数
4. 在 `backend/app/agents/graph.py` 中注册节点和条件边

### Agent状态结构

```python
class AgentState(TypedDict):
    messages: Annotated[List[BaseMessage], add_messages]  # 对话历史
    session_id: str
    user_id: int
    current_intent: str  # inspect | query_knowledge | generate_report | chat
    inspection_result: Optional[dict]  # CV检测结果
    knowledge_results: List[dict]  # RAG检索结果
    report_data: Optional[dict]  # 报告数据
```

## 技术债务和未来扩展

- [ ] 多产线多模型管理
- [ ] 人机协同审核（低置信度→人工队列）
- [ ] 持续学习（人工修正→训练数据→微调）
- [ ] 企业微信/钉钉机器人集成
- [ ] 中文质检术语深度支持
- [ ] GPU推理加速（TensorRT/ONNX Runtime）
