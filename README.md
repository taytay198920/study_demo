# TSM — Test Management System

Python 3.13 + Flask 3.1 + SQLite（WAL）。面向硬件/外设测试团队：用例库导入、测试轮次（plan）、
自动分配、200 人并发录入结果、看板与按团队模板导出报告（`.numbers` / `.xlsx` / `.csv`）。

- 代码：`tsm/`（app factory + services + blueprints）
- 数据：`instance/tsm.db`（SQLite，WAL 模式）
- 测试：`pytest`，100 个用例，含并发测试
- 压测：`scripts/bench_concurrency.py`

---

## 1. 快速开始

```bash
cd /Users/taylor/Desktop/study_demo
python3.13 -m venv .venv                       # 已有 .venv 可跳过
.venv/bin/pip install -r requirements.txt

.venv/bin/python scripts/init_db.py --reset    # 建表 + 种子数据 + 生成 .numbers 报告模板
.venv/bin/python run.py                        # http://127.0.0.1:5001
```

初始账号：

| 账号 | 密码 | 角色 |
|---|---|---|
| `admin` | `admin12345` | 管理员 |
| `lead01` | `tsm12345` | 测试组长 |
| `E0001` … `E0020` | `tsm12345` | 组员 |

用自己的真实数据建库：

```bash
.venv/bin/python scripts/init_db.py --reset --csv testcases.csv --repeat 40 --users 200
```

局域网访问：`TSM_HOST=0.0.0.0 .venv/bin/python run.py`（需在 macOS 防火墙放行）。

---

## 2. SQLite 能不能扛 200 人同时提交？——实测结论

**能，但必须做三件事：开 WAL、设 busy_timeout、把写并发限制在合理范围。**
默认配置（rollback journal）下 200 人并发提交会几乎全部失败。

### 2.1 默认配置 vs 本项目的配置

200 个并发写者，每人 20 次提交（`scripts/bench_concurrency.py --mode db --users 200 --writes 20 --compare`）：

| 配置 | 成功 | `database is locked` | 吞吐 |
|---|---|---|---|
| 默认：`journal=DELETE`, `busy_timeout=0`, `synchronous=FULL` | **40 / 3620** | **3580** | 161 w/s（大部分是失败返回） |
| 本项目：`WAL`, `busy_timeout=10000`, `synchronous=NORMAL` | **4000 / 4000** | **0** | **875 w/s** |

### 2.2 分层实测（服务端独立进程，排除压测器自身的 GIL 干扰）

| 层 | 1 并发 | 200 并发 |
|---|---|---|
| 纯 WSGI（不碰数据库） | 2622 req/s，p50 0.4 ms | **2737 req/s**，p50 15.4 ms |
| 一次 SELECT | 2096 req/s，p50 0.5 ms | **2644 req/s**，p50 17.9 ms |
| 一次 UPDATE + COMMIT（写锁内） | 1901 req/s，p50 0.5 ms | **2724 req/s**，p50 16.7 ms |

结论：**数据库层在 200 并发下仍有 ~2700 次写/秒的能力，SQLite 不是瓶颈。**

### 2.3 端到端（真实 HTTP：登录 → `POST /api/items/<id>/result`）

200 个用户同时提交，每人 10 次（共 2000 次）：

| 场景 | 成功率 | 吞吐 | p50 延迟 |
|---|---|---|---|
| 单用户基线 | 60/60 | 387 w/s | 2 ms |
| 200 人无限制并发（瞬时齐发） | **2000/2000，0 锁错误** | 45 w/s | 4.5 s |
| 200 人在线、在途请求限制 8（≈ waitress `--threads=8`） | **2000/2000，0 锁错误** | 63 w/s | **123 ms** |

要点：
1. **正确性没有问题**——2000 次并发提交全部成功、0 次 `database is locked`、0 次数据错乱（乐观锁生效）。
2. **延迟取决于并发度，不取决于在线人数。** 200 人在线 ≠ 200 个请求同时到达：
   一个人每 30–60 秒才提交一次结果，200 人的真实到达率只有 **3–7 次写/秒**，
   而系统能力是数百次/秒 —— 余量在两个数量级以上。
3. **务必用生产级 WSGI 并且限制并发**：`waitress-serve --threads=8~16` 或 `gunicorn -w 2 --threads 8`。
   让 200 个连接排队（毫秒级）远比让 200 个线程去抢一把写锁（秒级）便宜。

### 2.4 过程中踩到的三个真实坑（已在代码里解决）

