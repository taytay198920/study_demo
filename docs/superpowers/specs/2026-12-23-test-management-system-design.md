# Test Management System — Design Spec

- Date: 2026-12-23
- Status: Draft for user review
- Platform: macOS (single-host deployment, internal team tool)
- UI language: English (all user-facing strings)
- Conversation/doc language: Chinese for design notes, English for identifiers and UI copy

---

## 1. 目标与范围

为硬件/外设测试团队提供一个轻量级测试任务管理系统，覆盖：账号与测试组管理、测试用例导入、测试任务（轮次）创建与打标、用例分配、执行结果录入、DRI 看板与进度追踪、按任务导出测试报告。

**v1 明确不做（Out of Scope）**

| 项 | 说明 |
|---|---|
| AI 自动分配 | 只保留策略接口与 `assigned_mode='ai'` 字段，不接模型 |
| 用例附件/截图上传 | 执行页只录文本结果 |
| 邮件/IM 通知 | 无任何外发消息 |
| 登录失败节流/锁定 | 用户明确要求不做 |
| `.numbers` 用例导入 | 导入仅支持 Excel/CSV（`.numbers` 只用于报告导出模板） |
| 一人同时多组 | 一个用户同一时间只属于一个测试组；但支持「移出 → 未分组池 → 被另一组 DRI 加入」的串行流转，历史数据完整保留（见 M11） |
| 生产级 WSGI（waitress/gunicorn）与 launchd 自启 | 未安装 waitress，v1 用 `flask run`；硬化放 Phase 5 |
| 多语言/i18n 框架 | UI 固定英文，不引入 Babel |
| 全局用例库/跨轮复用 | 用例按任务（轮次）快照存储 |

---

## 2. 技术选型

**方案 A：Flask 服务端渲染单体**（已确认）

| 层 | 选型 | 版本（实测） |
|---|---|---|
| 语言/运行时 | Python | 3.13.13（`.venv`） |
| Web 框架 | Flask | 3.1.3 |
| 认证/会话 | Flask-Login | 0.6.3 |
| ORM / DB | Flask-SQLAlchemy + SQLAlchemy / SQLite | 3.1.1 / 2.1.10 / SQLite 3 |
| 表单 + CSRF | Flask-WTF (WTForms) | 1.3.0 |
| 表结构迁移 | Flask-Migrate (Alembic) | 4.1.0 / 1.20.1 |
| 前端 | Bootstrap 5 + Bootstrap Icons（已本地化到 `static/`，离线可用）+ 少量原生 JS（`fetch()`） | vendored |
| Excel 解析 | openpyxl（直接使用；pandas 已装但不用于导入路径，避免 dtype 推断带来的意外转换） | 3.1.5（pandas 3.1.2 备用） |
| CSV 解析 | 标准库 `csv` | — |
| Numbers 报告写出 | numbers-parser | 4.23.2 |
| 头像处理 | Pillow | 13.0.0 |
| 测试 | pytest + Flask test client | 9.2.0 |

**交互策略**：服务端渲染为主；「执行结果保存」「列表筛选」「进度刷新」做成独立 JSON 端点 + Jinja partial 片段，用原生 `fetch()` 局部更新。不引入 node 构建链，不引入 HTMX/Alpine（保留将来替换的可能）。

**换数据库预留**：只用通用列类型（`String/Text/Numeric/Boolean/DateTime`），JSON 以 `Text` 序列化保存；不使用 SQLite 专有函数；所有外键显式声明。切换到 PostgreSQL/MySQL 时改动限于 `SQLALCHEMY_DATABASE_URI`、迁移脚本与个别 `Index(..., sqlite_where=)` 方言参数。

---

## 3. 工程结构

```
study_demo/
├── run.py                      # create_app() 入口；dev: flask --app run.py run
├── requirements.txt            # 锁定上述版本
├── .gitignore
├── scripts/backup.sh             # 一致性快照备份（P4）
├── app/
│   ├── __init__.py             # create_app(config_name)：扩展、蓝图、错误页、模板过滤器、CLI
│   ├── config.py               # DevConfig / ProdConfig / TestConfig
│   ├── extensions.py           # db, migrate, login_manager, csrf
│   ├── models/
│   │   ├── user.py             # User（含 role/组/软删除/密保）
│   │   ├── group.py            # Group
│   │   ├── tag.py              # Tag
│   │   ├── task.py             # Task + task_tags
│   │   ├── testcase.py         # TestCase + ImportBatch
│   │   ├── assignment.py       # Assignment
│   │   └── audit.py            # AuditLog
│   ├── blueprints/
│   │   ├── auth/               # 登录、登出、强制改密、忘记密码（密保重置）
│   │   ├── admin/              # 测试组、用户账号
│   │   ├── dri/                # 首页、组员管理、任务、导入、分配、Dashboard、导出
│   │   ├── member/             # 首页（留白占位）、我的任务
│   │   ├── profile/            # 三角色共用：资料 / 头像 / 改密 / 密保
│   │   └── tasks/              # 共用：任务详情、用例执行（角色守卫）
│   ├── services/               # 纯业务逻辑，不依赖 request 上下文，可单测
│   │   ├── importer.py         # Excel/CSV → 归一化行 → 校验结果
│   │   ├── assigner.py         # AutoAssignStrategy / ManualAssignStrategy / AiAssignStrategy(stub)
│   │   ├── exporter.py         # → .numbers / .xlsx / .csv
│   │   ├── stats.py            # 进度、状态推导、看板聚合
│   │   ├── avatars.py          # 校验 + 缩放（Pillow）
│   │   └── security.py         # 密码哈希、密保答案归一化与校验
│   ├── forms/                  # WTForms 定义
│   ├── utils/                  # decorators(roles_required)、pagination、filetype、time
│   ├── templates/              # base.html + partials/ + auth/ admin/ dri/ member/ profile/ tasks/
│   └── static/  →  沿用仓库根已有 static/（bootstrap + icons）+ css/app.css + js/app.js
├── assets/
│   └── report_template.numbers # 由 testreport.numbers 生成的「仅表头」干净模板
├── migrations/                 # Alembic
├── instance/app.db             # gitignored
├── uploads/avatars/            # gitignored
├── tests/                      # pytest
├── testcases.csv               # 真实样本（fixture）
├── testcases.numbers           # 原始用例模板（参考）
└── testreport.numbers          # 原始报告模板（生成 assets/report_template.numbers 的来源）
```

**静态资源目录**：仓库根已有 `static/`（9MB，含 Bootstrap 与 2086 个图标），保持在根目录，`app/` 包内不复制；`create_app()` 用 `Flask(__name__, static_folder="../static", template_folder="templates")` 显式指向。新增自有资源放 `static/css/app.css`、`static/js/app.js`，图标统一用 `static/icons/icons/*.svg`（本地引用，不走 CDN）。

---

## 4. 数据模型

### 4.1 表定义

**users**

| 列 | 类型 | 约束/说明 |
|---|---|---|
| id | Integer | PK |
| employee_id | String(32) | 工号，登录名；**部分唯一索引**：`deleted_at IS NULL` 时唯一 |
| name_en | String(64) | 英文名，not null |
| password_hash | String(255) | werkzeug pbkdf2:sha256 |
| role | String(16) | `admin` / `dri` / `member`，not null，default `member` |
| group_id | Integer | FK → groups.id，nullable（admin 可为空；成员被 DRI 移出组后也为空 = 进入「未分组池」） |
| avatar_path | String(255) | 相对 `uploads/avatars/` 的文件名，nullable |
| security_question | String(255) | 密保问题文本（预设或自定义），nullable |
| security_answer_hash | String(255) | 归一化后答案的哈希，nullable |
| must_change_password | Boolean | default True（新建/重置后为 True） |
| password_changed_at | DateTime | nullable |
| token_version | Integer | not null, default 0；会话/Remember me 失效计数（改密、重置密码、软删除、角色变更时 +1） |
| is_active | Boolean | default True；Flask-Login 用；软删除后置 False |
| deleted_at | DateTime | nullable，非空即「已软删除」 |
| created_at / updated_at / last_login_at | DateTime | 自动维护 / nullable |

