# ── 第一阶段：构建前端 ────────────────────────────────────────
FROM node:22-alpine AS builder

WORKDIR /app

COPY package*.json ./
RUN npm config set registry https://registry.npmmirror.com
RUN npm ci

COPY . .
RUN npm run build

# ── 第二阶段：Nginx 托管静态文件 ──────────────────────────────
FROM nginx:alpine

# 复制构建产物
COPY --from=builder /app/dist /usr/share/nginx/html

# 复制 Nginx 配置（处理 SPA 路由 + 反向代理到后端）
COPY nginx.conf /etc/nginx/conf.d/default.conf

EXPOSE 80
