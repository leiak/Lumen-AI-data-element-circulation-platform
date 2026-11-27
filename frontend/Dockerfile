# decp 前端镜像：node 构建静态产物 → nginx 托管并同源反代 /api.decp/
#
# 构建上下文是仓库根目录（deploy/docker-compose.yml 中 context: ..），
# 因此这里的 COPY 路径带 frontend/ 前缀。

FROM node:24-bookworm-slim AS builder

ENV PNPM_HOME=/pnpm \
    PATH=/pnpm:$PATH \
    npm_config_registry=https://registry.npmmirror.com

# 用已缓存的 node 基础镜像，避免本机拉取 Docker Hub 基础镜像超时
RUN npm install -g pnpm@10.23.0

WORKDIR /app

# 先装依赖，利用镜像层缓存
COPY frontend/package.json frontend/pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile

COPY frontend/ ./
# 构建期只做打包，类型检查在本地/CI 用 pnpm typecheck 单独执行
RUN pnpm build:only


FROM nginx:1.25-alpine

COPY --from=builder /app/dist /usr/share/nginx/html
COPY frontend/nginx.conf /etc/nginx/nginx.conf
# 复用网关的代理头配置
COPY deploy/nginx/decp-proxy.conf /etc/nginx/decp-proxy.conf

EXPOSE 80

CMD ["nginx", "-g", "daemon off;"]