**groups**：`id`, `name`(String(64), unique, not null), `description`(Text, nullable), `dri_id`(FK→users.id, nullable), `created_at`, `updated_at`

**tags**：`id`, `name`(String(32), unique, not null), `color`(String(16), default `#6c757d`), `sort_order`(Integer, default 0), `created_by`(FK→users.id), `created_at`
> 标签全局共享（跨组可见），DRI 与 admin 均可创建。

**tasks**（一轮测试任务）

| 列 | 说明 |
|---|---|
| id | PK |
| title | String(128), not null |
| group_id | FK→groups.id, not null |
| created_by | FK→users.id, not null |
| status | `draft` / `in_progress` / `completed` / `archived`，default `draft` |
| due_date | Date, nullable（导入流程中必填） |
| notes | Text, nullable |
| source_filename | String(255), nullable（导入来源文件名） |
| case_count | Integer, default 0（冗余计数，写入时维护，读多写少） |
| estimate_total | Numeric(10,2), default 0（预估工时合计，单位：分钟） |
| created_at / updated_at | DateTime |

**task_tags**：`task_id` + `tag_id` 复合主键（多对多）

**test_cases**

| 列 | 来源列 | 类型 |
|---|---|---|
| id | — | PK |
| task_id | — | FK→tasks.id, not null, index |
| row_no | `#`（重新生成 1..N） | Integer, not null |
| unit | `Unit` | String(64), not null |
| cable_dongle | `Cable/Dongle` | String(64), nullable（`/` 原样保存） |
| category | `Category` | String(64), nullable |
| usb_port | `USB port` | String(64), nullable |
| schedule_test | `Schedule Test` | Text, not null（可含换行） |
| tstt_estimate | `TSTT estimate time` | Numeric(8,2), nullable，**单位=分钟** |
| fingerprint | 去重指纹 | String(64), index（`sha1(task_id|unit|schedule_test)`） |
| extra_json | 未映射的原始列 | Text, nullable |
| import_batch_id | — | FK→import_batches.id, nullable |
| created_at | — | DateTime |

**assignments**（唯一执行记录表；进度/看板/历史/导出全部由它派生）

| 列 | 说明 |
|---|---|
| id | PK |
| task_id | FK→tasks.id, not null, index |
| test_case_id | FK→test_cases.id, not null；`unique(task_id, test_case_id)` |
| assignee_id | FK→users.id, nullable（未分配时无记录；取消分配=删除记录） |
| status | `pending` / `in_progress` / `completed`，default `pending` |
| result | `pass` / `fail` / `blocked` / `na`，nullable |
| radar_notes | Text, nullable → 报告的 `Associated Radars/Notes` |
| internal_note | Text, nullable（不出现在报告里） |
| time_spent | Numeric(8,2), nullable（实际耗时，分钟） |
| assigned_by | FK→users.id, nullable |
| assigned_mode | `auto` / `manual` / `ai`，nullable |
| assigned_at / started_at / completed_at | DateTime, nullable |

> **未分配用例不建 assignment 行**（避免 N 条空记录），看板「Unassigned 用例数」= `case_count - count(assignments)`。分配时创建行，取消分配时删除行（历史通过 audit_logs 追溯）。

**import_batches**：`id`, `task_id`, `filename`, `kind`(`csv`/`xlsx`), `row_count`, `ok_count`, `error_count`, `error_log`(Text, JSON 数组), `created_by`, `created_at`

**audit_logs**：`id`, `actor_id`(nullable), `action`(String(64)), `entity_type`(String(32)), `entity_id`(String(32)), `detail`(Text, JSON), `ip`(String(64)), `created_at`

### 4.2 状态机

**用例（assignment）**
```
(无 assignment)  --assign-->  pending
pending          --首次保存结果--> in_progress
in_progress      --Submit（结果+必填项齐备）--> completed
completed        --Reopen--> in_progress      （写审计）
任意状态          --unassign--> 删除 assignment 行
```

**任务（task）**
```
draft --首次分配--> in_progress --全部用例 completed--> completed --Archive--> archived(只读)
```
> `completed` 为派生状态：保存结果后重算；若之后 Reopen 用例则回退 `in_progress`。

**用户（看板三态，按选定任务实时派生，不落库）**
```
Unassigned : 该用户在此任务下 assignment 数 = 0
In Progress: 0 < completed 数 < 总数
Completed  : completed 数 = 总数 且 总数 > 0
```

### 4.3 索引与约束

- `users`：部分唯一索引 `uq_users_employee_id_active ON users(employee_id) WHERE deleted_at IS NULL`（SQLAlchemy：`Index(..., unique=True, sqlite_where=text("deleted_at IS NULL"), postgresql_where=...)`）
- `assignments`：`unique(task_id, test_case_id)`；索引 `(task_id, assignee_id)`、`(assignee_id, status)`
- `test_cases`：索引 `(task_id, row_no)`、`(task_id, fingerprint)`
- `tasks`：索引 `(group_id, status)`
- SQLite 连接初始化：`PRAGMA foreign_keys=ON`、`journal_mode=WAL`、`busy_timeout=5000`（通过 SQLAlchemy `event.listens_for(Engine, "connect")`）

---

## 5. 角色与权限

三种角色：`admin`（系统管理员）、`dri`（测试组负责人）、`member`（组员）。

| 能力 | admin | dri | member |
|---|---|---|---|
| 建/改/删测试组、指派 DRI | ✅ | ❌ | ❌ |
| 建/改/软删/恢复用户、重置密码 | ✅ | ❌ | ❌ |
| 管理本组组员（增/删组员） | ✅ | ✅（本组） | ❌ |
| 建任务 / 导入用例 / 打标签 / 设结束日期 | ✅ | ✅（本组） | ❌ |
| 分配 / 改派 / 取消分配 | ✅ | ✅（本组） | ❌ |
| 给自己派任务并执行 | ✅ | ✅ | ✅（仅自己被分配的） |
| 录入/修改用例结果 | ✅ | ✅（本组） | ✅（仅自己的） |
| Dashboard 与成员详情下钻 | ✅（全部组，只读） | ✅（本组） | ❌ |
| 导出测试报告 | ✅（任意任务） | ✅（本组任务） | ❌ |
| 查看/改本人资料、头像、密码、密保 | ✅ | ✅ | ✅ |
| 历史任务查看 | ✅（全部） | ✅（本组） | ✅（仅自己的记录） |
| 查看审计日志 | ✅ | ❌ | ❌ |

**作用域规则（DRI）**：`group_id == current_user.group_id` 且 `groups.dri_id == current_user.id`。若某组 DRI 被更换，旧 DRI 立即失去该组管理权（每次请求实时判定，不缓存）。

**成员转组后的数据可见性（重要）**：Dashboard、成员详情下钻、历史执行记录的成员范围一律**按 `tasks.group_id` 判定**，而不是按 `users.group_id`。因此成员被移出或转到其他组后：
- 旧组 DRI 仍能在旧任务的看板与历史里看到该成员当时的记录（该成员行显示 `Moved out` 徽标，只读）；
- 新组 DRI 只看到该成员加入新组后新分配的记录；
- 成员本人在 `/my-tasks` 的 History 里始终能看到自己**全部**历史记录（跨组不丢失）。

**守卫实现**：`app/utils/decorators.py` 提供 `@roles_required("admin")`、`@dri_or_admin`、`@task_scope_required`（校验 task 所属组），越权返回统一 403 页面并写审计。

---

## 6. 功能模块规格

### M0 认证与账号安全

