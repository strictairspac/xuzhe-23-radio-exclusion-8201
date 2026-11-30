# 秒芒射电站·天线接收时隙复核

基础设施 / 数据库 · GiST 双区间排斥约束 · 小型纯后端服务

秒芒射电站的 9 人观测协调组每天将校准和观测申请汇入天线接收表。宽带与窄带同频、时间恰好相邻和同型号的不同天线，以往都靠人眼逐格筛。系统为接收员生成按优先级排妥的交接表。

## 模块

1. 固定校准窗口录入
2. 观测申请排队
3. 双区间冲突定位
4. 天线值班交接

## 核心机制

PostgreSQL GiST 排斥约束同时比较天线、时间和频带，逐申请写真实隔离表。Python 独立计算阻挡窗口并给出推迟起点。

按单日分钟和千赫整数计算，区间半开。备选起点只保证与最终已接纳的同天线同频窗口兼容。

裁决逐条落库到 `run_decisions`。worker 每处理十条新申请提交一次检查点并顺带续租；执行中断后，下一次认领从已保存的裁决继续，已保存的申请不重算，最多重算未提交的那一段（十条以内）。重放时已接纳的时隙会重新写入隔离表，继续参与后续申请的排斥检查。

写入与续租在同一个事务里完成，并以 `runs.claim` 和租约到期时间围栏。原执行失去租约后，它的检查点、最终证据和状态写入都会被拒绝，进度和结果只按已保存的裁决计。整批裁决结束后，才用最终接纳的集合为被拒申请计算推迟起点。`GET /api/runs/{id}` 的 `progress` 字段回读已保存裁决数、已接纳数与申请总数。

## 启动

```bash
cp .env.example .env
docker compose up --build -d --wait
docker compose exec -T backend python -m scripts.seed_demo
```

API 网关 `http://127.0.0.1:18262`。直接后端端口为 `19262`，数据库端口为 `17762`。
查看 `/health`、`/api/profile` 和 `/openapi.json`。各端口默认仅监听本地回环地址。

| 服务 | 职责 |
|---|---|
| gateway | NGINX API 反向代理 |
| backend | Python 3.11、FastAPI、Pydantic、SQLAlchemy |
| worker | SQL 持久队列、业务执行和运行证据 |
| db | PostgreSQL 16 / 输入、任务、证据和审计 |
| redis | Worker 心跳与依赖健康 |

## 演示权限

三个账户共用本地演示密码 `Xuzhe-lab-2026`。关闭 `SEED_DEMO` 后启动时跳过演示种子。
如需接入其他客户端，使用实际配置覆盖示例签名密钥及数据库口令。

| 账户 | 能力 |
|---|---|
| `viewer@demo.local` | 读取输入、任务和下载已完成证据 |
| `operator@demo.local` | 读取并提交输入和执行任务 |
| `admin@demo.local` | 以上权限及读取审计记录 |

## 业务交班剧本

1. 访问 `http://127.0.0.1:18262/health`，确认数据库与 worker 就绪。
2. POST `/api/auth/login` 取得操作员 JWT。随后的鉴权请求使用 `Authorization: Bearer <access_token>`。
3. GET `/api/batches` 获取交班样本 ID，再 GET `/api/batches/{id}` 读取输入和校验和。
4. POST `/api/batches` 保存这次交班快照，请求示例如下。
5. POST `/api/runs` 携带 `{"input_id":"<新批次 ID>"}` 创建后台执行。
6. GET `/api/runs/{id}` 直到状态为 `succeeded`。录入 08:10–08:35 的 CAL 校准，确认 SKY 可从 08:35 开始。WEAK 与两个窗口冲突，延迟起点为 09:00。将记录交到天线值班岗。
7. GET `/api/runs/{id}/export` 下载 JSON。管理员可以从 `/api/audit` 查到创建、排队和完成记录。

```json
{
  "label": "交班验证",
  "data": {
    "fixed": [
      {
        "code": "CAL",
        "antenna": 1,
        "start_min": 490,
        "end_min": 515,
        "low_khz": 1400,
        "high_khz": 1450
      }
    ],
    "requests": [
      {
        "code": "WEAK",
        "antenna": 1,
        "start_min": 511,
        "end_min": 532,
        "low_khz": 1420,
        "high_khz": 1430,
        "priority": 40
      },
      {
        "code": "SKY",
        "antenna": 1,
        "start_min": 515,
        "end_min": 540,
        "low_khz": 1400,
        "high_khz": 1440,
        "priority": 90
      },
      {
        "code": "SIDE",
        "antenna": 1,
        "start_min": 495,
        "end_min": 520,
        "low_khz": 1450,
        "high_khz": 1490,
        "priority": 30
      },
      {
        "code": "EAST",
        "antenna": 2,
        "start_min": 500,
        "end_min": 540,
        "low_khz": 1420,
        "high_khz": 1430,
        "priority": 20
      }
    ]
  }
}
```

## 目录与配置

- `backend/src/domain/` 包含业务规格、输入、样本和机制实现。
- `backend/src/routes/`、`services/`、`repositories/` 对应接口、执行和存取。
- `backend/src/models.py` 定义用户、批次、任务、运行证据与审计表。
- `backend/src/constants.py` 和 OpenAPI 定义角色与运行状态。任务状态依次为 queued、running、succeeded 或 failed。
- `.env.example` 包含回环端口、数据库驱动、Redis 地址、JWT 与 seed 配置。
- 开发时可以用 `docker compose up -d --build backend worker` 单独迭代 Python 服务。BI 或其他下游可读取导出的 JSON。
- 停止并清除本次演示数据使用 `docker compose down -v --remove-orphans`。

## 许可证

本批项目使用 MIT License，见 LICENSE。
