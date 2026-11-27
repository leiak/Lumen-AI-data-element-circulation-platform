# 数据要素流通平台（DECP）· 本机部署

按《数据要素流通平台》设计文档实现的后端微服务群 + 前端运营管理端，
本文件说明**本机 Docker 部署与访问方式**。

> 📄 **设计文档**：[`doc/`](doc/) 存放从完整设计文档集抽出的**简版设计**（微应用划分、
> 功能点契约、状态机、错误码、接口清单、数据模型、性能与安全约束）。
> 完整版设计文档集在 `1126-data-element-circulation-platform/`（不入版本库）。

---

## 1. 一键启动

```bash
cd deploy
docker compose up -d --build
```

首次启动会初始化 MySQL（`db/ddl/*.sql` 自动执行）、Redis、Kafka、MinIO，
并构建后端与前端两个镜像。约 1~2 分钟。

```bash
cd deploy && docker compose ps        # 查看容器状态
cd deploy && docker compose logs -f ms09-03-003   # 看某个微服务日志
```

> **重建微服务容器后要重启网关**：`circulation-nginx` 在启动时解析一次上游容器 IP，
> 微服务容器重建后 IP 变化，网关会持续 502。执行 `docker compose restart nginx` 即可。
> （`circulation-frontend` 每次 `up -d` 都会被重建，不受影响。）

## 2. 访问入口

| 入口 | 地址 | 说明 |
|---|---|---|
| **前端管理端** | <http://localhost:8080/> | Vue3 + TypeScript + Element Plus，运营管理端 + 供方工作台 |
| API 网关 | <http://localhost/api.decp/ms01-01-001/...> | 8 个微服务的统一入口 |
| Swagger UI | <http://localhost:8090/docs>（逐服务） | 每个微服务独立端口，接口清单见下表 |

前端与接口**同源**：前端容器内的 nginx 把 `/api.decp/` 反代到 8 个微服务，
浏览器不产生跨域请求，也不需要任何 CORS 配置。

### 微服务端口

| 服务码 | 名称 | 端口 | 容器名 |
|---|---|---|---|
| ms01-01-001 | 用户组织档案服务 | 8090 | circulation-ms01-01-001 |
| ms09-01-002 | 数据产品档案服务 | 8091 | circulation-ms09-01-002 |
| ms01-03-001 | 合规审查服务 | 8110 | circulation-ms01-03-001 |
| ms09-03-002 | 挂牌交易服务 | 8111 | circulation-ms09-03-002 |
| ms09-03-003 | 数据交付服务 | 8112 | circulation-ms09-03-003 |
| ms03-03-004 | 结算分账服务 | 8113 | circulation-ms03-03-004 |
| ms03-04-001 | 对账统计服务 | 8120 | circulation-ms03-04-001 |
| ms08-05-001 | 审计日志服务 | 8130 | circulation-ms08-05-001 |

中间件（均以 `circulation-` 开头）：

| 组件 | 容器名 | 宿主端口 | 说明 |
|---|---|---|---|
| MySQL | circulation-mysql | 13308 | 本机已占用 3306，故映射 13308 |
| Redis | circulation-redis | 16381 | 本机已占用 6379，故映射 16381 |
| Kafka | circulation-kafka | 9092 | 事件总线 |
| MinIO | circulation-minio | 9000 / 9001 | 对象存储控制台 |
| 网关 | circulation-nginx | 80 | `/api.decp/<服务码>/` 路由 |
| 前端 | circulation-frontend | 8080 | 静态产物 + 同源反代 |

## 3. 演示账号

初始密码统一为 `Admin@12345`（bcrypt 12 轮，`db/ddl/03_seed.sql`），**上线前必须修改**。

| 用户号 | 姓名 | 角色 | 可访问的界面 |
|---|---|---|---|
| U000001000001 | 系统管理员 | SYS_ADMIN | 全部 |
| U000001000002 | 合规审查员 | COMP_OFFICER | 合规审查 |
| U000001000003 | 财务经办 | FIN_STAFF | 结算单制单、分账执行 |
| U000001000004 | 财务复核 | FIN_MGR | 结算单复核、对账统计 |
| U000001000005 | 运营管理员 | OPS_MGR | 挂牌审核、交付确认 |
| U000001000006 | 审计查看员 | AUDIT_VIEWER | 审计日志（只读） |
| U000002000001 | 供方业务员 | SUPPLIER_STAFF | 产品登记、挂牌申请、交付 |
| U000003000001 | 需方业务员 | BUYER_STAFF | 下单支付、交付验收 |

> 令牌只带一个角色：后端取该用户**最早授权且生效**的角色（`_active_role`），
> 菜单按角色过滤，无权限的路由会被重定向到首页。需要别的角色请用对应账号登录。

## 4. 前端工程