**登录**
- 路由 `GET/POST /auth/login`；字段：Employee ID（工号）、Password、**Remember me（复选框，默认不勾选）**。
- 校验：`employee_id` 精确匹配 + `deleted_at IS NULL` + `is_active`；`check_password_hash`。
- 错误提示统一为 `Invalid employee ID or password`（不区分「账号不存在」与「密码错」）。
- 成功后写 `last_login_at`，并调用 `login_user(user, remember=remember_me)`。
- **会话时长（Remember me）**
  - 勾选：`session.permanent=True` + `PERMANENT_SESSION_LIFETIME=30 天`，同时下发 Flask-Login remember cookie（`REMEMBER_COOKIE_DURATION=30 天`、`REMEMBER_COOKIE_HTTPONLY=True`、`REMEMBER_COOKIE_SAMESITE="Lax"`），关闭浏览器后仍保持登录。
  - 不勾选：`session.permanent=False`（浏览器会话级 Cookie，关浏览器即失效），另加**应用层闲置超时**：`before_request` 校验 `session["last_activity"]`，超过 `IDLE_TIMEOUT=8 小时` 则登出并跳登录页（提示 `Session expired due to inactivity.`）；每次请求更新 `session["last_activity"]`（**只写 session，不写库**，避免每请求一次 DB 写）。
  - `PERMANENT_SESSION_LIFETIME=30 天` 仅对勾选 Remember me 的 permanent session 生效；`IDLE_TIMEOUT` 对两种登录都生效（勾选后若 8 小时无活动仍需重新登录，但 remember cookie 会自动重新建立会话——即「记住我」= 免输密码，不等于免闲置超时）。
  - Dashboard 的「最后活动时间」取 `max(assignments.completed_at, assignments.assigned_at)`，与登录会话无关。
- **会话失效机制（`token_version`）**：`User.get_id()` 返回 `f"{id}-{token_version}"`，`user_loader` 解析并比对数据库中的 `token_version`；不一致即视为未登录（session 与 remember cookie 同时失效）。以下操作会 `token_version += 1`：自助改密、admin 重置密码、密保重置、软删除、角色变更。
- **不做登录失败节流/锁定**（用户明确要求）。
- 登录后跳转按角色：admin → `/admin/`，dri → `/dri/`，member → `/member/`。

**强制改密 + 设置密保（首次登录 / 管理员重置后）**
- 触发条件：`must_change_password == True`。除 `/auth/change-required`、`/auth/logout`、`/profile/*`（只读）外，所有路由由 `before_request` 钩子重定向到该页。
- 页面表单（单页完成）：New Password、Confirm Password、Security Question（下拉预设 **5 条** + `Custom…` 选项，选 Custom 时出现问题输入框）、Security Answer。
- 密码规则：长度 ≥ 6，且不得等于 `0000` / 工号 / 英文名；两次输入一致。
- 答案归一化：`strip()` → 内部连续空白折叠为单空格 → `lower()`；用 `generate_password_hash` 存 `security_answer_hash`。页面提示 `Answers are case-insensitive.`
- 提交成功：`must_change_password=False`、`password_changed_at=now`、写审计 `password.change_required_completed`。

**预设密保问题（英文 UI，5 条 + 自定义）**
1. What was the name of your first school?
2. What is your favorite color?
3. What city were you born in?
4. What is the name of your first pet?
5. What is your favorite movie?
6. `Custom…` — 选择后出现问题输入框，用户自拟问题（必填，≤255 字符）

> 预设项按用户确认精简为上述 5 条；常量定义在 `app/utils/labels.py` 的 `SECURITY_QUESTIONS`（英文文案 + 稳定 key），DB 存**问题文本**而非 key，便于将来增删预设不影响老数据。

**忘记密码（密保自助重置）**
- 路由 `GET/POST /auth/forgot-password`，两步（同一页面两个 step，或两条路由）：
  1. 输入 Employee ID → 若存在且未软删且已设密保：显示其 `security_question`；否则显示 `No recoverable account found for this employee ID.`
  2. 输入 Security Answer + New Password + Confirm → 归一化后 `check_password_hash(security_answer_hash, answer)`；通过则更新密码、`must_change_password=False`、`password_changed_at=now`、写审计 `password.reset_by_security_question`；失败提示 `Answer or password incorrect.`（不透露哪一项错）。
- 未设密保的账号（例如从未首登改密的账号）只能由 admin 重置。
- 已知取舍：step 1 会暴露「该工号是否存在」，内部工具接受此风险（已确认不做节流）。

**登出**：`POST /auth/logout`（CSRF 保护），清 session，跳登录页。

**播种 CLI**（`flask init-db`）
- `flask init-db`：`db.create_all()` 前置检查 + 应用 Alembic 迁移；创建默认 admin（`--admin-id`，默认 `0000`；`--admin-name`，默认 `Admin`；初始密码 `0000`，`must_change_password=True`）；生成 `assets/report_template.numbers`（若不存在）。
- `flask create-user --employee-id --name --role --group`：运维补充账号。
- `SECRET_KEY`：优先取环境变量，否则读/写 `instance/secret_key`（0600 权限）。

---

### M1 Admin · 测试组管理（`/admin/groups`）

- **列表**：组名、描述、DRI（头像 + 英文名，未指派显示 `Unassigned`）、组员数、进行中任务数、操作（Edit / Assign DRI / Delete）。分页 20/页，按名称搜索。
- **新建/编辑**：`name`（必填、唯一、≤64 字符）、`description`（可选、≤500）。
- **指派 DRI**：下拉列出「所有 `role=dri` 且未担任其他组 DRI 的用户」+「本组成员（可就地提升为 dri）」。选定后：若该用户 role 为 `member`，则提升为 `dri`（写审计 `user.role_promoted`）；原 DRI 若仍存在则**降级为 `member`**（写审计 `user.role_demoted`）——避免一个组出现两个 DRI。
- **删除组（v1 采用最严格策略）**：二次确认弹窗显示影响面（组员数、任务数）。**只要该组存在任何成员或任何任务（含 archived），一律阻止删除**，弹窗给出引导文案 `Move all members to another group and transfer or delete all tasks first.`；仅当组员数 = 0 且任务数 = 0 时允许硬删除。任务的 `group_id` 永不被自动改写，避免历史报告与看板归属漂移。
- 所有写操作进 `audit_logs`。

### M2 Admin · 用户账号管理（`/admin/users`）

- **列表**：头像、工号、英文名、角色徽标、所属组、状态（Active / Inactive / Deleted）、创建时间、Last login；搜索（工号前缀 + 英文名子串，大小写无关）、筛选（角色 / 组 / 状态）、分页 20/页、排序（工号 / 创建时间）。默认隐藏软删除用户，`Show deleted` 开关可查看与恢复。
- **新建用户**：Employee ID（必填、唯一、≤32）、English Name（必填、≤64）、Role（member/dri/admin）、Group（member/dri 必填，admin 可空）、Avatar（可选）。**密码固定初始化为 `0000`**（哈希存储），`must_change_password=True`，页面创建成功后展示一次性提示：`Initial password is 0000. The user must change it at first login.`
- **编辑用户**：可改 English Name、Role、Group、Active；工号只读（改工号等于换人，走删除+新建）。角色/组变更时做一致性校验：设为 `dri` 时提示是否同时指派为某组 DRI；把某组现任 DRI 降级/移组时提示先更换该组 DRI（允许操作但给 warning）。**改组（含置为未分组）只改 `users.group_id`，不影响任何历史 `tasks`/`test_cases`/`assignments`，历史记录按 §5「成员转组后的数据可见性」规则继续对原组 DRI 可见。**
- **重置密码**：二次确认 → 密码回 `0000`、`must_change_password=True`；保留其密保问题与答案不变；写审计。
- **删除用户 = 软删除**（已确认）：
  - 二次确认弹窗，展示该用户的历史数据量（assignment 条数、涉及任务数）与文案：`This user will be deactivated. Historical test records are kept.`
  - 执行：`is_active=False`、`deleted_at=now`；**保留** `assignments` / `audit_logs` / `tasks.created_by` 外键指向。
  - 该用户当前 `pending`/`in_progress` 的 assignment 处理方式：弹窗中提供选项 `Reassign to…`（选同组组员）或 `Keep as unassigned`（删除其未完成 assignment 行，已完成记录保留）。默认 `Keep as unassigned`。
  - 软删除后其工号可被重新使用（部分唯一索引保证）。
  - **恢复（Restore）**：在 `Show deleted` 列表中可将 `deleted_at=NULL`、`is_active=True`、`must_change_password=True`。
- **禁止**：不能软删除自己；不能删除最后一个 admin（校验 `admin` 且未删除的数量 > 1）。

### M3 个人信息管理（三角色共用，`/profile`）