| 坑 | 症状 | 解决 |
|---|---|---|
| SQLAlchemy 2.x 对文件型 SQLite 默认 `QueuePool(5, overflow=10)` | 16 个以上并发线程直接 `QueuePool limit ... reached, connection timed out` | `tsm/config.py` 显式设 `pool_size=10 / max_overflow=40`，并支持 `TSM_DB_*` 环境变量覆盖 |
| SQLite busy handler 退避粒度粗（1→2→5→10→…→100 ms） | 多线程写时锁已释放但等待者都在睡觉，写锁大量空转；实测 40 线程仅 159 w/s | `tsm/db.py` 增加进程内写串行化 `write_section()`；同样场景提升到 **900 w/s**，同时看板读延迟 p99 从 331 ms 降到 **10 ms** |
| macOS `kern.ipc.somaxconn`（默认 128）/ werkzeug backlog=5 | 200 客户端同时握手被拒：`Connection reset by peer` | 压测器分波建立长连接；生产用 waitress/gunicorn（自带连接队列） |

### 2.5 已知待定位项（不影响正确性）

在「写之后紧接着读」的组合路径上，8 并发时单次请求约 120 ms，而拆开单测每条 SQL 都只要 3–6 ms。
已排除：SQLAlchemy 连接池、busy 重试（计数器为 0）、Flask/CSRF/JSON 开销。
按阶段计时定位到 `_submit` 只占 1.5 ms，耗时集中在其后的聚合读 + 请求收尾。
最可能的原因是 **WAL 提交后 read-mark 需要重新分配**（写后读要抢 WAL-index 写锁，仍走 busy 退避）。
下一步验证方式：把 `my_summary` 从写响应里去掉（前端用返回值本地累加），或把写后读挪到独立连接，再测一次。

---

## 3. 功能清单

**认证与账号**：登录/登出（Remember me 14 天）、改密（强度校验）、admin 建号/停用启用/重置密码、审计日志。

**用例库 `Cases`**：CSV / XLSX 导入（表头别名模糊匹配、忽略首列无名序号、引号内裸换行、
`utf-8-sig / gb18030 / latin-1` 编码回退、逐行校验并给出前 200 条错误、内容指纹去重、
「仅预览」不落库、任一行不合法则整体不导入）；搜索、按类别筛选、分页、用例详情。

**测试轮次 `Plans`**：创建（组、Due date、备注）、状态机 `draft → in_progress → completed → archived`、
从用例库批量加入（全部 / 按类别 / 按搜索）、直接把 CSV/XLSX 导入本轮、标签（跨组共享，可按标签筛选）、
用例表（按结果/执行人/关键词筛选 + 分页）、看板（汇总卡 + 成员三态 + 双口径进度）。

**分配**：LPT 均衡（按预估工时，最大最小差 ≤ 单个最大用例工时）与 round robin 两种策略；
只分配未分配 / 全量重分配；单条手动改派（下拉即存）。

**执行 `My work`**：待办筛选（pending / all / pass / fail / blocked / na）、按轮次筛选、分页；
下拉即自动保存（`fetch` + JSON，带乐观锁 `version`，冲突返回 409 并提示刷新）；
Fail 必须填 notes；结果可清空；每条用例有详情页（完整 steps + 结果表单 + **完整修改历史**）。

**历史 `History`**：`result_logs` 追加式记录每次变更（谁、何时、从什么结果改成什么、notes、来源 api/form），
与结果写入同一事务，组员看自己的、组长/管理员可看全组。

**组员管理 `Group`**：组长管理本组（admin 可切换任意组）：从未分组池加入、移出到池（**已录结果完整保留**）、
每人工作量与完成度、状态徽标。

**导出**：`.numbers`（复制团队模板 → 填行 → 保存 → **回读校验**表头/行数/数值）、`.xlsx`（冻结首行、
自动筛选、结果配色）、`.csv`（BOM + CRLF）。三种格式列完全一致，严格对齐 `testreport.numbers` 的 10 列。

**运维**：`/healthz` 返回实时 PRAGMA 与写重试计数；`/admin/system` 展示 SQLite 状态与各轮次健康度；
`scripts/backup.sh` 用 `sqlite3 .backup` 做一致性快照（含完整性校验与保留 14 份轮转）。

---

## 4. 并发设计（代码里做了什么）

`tsm/db.py` + `tsm/config.py`：

| 配置 | 值 | 作用 |
|---|---|---|
| `journal_mode` | `WAL` | 读不阻塞写、写不阻塞读（多读单写） |
| `busy_timeout` | `10000` ms | 抢不到写锁时等待而不是报 `database is locked` |
| `synchronous` | `NORMAL` | WAL 下提交不必 fsync，写入吞吐提升数倍；掉电最多丢最后几次提交 |
| `foreign_keys` | `ON` | 外键约束（SQLite 默认关闭） |
| `cache_size` | 8 MB/连接 | 连接数多时避免内存放大 |
| `pool_size` / `max_overflow` | 10 / 40 | 匹配 WSGI 并发度，避免 `QueuePool limit reached` |
| `write_section()` | 进程内互斥 | 短写事务串行化，绕开 SQLite busy handler 的粗粒度退避 |
| `with_write_retry` | 3 次指数退避 | 兜住长事务（如 5000 行导入）持锁时的偶发 BUSY |
| `plan_items.version` | 乐观锁 | 两人同时改一条用例不会静默覆盖，后提交者收到 409 |