```
frontend/
  src/api/         接口层（按服务码分组，统一包络 {code,message,data}）
  src/stores/      auth（会话/角色）、records（本机单据台账）
  src/views/       18 个业务页面
  nginx.conf       生产态 nginx：SPA 回退 + /api.decp/ 同源反代
  Dockerfile       多阶段：node 构建 → nginx 托管
```

### 本地开发

```bash
cd frontend
pnpm install
pnpm dev        # http://127.0.0.1:5173，/api.decp/ 代理到本机 80 端口网关
pnpm typecheck  # vue-tsc
pnpm build      # 类型检查 + 打包
```

开发态需要先 `docker compose up -d` 起后端（vite 只代理接口，不托管后端）。

### 浏览器巡检（回归用）

`frontend/scripts/ui-smoke.mjs` 用 Chrome DevTools Protocol 驱动真实浏览器：
8 个种子账号逐个登录，点遍各自可见的侧边栏菜单，检查落地页是否 404、
接口有没有 4xx/5xx、控制台有没有报错。依赖本机 Chrome（可用 `DECP_CHROME`
指定路径），不需要 playwright。

```bash
cd frontend
node scripts/ui-smoke.mjs http://127.0.0.1:8080
```

### 前端如何处理"没有服务端查询接口"的域

46 个接口中只有 4 个是查询接口（用户查询、产品目录、对账查询、审计查询），
其余全部是写接口。为了让写操作的结果可回看，前端在 `localStorage` 维护了一份
**本机单据台账**（`src/stores/records.ts`），按业务域记录每次提交的单号与状态。
凡是数据来自台账而非服务端的页面，页面上都有 `el-alert` 明示这一点——
台账只存在当前浏览器，换浏览器/清缓存即失效，不能当作台账系统的替代品。

## 5. 已知缺口（后端现状）

| 缺口 | 影响 | 现状 |
|---|---|---|
| 导出接口只返回 `exportFileId` / `fileName`，没有下载地址 | 对账导出、交易统计导出的文件取不到 | 前端按钮会提示"暂不提供下载链接" |
| 没有 `/api.decp/local-file/{key}` 路由 | local 存储模式下存储层返回的逻辑键不可直接访问 | 交付下载走服务端中转，不受影响 |
| 没有待办 / 通知接口 | 首页无法展示"我的待办" | 前端不提供该模块 |
| 多数业务域没有服务端查询接口 | 列表只能靠本机台账 | 见上一节 |
| `user/query` 不支持 `actionType` 过滤 | 审计页按动作类型筛选在前端做 | 前端已本地过滤 |
| I-DELIV-002 增加 `delivery-voucher/upload/v1` | 交付文件入库 | **本次新增**，AD01 接口清单未收录，见下 |
| `data-product/query` 原缺 COMP_OFFICER | 合规审查岗检索待审产品 403 | 已按 BM03 角色矩阵补齐（本次修复） |

### 交付文件上传（本次新增接口）

设计文档的意图是"交付大文件走 MinIO 直传，应用侧只处理指纹与凭证"，
但直传需要供方系统持有存储凭据，本机演示没有供方直传通道。
因此补了一个服务端中转接口，把文件落到私有存储，对象键与下载接口期望的一致：

```
POST /api.decp/ms09-03-003/delivery-voucher/upload/v1
Content-Type: multipart/form-data
  voucherNo: 交付单号
  file:      交付数据文件

返回 { voucherNo, orderNo, fileName, fileSize, dataHash, uploadTime }
```

约束：仅供方本组织（或 OPS_MGR / SYS_ADMIN）可上传；凭证须处于 DELIVERING 状态；
文件为空或超过 200MB 拒绝；服务端计算 SHA-256，指纹以服务端结果为准；
若凭证已登记指纹且与文件不一致，返回 091133。
**必须先上传再提交交付**（I-DELIV-002），否则指纹对不上。
该接口属于实现层补充，未写入 AD01 的 46 个接口清单，需要时可回填到 DD03。

## 6. 报文头与幂等

所有接口（除登录、渠道回调）按 AD01 §五 携带 11 个报文头，
前端在 `src/api/http.ts` 统一构造：

```
X-Biz-Code  X-Req-Id  X-Req-Time  X-Channel-Code  X-Priority-Level
X-Org-No  X-User-No  X-User-Name  X-Role-Code  X-User-IP
X-Api-Version  X-Trace-Id
```

- 写操作必须有 `X-Req-Id` / `X-Org-No` / `X-User-No` / `X-Role-Code`，否则 000401。
- `X-Req-Id` 同时是幂等键：Redis 缓存 7 天，落库层 `P_PAY_IDEMPOTENT` 为准。
- 中文等非 ASCII 报文头按 RFC 8187 编码为 `UTF-8''<percent-encoded>`，
  后端 `decp_common/headers.py` 还原（HTTP 头只能承载 ASCII，
  不编码会被 httpx 直接拒绝）。
- 统一包络 `{code, message, data}`，`code=200` 成功，失败为 6 位业务码。