- **展示**：圆形头像（无头像时用首字母占位图，纯 CSS/SVG，不依赖外网）、Employee ID（只读）、English Name、Role 徽标、Group、（member 额外显示其 DRI；dri 额外显示所管理的组）、账号创建时间、上次登录时间。
- **修改**：
  - English Name（≤64，必填）→ 写审计
  - Avatar：jpg/png/webp，≤2MB；Pillow 校验可解码 → 转 RGB/RGBA → 居中裁剪正方形 → 缩放 256×256 → 存 `uploads/avatars/{user_id}_{ts}.webp`；删除旧文件；DB 只存相对路径。上传失败给英文错误提示。
  - Change Password：Current Password + New Password + Confirm（同 M0 密码规则）；成功后清 session 强制重新登录。
  - Security Question / Answer：需先验证 Current Password 才能修改；答案归一化后哈希存储。
- **只读安全说明**：工号与角色不可自助修改（联系 admin）。

### M4 测试用例导入（`services/importer.py`，DRI/admin）

**支持格式（已确认收窄）**：`.csv`、`.xlsx`。**不支持** `.numbers` 导入、不支持旧版 `.xls`（未安装 xlrd）。

**流程**：`上传 → 解析 → 表头归一化 → 逐行校验 → 预览与列映射 → 确认 → 建任务并落库`

1. **上传**：`POST /dri/tasks/import`，`MAX_CONTENT_LENGTH=10MB`，扩展名白名单 + MIME 兜底校验；文件只落到内存/临时目录，解析完成即删。
2. **解析**：
   - CSV：`open(..., newline="", encoding="utf-8-sig")` + `csv.reader`（**必须用 csv 模块**：实测 `testcases.csv` 的 `Schedule Test` 单元格内含裸 LF 换行，且文件混合 CRLF/LF）。编码回退顺序：`utf-8-sig` → `utf-8` → `gb18030` → 失败报 `Unsupported file encoding`。
   - XLSX：openpyxl `read_only=True, data_only=True`，取第一个可见 worksheet；`None` 单元格转空串；数字类型保真（避免 `99.0` 变字符串）。
3. **表头归一化**：取第一行作为表头 → 每格 `strip()` + 小写 + 去除非字母数字字符 → 与别名表匹配：

   | 目标字段 | 接受别名（归一化后） |
   |---|---|
   | `row_index`（可忽略） | ``, `#`, `no`, `index`, `sn`, `seq` |
   | `unit` | `unit`, `dut`, `device`, `hostname` |
   | `cable_dongle` | `cabledongle`, `cable`, `dongle`, `cableadapter` |
   | `category` | `category`, `type`, `cat` |
   | `usb_port` | `usbport`, `port`, `usb` |
   | `schedule_test` | `scheduletest`, `test`, `testcase`, `testname`, `schedule` |
   | `tstt_estimate` | `tsttestimatetime`, `estimatetime`, `tstt`, `estimate`, `time`, `duration` |

   > 实测 `testcases.csv` 表头为 `['', 'Unit', 'Cable/Dongle', 'Category', 'USB port', 'Schedule Test', 'TSTT estimate time']` —— 首列表头为空字符串，须识别为序号列并忽略其原值。
4. **列映射界面**：预览页顶部给 7 个下拉，默认按别名自动匹配，未匹配的字段标红要求手动指定；用户可调整后重新校验：解析出的原始行以 JSON 暂存于 `instance/tmp/import_{uuid}.json`（服务端保留 30 分钟，确认或取消后删除），**不放入 session**，避免 5000 行长文本撑爆 Cookie。
5. **逐行校验**（错误按行收集，最多展示前 200 条并可下载完整错误 CSV）：
   - 必填：`unit` 非空、`schedule_test` 非空
   - `tstt_estimate`：可空；非空时必须能转成 ≥ 0 的数字，`round(2)`；超 100000 视为异常
   - 全空行跳过（不计入错误）
   - 重复：同文件内 `(unit, schedule_test)` 指纹重复 → 标记 `Duplicate`，默认跳过，可勾选 `Import duplicates anyway`
   - 单元格长度上限：`unit/category/usb_port/cable_dongle` ≤ 200 字符，`schedule_test` ≤ 20000 字符（超出报错，不静默截断）
   - 行数上限：单文件 ≤ 5000 数据行（超出报错并提示拆分）
   - 未映射的多余列 → 存入 `extra_json`（保留原始列名与值），不报错
6. **确认建任务**：预览页底部表单填 Task Title（默认取文件名去扩展名）、Group（DRI 固定为自己组，admin 可选）、Tags（多选 + 可即时新建）、Due Date（`<input type="date">`，**必填**，不得早于今天）、Notes。
7. **落库**（单事务）：创建 `Task(status='draft')` + `task_tags` + `import_batches` + 批量 `test_cases`（`bulk_save_objects`，每 500 条 flush）+ 为每条用例**不**创建 assignment。更新 `tasks.case_count` / `estimate_total`。失败整体回滚并提示。
8. **追加导入**：`POST /dri/tasks/<id>/import` 向已存在的 `draft` 任务追加用例；`row_no` 续号；跨批次去重（与已有 `fingerprint` 比对）；`in_progress`/`completed` 任务禁止追加（提示归档或新建一轮）。

### M5 测试任务管理（DRI/admin）

- **DRI 首页 `/dri/`**：显示本组「正在进行」的任务（`status in (draft, in_progress)`），**按 Tag 分组归类**（无标签归入 `Untagged`；标签按 `sort_order` 排序，组内任务按 `due_date` 升序）。每个标签一个可折叠卡片，标题栏显示标签名 + 色块 + 任务数；卡片内每个任务一行/一卡：
  - 标题、状态徽标、Due date（逾期红色 `Overdue by N days`，临期 3 天内橙色）
  - 进度条：`completed / total cases`（含百分比）+ 次级工时进度 `Σ完成预估 / Σ总预估`
  - Pass / Fail / Blocked / N-A 计数徽标
  - 成员负载迷你条（每人 total/completed，hover 显示 tooltip）
  - 快捷按钮：`Assign`、`Cases`、`Dashboard`、`Export`
  - 顶部汇总条：进行中任务数、总用例、整体完成率、逾期任务数
- **admin 首页 `/admin/`**：系统概览（用户数/组数/进行中任务数/今日活跃）+ 最近 20 条审计 + 快捷入口（Groups、Users、All Tasks 只读列表）。
- **member 首页 `/member/`**：**v1 留白**，只显示欢迎卡片（头像 + `Welcome, {name}` + 一句 `Your test tasks are under "My Tasks".`）+ 一个空的 `Coming soon` 占位区块，模板与路由预留，后续升级不改结构。
- **任务列表页 `/dri/tasks`**：本组全部任务（含 completed/archived），筛选（状态 / 标签 / Due date 区间）+ 搜索标题 + 分页 + 排序。
- **admin 任务列表 `/admin/tasks`**：跨组只读列表（多一列 Group），可进入任务详情查看与导出，但不能改分配/结果/任务字段（按钮隐藏且服务端拒绝）。
- **任务详情页 `/dri/tasks/<id>`**：
  - 头部：标题、状态、标签、组、创建人、Due date、Notes、进度汇总、操作（Import more / Assign / Dashboard / Export / Edit / Archive）
  - 用例表：`#`、Unit、Cable/Dongle、Category、USB port、Schedule Test（截断 + 展开）、Estimate、Assignee、Status、Result、Radar/Notes（截断）
  - 筛选：Assignee / Status / Result / Category / Unit / 关键字（Unit 与 Schedule Test 子串）；分页 50/页；批量勾选 → `Assign to…` / `Unassign`
- **任务编辑**：可改 title、tags、due_date、notes、status（受限：只能 draft→in_progress→completed→archived 顺序或回退到 in_progress）。`archived` 后整任务只读（禁止改结果/分配/追加导入，仍可导出与查看）。
- **删除任务**：仅 `draft` 且 0 条 assignment 时允许硬删（二次确认，显示将删除 N 条用例）；其他状态只能 `Archive`。

### M6 用例分配（`services/assigner.py`，DRI/admin）

**分配页面 `/dri/tasks/<id>/assign`**：左侧「未分配用例」列表（可多选/全选/按筛选选），右侧「成员」卡片（每人显示当前已分配条数与预估工时合计、进度）；中间操作按钮。