写路径刻意做短：`POST /api/items/<id>/result` = 1 次索引 SELECT（鉴权+取版本）+ 1 次按主键 UPDATE + 1 次历史 INSERT + COMMIT，
全部在一个事务里，写锁持有时间约 1 ms。批量操作（导入、加入用例、自动分配）用 `executemany` 分批、单事务提交。

---

## 5. 部署

**内部试用（当前）**

```bash
.venv/bin/python run.py                       # 127.0.0.1:5001，threaded
```

**生产（建议，需先 `pip install waitress`）**

```bash
.venv/bin/waitress-serve --listen=0.0.0.0:5001 --threads=12 wsgi:app
```

或 gunicorn 多进程（每个进程独立 GIL 与连接池，WAL 支持跨进程多读单写）：

```bash
.venv/bin/gunicorn -w 2 --threads 8 -b 0.0.0.0:5001 wsgi:app
```

调参：并发写者多时优先加 `--threads`（不要超过 `pool_size + max_overflow`），
仍不够再加 `-w`，并同步提高 `TSM_DB_POOL_SIZE` / `TSM_DB_MAX_OVERFLOW`。

**备份**：`scripts/backup.sh`（可挂 cron，脚本头部有示例）。

---

## 6. 测试

```bash
.venv/bin/python -m pytest -q                 # 100 passed
.venv/bin/python -m pytest tests/test_concurrency.py -q -s   # 看并发数字
TSM_TEST_CONCURRENCY=200 TSM_TEST_WRITES=25 .venv/bin/python -m pytest tests/test_concurrency.py -q -s
```

覆盖：页面/权限矩阵（member / lead / admin / 匿名 / 跨组越权）、导入解析与校验（含真实 `testcases.csv`）、
LPT 均衡性、乐观锁冲突、结果录入规则（Fail 必填 notes）、历史与来源、三种导出格式回读校验、
以及并发写入无锁错误 + 读写互不阻塞。

---

## 7. 目录结构

```
run.py / wsgi.py            开发服务器入口 / 生产 WSGI 入口
requirements.txt
tsm/
├── __init__.py             create_app()：扩展、蓝图、错误页、模板过滤器、/healthz
├── config.py               Dev/Prod/Test + SQLite 与连接池调参
├── db.py                   SQLAlchemy、PRAGMA 注入、write_section()、写重试、状态查询
├── models.py               User Group TestCase TestPlan PlanItem ResultLog Tag AuditLog
├── security.py             口令哈希、角色常量、roles_required
├── timeutil.py             库存 naive UTC，展示 Asia/Shanghai
├── services/               纯业务逻辑（不依赖 request）
│   ├── importer.py         CSV/XLSX → 归一化行 → 校验 → 去重入库
│   ├── assigner.py         LPT / round robin / 手动改派
│   ├── exporter.py         .numbers / .xlsx / .csv（严格对齐团队报告模板）
│   ├── stats.py            单条 GROUP BY 聚合，无 N+1
│   ├── plans.py            建轮次、批量加入用例
│   ├── access.py           权限判定
│   └── audit.py            审计（与业务同一事务）
├── views/                  main auth account cases plans execute group tags admin
├── templates/  static/     无 CDN、无 node 构建链，单文件 CSS + 原生 JS
scripts/
├── init_db.py              建表 + 种子数据 + 生成报告模板
├── bench_concurrency.py    并发压测（db / http 两种模式，可与默认配置对比）
├── bench_server.py         压测用独立进程服务器（含分层探针）
└── backup.sh               一致性快照备份
tests/                      pytest（含 tests/test_concurrency.py）
```

---

## 8. 数据模型（核心）

| 表 | 说明 |
|---|---|
| `users` | 工号登录、角色 `admin/lead/member`、所属组、启停 |
| `groups` | 测试组 + 组长 |
| `test_cases` | 用例库：unit / category / usb_port / cable_dongle / steps / 预估工时 / 内容指纹 |
| `test_plans` | 一轮测试：组、状态、Due date、标签（`plan_tags`） |
| `plan_items` | **热点表**：轮次 × 用例，执行人、结果、notes、`version`（乐观锁） |
| `result_logs` | 追加式结果变更历史 |
| `tags` / `plan_tags` | 跨组共享标签与多对多关联 |
| `audit_logs` | 登录、建号、改组、导入、分配、代录结果、导出等 |

索引按查询路径设计：`plan_items(plan_id,assignee_id)`、`(assignee_id,result)`、`(plan_id,result)`、
`result_logs(item_id,created_at)`、`(plan_id,created_at)`，看板聚合走单条 `GROUP BY`。

换 PostgreSQL/MySQL：只用通用列类型、外键显式声明、不用 SQLite 专有函数，
改动集中在 `SQLALCHEMY_DATABASE_URI`、PRAGMA 段（删除即可）与 `write_section()`（可保留，无害）。
