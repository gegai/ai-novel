# ── 第一阶段：安装依赖 ────────────────────────────────────────
FROM python:3.11-slim AS builder

WORKDIR /app

RUN tee /etc/apt/sources.list > /dev/null << 'EOF'
# 默认注释了源码镜像以提高 apt update 速度，如有需要可自行取消注释
deb https://mirrors.tuna.tsinghua.edu.cn/debian/ trixie main contrib non-free non-free-firmware
deb https://mirrors.tuna.tsinghua.edu.cn/debian/ trixie-updates main contrib non-free non-free-firmware
deb https://mirrors.tuna.tsinghua.edu.cn/debian/ trixie-backports main contrib non-free non-free-firmware

# 以下安全更新软件源包含了官方源与镜像站配置，如有需要可自行修改注释切换
deb https://security.debian.org/debian-security trixie-security main contrib non-free non-free-firmware
EOF


# 系统依赖
RUN apt-get update && apt-get install -y gcc && rm -rf /var/lib/apt/lists/*

# 安装 Python 依赖（利用 layer 缓存，依赖变化才重新安装）
COPY pyproject.toml .
RUN pip config set global.index-url https://mirrors.tuna.tsinghua.edu.cn/pypi/web/simple

RUN pip install --no-cache-dir --prefix=/install .
RUN pip install bcrypt==4.0.1 --prefix=/install
# ── 第二阶段：运行镜像 ────────────────────────────────────────
FROM python:3.11-slim

WORKDIR /app

# 复制已安装的依赖
COPY --from=builder /install /usr/local

# 复制应用代码
COPY app/ ./app/

# 创建数据目录
RUN mkdir -p /app/data /app/logs

# 预下载 embedding 模型（约 400MB，构建时下载避免运行时延迟）
# 如网络受限，可注释掉此行，首次启动时自动下载
# RUN python -c "\
# from sentence_transformers import SentenceTransformer; \
# import os; \
# os.environ['SENTENCE_TRANSFORMERS_HOME'] = '/app/data/embedding'; \
# SentenceTransformer('sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2'); \
# print('Embedding model downloaded.')"

ENV PYTHONUNBUFFERED=1
ENV SENTENCE_TRANSFORMERS_HOME=/app/data/embedding
ENV TRANSFORMERS_OFFLINE=1

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