- **自动分配（Auto）**（已确认：**不考虑请假/排除人员**）
  - 候选人：本组所有 `is_active=True` 且 `deleted_at IS NULL` 的用户（含 DRI 自己）。
  - 目标：**按预估工时均衡**，用 LPT（Longest Processing Time）贪心 —— 用例按 `tstt_estimate` 降序，依次分给当前累计工时最小的成员；`tstt_estimate` 为空的用例按组内中位数估算（无中位数则按 0，并在结果页提示 `N cases without estimate were balanced by count`）。
  - 参数：`Only unassigned cases`（默认 true）、`Include cases already assigned`（false → 保留现有分配；true → 先清空本任务全部 assignment 再重分，二次确认）。
  - 结果预览：先算后展示（每人条数 + 工时 + 差值），用户点 `Confirm` 才写库；写库时 `assigned_mode='auto'`、`assigned_by`、`assigned_at`。
- **手动分配（Manual）**
  - 多选用例 → `Assign to…` 下拉选人；或用例行的 assignee 下拉即时改（`fetch()` 保存）。
  - 支持改派（覆盖 assignee，保留已录结果并给 warning：`This case already has a result. Reassigning keeps the result.`）与取消分配（删除 assignment 行；若已有结果需二次确认）。
  - `assigned_mode='manual'`。
- **AI 分配（stub）**：`AiAssignStrategy` 抛 `NotImplemented`，UI 上按钮 disabled 且 tooltip `Coming soon`；`assigned_mode` 枚举已含 `ai`。
- **约束**：只有本组任务可分配；`archived` 任务禁止；分配对象必须是本组成员（admin 可跨组但只能选该任务所属组的成员）。
- 分配变更后立即重算 `tasks.status`（首次分配 → `in_progress`）。

### M7 个人测试任务执行（DRI 与 member 共用，`/my-tasks`）

- **我的任务列表 `/my-tasks`**：
  - `Current` 区：所有分配给我的、`status in (draft,in_progress)` 任务；每行显示任务标题、标签、Due date（逾期红）、我的进度条 `my completed / my total`（条数 + 工时双口径）、Pass/Fail/Blocked/NA 计数、`Continue` 按钮。
  - `History` 区：我已参与且任务 `completed`/`archived` 的记录，按 `completed_at` 倒序，分页；点进去只读查看当时填写的结果。
- **执行页 `/my-tasks/<task_id>`**：
  - 顶部：任务标题、Due date、我的进度条（含百分比）、筛选（Status / Result / Category / 关键字）。执行页**不提供**任何导出入口（见 D8：导出只在任务维度）。
  - 用例列表：每行 `#`、Unit、Category、USB port、Schedule Test（可展开全文）、Estimate、Result 下拉、Radar/Notes、Status 徽标、`Save`/`Submit` 状态提示。
  - **录入行为**：
    - Result 下拉：`Pass` / `Fail` / `Blocked` / `N/A`（**无 Skipped**，已确认）+ 空值 `—`。
    - `Associated Radars/Notes`：多行文本；软校验 —— 内容中出现形如 `[sfrb]\d{5,7}` 的编号时高亮识别为 Radar ID（仅提示，不强制格式）；`result=fail` 且该字段为空 → 阻止 Submit 并提示 `A radar ID or note is required for a failed case.`（保存草稿不阻止）。
    - 可选：`Time spent (min)`、`Internal note`（不进报告）。
    - **自动保存**：改动后 `fetch()` POST `/api/assignments/<id>/result`（JSON，CSRF token 走 `X-CSRFToken` 头），行内显示 `Saved` / `Saving…` / `Error, retry`；不整页刷新。
    - **Submit**：单条 `Submit`（校验通过后置 `completed` + `completed_at`）；顶部 `Submit all filled` 批量提交所有已填结果的用例。
    - `Reopen`：completed 的用例可重开（回 `in_progress`，写审计，任务状态回退）。
  - **进度可见**：每条用例显示状态徽标；页头进度条与计数实时更新（局部刷新）。
  - 权限：只能操作 `assignee_id == current_user.id` 的 assignment；DRI/admin 在任务详情页可代改（写审计 `assignment.result_updated_by_others`）。
- **无附件上传**（已确认 v1 不做）。

### M8 DRI Dashboard（`/dri/dashboard`）

- **轮次选择**：顶部任务下拉（默认 = 本组最近的 `in_progress` 任务；可切到 `completed`/`archived` 做历史查看）+ 组选择（admin 才可见）。
- **汇总卡片**：Total cases、Assigned、Unassigned、Completed（%）、Pass rate（pass/已出结果数）、Fail、Blocked、N/A、Overdue（未完成且已过 due date）。
- **成员状态表**（核心需求）：头像、工号、英文名、**状态徽标 `Unassigned` / `In Progress` / `Completed`**、进度条（`completed/total` + %）、工时进度（`Σ完成预估 / Σ分配预估`）、Pass/Fail/Blocked/NA 计数、未分配数、最后活动时间（`max(completed_at, assigned_at)`）、逾期高亮（任务逾期且该成员未完成 → 行标红边）；成员若已转出本组显示 `Moved out` 灰徽标、已软删除显示 `Deleted` 灰徽标（两者只读，默认隐藏，`Include moved/deleted` 开关可显示）。
  - 排序：状态（未完成优先）→ 进度升序 → 工号；支持点表头排序。
  - **点击成员行 → `/dri/dashboard/<task_id>/member/<user_id>`**：只显示**该成员在该轮任务**被分配的用例（含结果、Radar/Notes、时间戳、状态），支持筛选与分页，只读（DRI 可代改结果，写审计）。面包屑可返回。
- **历史用例执行记录**：`/dri/history` —— 跨任务查询本组成员的执行记录，筛选（成员 / 任务 / 结果 / 日期区间），分页，列含任务标题、用例摘要、结果、Radar/Notes、完成时间；可导出当前筛选结果为 CSV。
- **数据权限**：DRI 仅限本组；admin 可切组。所有聚合在 `services/stats.py` 内用单条 SQL 聚合（`group by assignee_id`）+ 少量 Python 计算，避免 N+1。

### M9 测试报告导出（`services/exporter.py`）

**范围（已确认）**：**只导出「选定的单个测试任务」的完整报告**（该任务全部用例，不按成员/结果过滤）。导出入口：任务详情页 `Export` 按钮 → 弹窗选格式 → 下载。member 无此入口。

**列映射（严格对齐 `testreport.numbers`）**

| # | 报告列 | 数据来源 |
|---|---|---|
| 1 | `#` | 顺序重排 1..N（按 `test_cases.row_no` 升序） |
| 2 | `Unit` | `test_cases.unit` |
| 3 | `Cable/Dongle` | `test_cases.cable_dongle`（空→空串） |
| 4 | `Category` | `test_cases.category` |
| 5 | `USB port` | `test_cases.usb_port` |
| 6 | `Schedule Test` | `test_cases.schedule_test`（保留换行） |
| 7 | `Test Result` | `assignments.result` → `Pass`/`Fail`/`Blocked`/`N/A`；无结果 → 空串 |
| 8 | `TSTT estimate time` | `test_cases.tstt_estimate`（分钟，数值，`round(2)`） |
| 9 | `Engineer` | `assignee.name_en`；未分配 → 空串 |
| 10 | `Associated Radars/Notes` | `assignments.radar_notes`（空→空串） |

**`.numbers` 导出算法（已实测验证）**
1. 准备干净模板 `assets/report_template.numbers`：由 `testreport.numbers` 复制后执行 `table.delete_row(num_rows=table.num_rows-1, start_row=1)`（**注意 `numbers-parser` 的签名是 `delete_row(num_rows, start_row)`，第一个参数是「删几行」而不是行号**），保存后模板只剩表头行（10 列）。此模板在 `flask init-db` 时生成一次并纳入版本库。
2. 导出时复制模板到临时文件 → `Document(path)` → `sheets[0].tables[0]`。
3. `table.add_row(num_rows=N)` 一次性补足行数（N = 用例数）。
4. 逐行 `write(row, col, value)`：`row` 从 1 开始（0 为表头），`col` 0..9；数值统一 `round(float(v), 2)`；`None` 一律写 `""`（numbers-parser 不接受 `None`）。
5. `document.save(path)` → **回读校验**：重新 `Document(path)`，断言行数 = N+1、表头 10 列文本与模板一致、每行 `Unit` 与预期一致；数值比较用 `round(x, 6)` 容差（实测 numbers 编码会把 `99` 存成 `99.00000000000001`，属已知精度表现，Numbers 中显示仍为 99，测试不得做浮点精确断言）。
6. `send_file(..., as_attachment=True, download_name=...)`，用 `after_this_request` 清理临时文件。
7. 文件名：`{TaskTitle}_{GroupName}_{YYYYMMDD}.{ext}`（标题做 slug 化：非字母数字→`_`，截断 60 字符）。
8. 导出动作写审计 `report.export`（含 task_id、格式、行数）。

