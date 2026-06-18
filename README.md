# Multimodal RAG OCR System

多模态文档检索RAG系统 - OCR方向

## 项目概述

基于OCR的多模态文档检索RAG系统，支持PDF文档的智能解析、向量化存储和语义检索问答。

## 系统架构

```
PDF上传 → 信息提取(OCR/VLM) → 文本切分 → 向量化存储 → 语义检索 → LLM对话
```

### 核心服务

| 服务 | 端口 | 职责 |
|------|------|------|
| PDF提取服务 | 8006 | PDF上传 + 内容提取（支持MinerU/PaddleOCR/DeepSeek OCR） |
| 文本切分服务 | 8001 | Markdown智能分块（V1/V2双版本） |
| 向量数据库服务 | 8000 | Milvus管理 + Embedding + 语义检索 |
| 对话检索服务 | 8501 | RAG问答 + 重排序 + 流式输出 |
| 前端 | 5173 | React + Vite + TailwindCSS |

## 技术栈

- **后端**: FastAPI + Milvus + OpenAI SDK
- **前端**: React 18 + TypeScript + TailwindCSS + Radix UI
- **OCR引擎**: MinerU 2.5.4 / PaddleOCR-VL / DeepSeek OCR
- **向量数据库**: Milvus 2.x (Docker)
- **Embedding**: 阿里云 text-embedding-v4 (可替换)
- **LLM**: 通义千问/GPT系列 (OpenAI兼容接口)

## 快速启动

### 1. 环境准备

```bash
# Python 依赖
cd backend
pip install -r requirements.txt

# 前端依赖
cd frontend
npm install
```

### 2. 配置环境变量

编辑 `backend/.env`，配置：
- LLM API (MODEL_URL, API_KEY, MODEL_NAME)
- Embedding服务 (EMBEDDING_URL, EMBEDDING_MODEL_NAME, EMBEDDING_API_KEY)
- Milvus连接 (MILVUS_HOST, MILVUS_PORT)
- OCR服务地址 (MINERU_API_URL, PADDLEOCR_VL_API_URL, DEEPSEEK_OCR_API_URL)

### 3. 启动服务

```bash
# 启动Milvus向量数据库 (Docker)
cd backend/Database/milvus_server
docker-compose up -d

# 启动后端所有服务
cd backend
bash start_all_services.sh

# 启动前端
cd frontend
npm run dev
```

## 项目结构

```
├── backend/
│   ├── Information-Extraction/    # PDF信息提取（V1快速/精确 + V2 OCR 2.0）
│   ├── Text_segmentation/         # Markdown文本切分（4种策略）
│   ├── Database/milvus_server/    # Milvus向量数据库API
│   ├── chat/                      # RAG对话服务
│   ├── knowledge-management/      # 知识库管理
│   ├── knowledge-base-api/        # 知识库REST API（备选方案）
│   └── fastapi-document-retrieval/# 文档检索API（备选方案）
├── frontend/                      # React前端
│   ├── components/                # UI组件
│   └── src/                       # API和配置
└── minerU/MinerU_2_5_4/          # MinerU文档解析引擎
```

## License

MIT