**`.xlsx` 导出**：openpyxl 新建工作簿，sheet 名 `Test Report`；第 1 行表头（加粗、灰底、冻结首行、`auto_filter`）；列宽按内容估算（`Schedule Test` 固定 80，`wrap_text=True`）；同样的 10 列与数据规则；结果列按值上色（Pass 绿 / Fail 红 / Blocked 橙 / N-A 灰）。

**`.csv` 导出**：`utf-8-sig` + CRLF，表头同模板，多行单元格由 `csv.writer` 自动加引号。

**默认格式**：`.numbers`（与团队现有模板一致），三种格式并列可选。

**报告中心页 `/dri/reports`（对应导航 `Reports`）**：本组任务下拉（默认最近进行中任务，含 archived）+ 任务概要（用例数、完成率、Pass 率、Due date）+ 三个格式按钮（`Download .numbers` / `.xlsx` / `.csv`）。点击即生成并下载，服务端记录审计。admin 走 `/admin/tasks/<id>` 详情页的 `Export`，无独立报告页。

**导出前校验**：读取模板表头 10 列文本与 §M9 列映射逐一比对，不一致立即中止并报 `Report template header mismatch: expected ..., found ...`，避免模板被改后静默错位。

### M10 导航与页面骨架

- **顶栏（所有角色统一 `base.html`）**：左侧品牌 `TMS`；中间角色导航；右侧 **圆形头像 + `Welcome, {name}`** 下拉菜单（`Profile` / `Change Password` / `Logout`）。
  - admin：`name` 显示其英文名（默认播种账号为 `Admin`）；导航 = `Groups` · `Users` · `All Tasks` · `Audit`
  - dri：导航 = `Home` · `Members` · `Tasks` · `Dashboard` · `History` · `Reports`
  - member：导航 = `Home`（留白页）· `My Tasks`
  - 当前页导航项高亮（`aria-current="page"`）；未读/逾期任务在 `Home` 上显示数字徽标。
- **DRI 组员管理页 `/dri/members`**：本组成员列表（头像、工号、英文名、状态、当前任务数、完成度、`Moved in on` 日期）+ `Add Member`（从「未分组池」中选择，或提示联系 admin 新建账号）+ `Remove`（二次确认，详见 M11）。
- **通用**：flash 消息（success/danger/warning/info，Bootstrap alert，可关闭）、统一 403/404/500 错误页、空状态提示（英文）、面包屑、分页组件（partial 复用）、表格响应式（`table-responsive`）。
- **无障碍与细节**：表单 `label` 关联、错误 `aria-invalid` + `invalid-feedback`、按钮 loading 态、`fetch()` 失败可重试、所有页面 `<html lang="en">`。

### M11 组员管理（DRI）：跨组流转与历史保留

组员管理页 `/dri/members` 是「测试组人员增删模块」的实现载体：显示当前所有组员、添加组员、移除组员。**DRI 不创建账号**（建号是 admin 的 M2 职责）。

**归属模型**：`users.group_id` 单值 → 一个用户同一时间只属于一个测试组；`group_id IS NULL` 即处于**未分组池**（unassigned pool）。

**添加组员（Add Member）**
- 候选 = 未分组池中 `is_active=True`、`deleted_at IS NULL`、`role=member` 的用户（admin 用户不出现在候选中；其他组的 DRI 不可被直接拉入，需 admin 先调整）。
- 列表显示头像、工号、英文名、上次登录；支持搜索；可一次多选批量加入。
- 落库：`group_id = 本组`、`updated_at = now`；写审计 `group.member_added`（记录 from `NULL` → group）。
- 空池时提示 `No unassigned users available. Please contact the administrator.`

**移除组员（Remove）**
- 二次确认弹窗，显示该成员在本组的历史数据量（涉及任务数、assignment 条数）与文案：`Removing a member only clears the group link. The account stays active and all historical test records are kept.`
- 未完成分配处理（弹窗内单选，默认第一项）：
  1. `Reassign unfinished cases to…`（下拉选本组其他成员；转移其 `pending`/`in_progress` 的 assignment，已录结果随用例保留并提示）
  2. `Set unfinished cases to unassigned`（删除其 `pending`/`in_progress` 的 assignment 行；**已完成记录保留**）
- 落库：`group_id = NULL`（进入未分组池，账号仍 active，可自行登录，看到 member 留白首页 + `/my-tasks` 里的历史记录）、处理未完成分配、写审计 `group.member_removed`。
- 该成员被移出后**不再出现在本组成员列表**，但仍出现在旧任务的看板/历史中（`Moved out` 徽标，只读）。

**跨组流转（已确认）**：A 组 DRI `Remove` → 用户进入未分组池 → B 组 DRI 在 `Add Member` 中把该用户加入 B 组。全过程账号不被删除、密码与密保不变、**历史测试任务与执行结果完整保留**；转组不影响任何已存在的 `tasks` / `test_cases` / `assignments` 数据（这些表只按 `task.group_id` 归属，不随用户当前组变动）。

**约束**
- DRI 不能移除自己（更换 DRI 是 admin 的 M1 职责）；不能移除任何 `admin` 用户；不能跨组移除其他组的成员（只能从未分组池添加，不能直接从别组抢人）。
- 移除本组唯一 DRI 的情况不存在（DRI 不在自己的成员列表操作范围内；更换 DRI 是 admin 的 M1 职责）。
- 成员转组无需 admin 介入，但 admin 在 M2 也可直接改任何用户的 `Group`（同样保留历史，写审计 `user.group_changed`）。

---

## 7. 非功能性需求

**性能与容量**
- 目标规模：≤50 用户、≤20 组、单轮任务 ≤5000 用例、历史 ≤50 轮 → 总用例 ≤25 万行，SQLite 完全够用。
- 列表页一律服务端分页（用例 50/页，用户与任务 20/页）+ 索引覆盖筛选列；看板聚合用单条 `GROUP BY` SQL，禁止 N+1（用 `selectinload` 或聚合查询）。
- 导入 5000 行目标 < 5s（`bulk_save_objects` + 分批 flush + 单事务）；导出 5000 行 `.numbers` 目标 < 10s（若超时则提示改用 `.xlsx`）。
- 首页任务卡片聚合结果做进程内 60s 缓存（`flask.g` + 简单 TTL dict，写操作后失效），避免每次刷新全表聚合。

**并发**
- SQLite 开 WAL，允许多读单写；`busy_timeout=5000` 处理写冲突；写事务尽量短（导入除外）。
- 结果录入是行级更新，冲突概率低；`assignments` 更新带 `updated_at` 乐观检查（若他人已改动则提示刷新）。

**安全**
- 密码：`generate_password_hash(..., method="pbkdf2:sha256", salt_length=16)`；初始密码 `0000` 只以哈希形式存在。
- 全站 CSRF（Flask-WTF `CSRFProtect`），JSON 端点校验 `X-CSRFToken`。
- 会话 Cookie：`SESSION_COOKIE_HTTPONLY=True`、`SAMESITE=Lax`；生产（局域网 HTTPS 时）再加 `SECURE=True`。Remember me cookie 同样 `HTTPONLY` + `SAMESITE=Lax`，有效期 30 天，并由 `token_version` 提供「改密即失效」能力（见 M0）。
- 头像与导出文件：只允许白名单扩展名，头像重编码为 webp（消除图片内嵌脚本风险），下载一律 `as_attachment=True`，路径拼接用 `secure_filename` + 服务端生成的文件名，禁止用户控制路径。
- SQL 全部走 ORM 参数绑定；模板输出默认转义，`Schedule Test` 等长文本不用 `|safe`。
- 权限判定在每个路由入口执行（装饰器），不依赖前端隐藏。

**可运维性**
- 配置：`app/config.py` 三套（Dev/Prod/Test），敏感项走环境变量（`TMS_SECRET_KEY`、`TMS_DATABASE_URL`、`TMS_UPLOAD_DIR`）。
- 日志：应用日志 `instance/logs/app.log`（RotatingFileHandler，5×2MB）；werkzeug 访问日志保留；异常带 `request_id`。
- 审计：`audit_logs` 覆盖用户增删改、角色变更、密码重置/自助重置、组员增删、任务增删改归档、导入、分配/改派、他人代改结果、导出。admin 可在 `/admin/audit` 查看（筛选 actor/action/日期，分页）。
- 备份：`scripts/backup.sh` —— `sqlite3 app.db ".backup"` 一致性快照 + 打包 `uploads/`，输出到 `backups/YYYYMMDD-HHMM/`，保留最近 14 份。（Phase 4 交付）
- 迁移：Alembic（Flask-Migrate）。`flask db init` 已在 Phase 1 建立基线；后续模型变更一律 `flask db migrate -m "..."` + `flask db upgrade`，禁止手改生产库。

**部署（macOS，v1）**
- 开发/内部试用：`.venv/bin/flask --app run.py run --host 127.0.0.1 --port 5001`；局域网访问用 `--host 0.0.0.0`（需确认 macOS 防火墙放行）。
- 未安装 waitress，故 v1 **不提供**生产 WSGI 与开机自启；Phase 5 再补 `waitress-serve` + `launchd` plist + 日志轮转。
- 首次部署步骤写入 `README.md`：创建 venv → `pip install -r requirements.txt` → `flask db upgrade` → `flask init-db` → 启动 → 用 `0000/0000` 登录并改密。

**UI 一致性**
- 全部英文文案，集中放在模板与 `app/utils/labels.py`（枚举 → 展示名映射：`pass→Pass`、`blocked→Blocked`、`na→N/A` 等），避免散落硬编码。
- 颜色语义：Pass 绿 `#198754`、Fail 红 `#dc3545`、Blocked 橙 `#fd7e14`、N/A 灰 `#6c757d`、逾期红、临期橙。
- 图标：优先使用已本地化的 **Bootstrap Icons 图标字体** `static/icons/font/bootstrap-icons.min.css`（woff/woff2 均在仓库内，`<i class="bi bi-…">` 即可，离线可用）；需要内联 SVG 时用 `static/icons/icons/*.svg`。禁止任何 CDN 引用。

---

## 8. 测试策略

**框架**：pytest + Flask test client；`tests/conftest.py` 提供 `app`（TestConfig，临时目录 SQLite 文件而非内存库，以便验证 WAL 与回读）、`client`、`db_session`、`seeded_users`（admin/dri/member/other_dri）、`make_task`/`make_cases` 工厂、`login_as(role)` 辅助。

**单元测试（services，目标覆盖率 ≥90%）**
- `importer`：真实 `testcases.csv`（含引号内裸 LF、首列空表头、混合换行）解析正确；表头别名匹配（大小写/空格/`Cable/Dongle` 斜杠）；列映射覆盖；必填校验；estimate 类型转换与非法值；重复指纹跳过与强制导入；行数/大小/长度上限；未映射列进 `extra_json`；xlsx 路径（openpyxl 生成 fixture）；编码回退；全空行跳过；追加导入续号与跨批次去重；失败整体回滚。
- `assigner`：LPT 均衡正确性（构造工时差异大的用例集，断言最大最小差 ≤ 单个最大用例工时）；无 estimate 用例的中位数回退；`Only unassigned` 与 `Include assigned` 两种模式；候选集只含本组 active 用户（含 DRI 自己）；改派保留结果；取消分配删除行；空成员列表时报错文案。
- `exporter`：`.numbers`（复制模板 → add_row → write → save → **回读断言**表头与逐列值、行数、`round(x,6)` 容差、None→空串、换行保留）；`.xlsx`（表头/冻结/筛选/结果配色）；`.csv`（BOM、CRLF、引号转义）；文件名 slug 与截断；空任务（0 用例）导出只有表头；未分配用例 Engineer/Result 为空。
- `stats`：三态推导（Unassigned/In Progress/Completed）边界（0 分配、部分完成、全完成）；双口径进度；Pass rate 分母只算已出结果的用例；逾期判定（due_date 与今天，时区按 `Asia/Shanghai`）。
- `security`：答案归一化（大小写/多空格/首尾空白等价）；哈希校验；密码规则校验；软删除后工号可复用（部分唯一索引）；`token_version` 递增后旧 session 与旧 remember cookie 均失效。
- `membership`（组员流转）：移出组员 → `group_id` 置空 + 未完成分配按所选策略处理 + 已完成记录保留；另一组 DRI 从未分组池加入成功；旧组看板仍显示该成员 `Moved out` 行且数据不变；成员本人 History 跨组完整；DRI 不能跨组移除他人组员。
- `avatars`：非法格式拒绝、超大拒绝、缩放后为 256×256 webp、旧文件清理。

**路由/权限测试**
- 权限矩阵表驱动测试：对每条受保护路由 × 4 种身份（匿名、member、dri、admin）断言 200/302/403，覆盖跨组越权（dri 访问他组任务 → 403）。
- 关键流程端到端：登录 → 强制改密 + 设密保 → 建组 → 指派 DRI → 建用户（默认 0000）→ 新用户首登改密 → 导入 `testcases.csv` 建任务 → 打标签 → 自动分配 → 成员录结果（含 Fail 必填校验）→ Submit → Dashboard 三态与进度 → 导出 `.numbers` 并回读校验 → admin 软删用户 → 恢复。
- 忘记密码流程：正确答案重置成功、错误答案失败、未设密保走不通。
- Remember me：勾选后 cookie 存在且 30 天有效；不勾选为会话级；改密后旧 remember cookie 访问被拒（跳登录）。
- CSRF：POST 缺 token → 400。

**不做的测试**：不测 Bootstrap 前端渲染细节；不做浏览器端到端（无 Playwright）；性能只做导入/导出的粗粒度计时断言（宽松阈值）。

---

## 9. 里程碑

| Phase | 内容 | 验收标准 |
|---|---|---|
| **P1 地基** | 工程骨架、config、extensions、全部 models + Alembic 基线迁移、认证（登录/登出/强制改密+密保/忘记密码）、RBAC 装饰器、`base.html` 与导航、错误页、profile（资料/头像/改密/密保）、admin 组管理 + 用户管理（软删除/恢复/重置密码）、`flask init-db`、pytest 骨架 | 三个角色能登录并完成强制改密与密保设置；admin 能增删改组与用户（软删除+恢复）；权限矩阵测试全绿 |
| **P2 任务流** | importer（csv/xlsx + 预览 + 列映射 + 校验）、任务 CRUD、标签、Due date、任务详情用例表与筛选分页、assigner（LPT 自动 + 手动改派）、DRI 首页按标签归类卡片、组员管理页 | 用 `testcases.csv` 与一份 xlsx 建任务成功；自动分配工时均衡；首页按标签分组显示进行中任务 |
| **P3 执行与看板** | 我的任务（Current/History）、执行页（下拉结果、Radar/Notes、自动保存、Submit/Reopen、Fail 必填校验）、stats、Dashboard（汇总卡 + 成员三态 + 进度）、成员详情下钻、历史执行记录页 | member 能录完结果并看到自己进度；DRI 看板三态与下钻正确；越权访问被拒 |
| **P4 报告与打磨** | exporter（.numbers/.xlsx/.csv + 回读校验）、`assets/report_template.numbers` 生成、导出弹窗与审计、空状态/分页/可访问性打磨、备份脚本、README | 一键导出选定任务报告，`.numbers` 用 Numbers 打开列与模板一致；备份脚本产出可恢复快照 |
| **P5 可选** | AI 分配、附件上传、通知、waitress + launchd、PostgreSQL 切换验证、多轮对比报表 | 视需要排期 |

---

## 10. 已确认决策（Decisions Log）

| # | 决策 | 来源 |
|---|---|---|
| D1 | 采用方案 A：Flask 服务端渲染单体 + Bootstrap 5 + SQLite | 用户确认 |
| D2 | 不做登录失败节流/锁定 | 用户确认 |
| D3 | 首次登录强制改密时同时设置密保问题与答案；忘记密码通过密保自助重置 | 用户确认 |
| D4 | 用户删除采用软删除（保留历史记录），可恢复 | 用户确认 |
| D5 | 用例导入仅支持 Excel(.xlsx)/CSV，不支持 .numbers 与 .xls | 用户确认 |
| D6 | 自动分配不考虑请假/排除人员，候选=本组全部 active 成员 | 用户确认 |
| D7 | v1 不做用例附件/截图上传 | 用户确认 |
| D8 | 报告只导出「选定的单个测试任务」的完整数据，不做按成员/结果过滤导出 | 用户确认 |
| D9 | Test Result 枚举 = Pass / Fail / Blocked / N/A（无 Skipped） | 用户确认 |
| D10 | 依赖已装 Pillow / Flask-Migrate / pytest；未装 waitress → v1 用 `flask run` | 用户确认 |
| D11 | 登录名 = 工号（Employee ID） | 假设，未被反对 |
| D12 | `Fail` 提交时必填 Radar ID 或说明（草稿保存不强制） | 假设，未被反对 |
| D13 | 一人同一时间只属一个测试组；DRI 可把成员移出到「未分组池」，另一组 DRI 可将其加入；转组不删账号、历史测试任务与结果完整保留；admin 全局只读可见所有组 | 用户确认 |
| D14 | `TSTT estimate time` 单位 = 分钟（Numeric(8,2)） | 假设，未被反对 |
| D15 | 报告 `Engineer` 列 = 执行人英文名 `name_en` | 假设，未被反对 |
| D16 | 导出默认 `.numbers`（模板填充），同时提供 `.xlsx` / `.csv` | 假设，未被反对 |
| D17 | 用例按任务快照存储，不建全局用例库 | 假设，未被反对 |
| D18 | 未分配用例不建 assignment 行；取消分配即删除该行 | 设计选择 |
| D19 | 标签全局共享，DRI 与 admin 均可创建 | 设计选择 |
| D20 | `groups.dri_id` 唯一 DRI；指派新 DRI 时原 DRI 降级为 member | 设计选择 |
| D21 | 删除测试组：组内存在任何成员或任务即阻止，需先迁移/归档 | 设计选择 |
| D22 | member 首页 v1 留白（欢迎卡 + Coming soon 占位） | 用户原始需求 |
| D23 | 登录页提供 Remember me：勾选 30 天（session + remember cookie），不勾选为浏览器会话级、闲置 8 小时超时 | 用户确认 |
| D24 | 预设密保问题精简为 5 条 + Custom（first school / favorite color / city born in / first pet / favorite movie） | 用户确认 |
| D25 | 引入 `users.token_version` 与 `get_id() = "{id}-{token_version}"`：改密/重置/软删/角色变更即刻失效所有会话与 remember cookie | 设计选择 |
| D26 | Dashboard 与历史的成员范围按 `tasks.group_id` 判定（非 `users.group_id`），转出成员显示 `Moved out` 只读徽标 | 设计选择 |

---

## 11. 风险与缓解

| 风险 | 影响 | 缓解 |
|---|---|---|
| `numbers-parser` 写出的浮点精度毛刺（实测 `99` → `99.00000000000001`） | 报告数值列被下游脚本汇总时偏差 | 写入前 `round(v,2)`；测试用 `round(x,6)` 容差；Numbers 内显示正常；必要时改推 `.xlsx` |
| `numbers-parser` 版本升级改变 `delete_row/add_row/write` 语义 | 导出静默出错 | `requirements.txt` 钉版本 `numbers-parser==4.23.2`；导出后强制回读校验；校验失败即报错不下载 |
| 报告模板被业务方改列 | 导出列错位 | 导出前校验模板表头 10 列文本与预期一致，不一致则报 `Report template header mismatch` 并中止 |
| 真实用例文件表头与样本不一致 | 导入失败 | 别名表 + 预览页手动列映射兜底；错误可下载 |
| `Schedule Test` 超长文本（样本 250+ 字符，实际可能更长） | 列表页撑破、xlsx 行高异常 | 存 Text；列表截断 + 展开；xlsx `wrap_text` + 固定列宽；上限 20000 字符 |
| SQLite 并发写（多人同时录结果） | `database is locked` | WAL + busy_timeout + 短事务 + 行级更新；失败前端自动重试一次 |
| 软删除用户的历史 assignment 展示 | 看板出现「已删除」成员 | 展示时用 `with_deleted` 查询并加 `Deleted` 徽标；看板默认只显示 active 成员，`Include deleted` 开关查看历史 |
| Remember me 30 天长效会话（共用电脑场景） | 账号被他人继续使用 | 改密/重置/软删/角色变更立即 `token_version+1` 使其失效；登录页默认不勾选并提示 `Only check this on your own device`；登出清 cookie |
| 密保答案弱（如 `red`） | 账号被他人重置 | 答案最小长度 2；提示用户设置不易猜测的答案；admin 可强制重置；内部工具接受此风险 |
| 未装 waitress，用 dev server 长期跑 | 稳定性/性能不足 | v1 明确定位为内部试用；README 标注；P5 补 waitress + launchd |

---

## 12. 附录

### A. 模板文件实测记录（2026-12-23）

`testcases.numbers` / `testcases.csv`（内容一致，2 条样例数据）

```
列: (空表头=序号) | Unit | Cable/Dongle | Category | USB port | Schedule Test | TSTT estimate time
行1: 1 | X123a:BIO | / | Docking Station | USB-C/TB #1 | r234434(...) | 99
行2: 2 | X123a:FIO | A214 | Card Reader | USB-C #2 | r123332(...含裸换行...) | 81
```

`testreport.numbers`（1 sheet / 1 table / 1 表头行 / 10 列）

```
列: (序号) | Unit | Cable/Dongle | Category | USB port | Schedule Test | Test Result | TSTT estimate time | Engineer | Associated Radars/Notes
样例: 1 | ... | Pass | 99 | Loren | (空)
      2 | ... | Fail | 81 | Tom   | s125565
```

**结论**：报告 = 用例 6 列 + `Test Result` + `TSTT estimate time` + `Engineer` + `Associated Radars/Notes`；`Engineer` 存英文名，`Associated Radars/Notes` 存 Radar ID（形如 `s125565`）或自由说明。

### B. numbers-parser 关键 API 语义（实测）

```python
Document(path)                       # 打开
doc.sheets[0].tables[0]              # 目标表；num_header_rows == 1
table.num_rows / table.num_cols      # 含表头行
table.rows(values_only=True)         # 返回含表头的全部行
table.add_row(num_rows=k)            # 末尾追加 k 行（k 必须 ≥1）
table.delete_row(num_rows=k, start_row=i)  # 从绝对行号 i 起删 k 行；i=0 会删掉表头，须从 1 起
table.write(row, col, value)         # 绝对行列号（0 基，含表头行）；value 不可为 None
doc.save(path)                       # 保存；保存后可重新打开回读校验
```

### C. CSV 解析注意点（实测 `testcases.csv`）

- 无 BOM，UTF-8；行结束符**混合** CRLF 与 LF（因引号内含裸 LF）。
- 必须 `open(path, newline="", encoding="utf-8-sig")` + `csv.reader`，禁止 `splitlines()`。
- 首列表头为空字符串 `''`，需识别为序号列并忽略其值（导入后按顺序重排 `row_no`）。
- `Schedule Test` 字段含 `‹ ›` 等非 ASCII 字符与内嵌换行，需原样保留。

### D. 环境准备（当前已就绪）

```bash
cd /Users/taylor/Desktop/study_demo
source .venv/bin/activate
pip install -r requirements.txt   # P1 生成；现有版本已实测可用
flask --app run.py db upgrade
flask --app run.py init-db        # 播种 admin(0000/0000) + 生成 assets/report_template.numbers
flask --app run.py run --port 5001
pytest -q
```
