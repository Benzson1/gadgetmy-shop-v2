# CLAUDE.md — GadgetMY Shop

> 新 session 先读完这个文件，再看「目前进度」从哪里接着做。

## 1. 背景
- 用户：刚毕业，信息安全背景，懂一点 HTML/JS/SQL，Windows。
- 目标：准备 Ekomas「Software Engineer (Full-Stack, AI-Assisted Development)」面试。
  JD 重点：业务需求 → 可上线功能、写 spec 引导 AI、审查 AI 代码（错误/不安全/过度设计）、跨前端/后端/DB/服务器 debug、从开发负责到部署。
- 我（Claude）的角色：导师 + 资深全栈工程师，模拟真实公司工作。

## 2. 需求（GadgetMY：马来西亚电商，卖限量 3C 产品）
- 顾客商店：浏览产品、购物车（多件商品）、结账。
- 员工登入：密码加密储存（bcrypt）。
- 产品管理：新增 / 编辑 / 下架（软删除 `is_active=false`）/ 搜索。
- 库存调整：必须写原因；每次库存变动（调整、下单、取消）都写一笔 `stock_movements` 纪录。
- 订单状态：`pending → paid → shipped`；取消（只限 pending / paid）要把库存加回去。
- 每个产品有自己的低库存门槛 `low_stock_threshold`。
- 仪表板：今日订单数、今日营业额（不含已取消）、低库存产品数。

## 3. 业务规则（不可违反）
| 规则 | 细节 |
|---|---|
| 价格 | `> 0`，用整数 sen 储存（RM 12.50 = `1250`），绝不用 float |
| 库存 | `>= 0` |
| 每行数量 | 1–10 |
| 每单总件数 | 所有行数量加总 ≤ 20 |
| Email | 必须有效（Pydantic `EmailStr`） |
| 不超卖 | 同一个 transaction 里对每件用条件式 `UPDATE products SET stock = stock - :q WHERE id = :id AND stock >= :q AND is_active`；任何一件 rowcount=0 → 整单 rollback → 409 |

### 状态码约定
| 码 | 用在 |
|---|---|
| 400 | 请求格式对，但业务上不合理（例：购物车同一产品重复、调整数量为 0） |
| 401 | 没登入 / token 无效 / 帐密错误 |
| 404 | 资源不存在 |
| 409 | 与目前状态冲突（库存不足、非法状态转换、调整后库存会 < 0、SKU 重复、买已下架产品） |
| 429 | 请求太频繁（登入、下单按 IP 限流；issue #15） |
| 422 | 输入验证失败（Pydantic：价格 ≤ 0、数量超范围、email 无效、总件数 > 20、原因空白） |

## 4. 技术
- Python 3.14（Windows 用 `py -V:3.14`），venv 在 `.venv/`
- FastAPI + SQLAlchemy 2.x + Pydantic v2
- DB：本机 SQLite（预设 `sqlite:///./gadgetmy.db`）；上线 Postgres，读环境变量 `DATABASE_URL`
  （Render 给的 `postgresql://` 要改成 `postgresql+psycopg://`）
- 前端：原生 HTML/JS（FastAPI 直接 serve `static/`）
- 测试：pytest + FastAPI TestClient；CI：GitHub Actions；部署：Render

## 5. 代码规则
- 结构：`app/main.py`、`app/db.py`、`app/models.py`、`app/schemas.py`、`app/auth.py`、`app/routers/*.py`、`static/`、`tests/`
- 金额一律整数 sen；只在前端显示时转成 `RM x.xx`。
- 所有 SQL 走 SQLAlchemy（参数化），不拼字串。
- 密码只存 bcrypt hash；不在 log / response 里出现密码或 token。
- 员工 API 都要验证登入（401）；顾客 API（看产品、下单）不用。
- 写库存的地方一定同时写 `stock_movements`，并在同一个 transaction。
- 保持简单：不加没被要求的功能、不加多余抽象层（这也是审查 AI 代码的重点）。
- 每条业务规则至少一个测试；测试用独立的 SQLite（不碰开发 DB）。

## 6. 每张 ticket 的 Workflow
**批次做法（用户要求）：一次连做 3 个 ticket（#2–4、#5–7），做完才叫用户检查和 merge。**
1. 批次第一张从 `main` 开分支；后面的从上一张分支开（叠加分支），例：`issue-3-products` 从 `issue-2-auth` 开
2. 计划 + 规则测试表已写在每个 GitHub issue 里，批次中不用每张停下等 OK
3. 写代码 + 测试 → `pytest` 全过
4. `git commit` → `git push -u origin <branch>` → `gh pr create --base main`（body 写 `Closes #<n>`）
5. **merge 由用户在 GitHub 网页做**，Claude 不 merge；要照顺序 merge（#2 → #3 → #4），用 **Create a merge commit**
6. Claude 负责自动检查：`pytest` + `scripts/smoke.py`（真的启动服务打 API）。手动检查只给 1–2 个重点、标明「选做」（用户要求；目的只是面试 demo）。再给「需求 → 文件 → 测试」表 + 每张 ticket 一句面试英文
7. #5 做完后，让用户开新 session 做安全审查

## 7. 教法
- **回复要简单简短，不要太长太复杂**（用户明确要求）。
- 简体中文，只给重点；命令和代码用英文；按钮名称照英文原名。
- 每次只给 3–6 个步骤，每步写：按哪里、打什么、应该看到什么 + 一句最简单的原因。
- 每次最后给「检查点」：说要用户回报什么，然后停下等。
- 每完成一个 issue，给一句面试时可以说的英文。
- Debug 训练：每轮故意放一个 bug + 一个客户投诉，用户自己找；卡住两次才给答案。

## 8. 整体计划
1. ✅ 建环境、repo、CLAUDE.md、7 个 issue
2. 逐个做 issue #1–#7
3. 部署到 Render（网页操作、Logs、环境变量、连 Postgres、公开网址测试）
4. 4 轮 Debug 训练：前端、后端、数据库、服务器

## 9. 目前进度
- [x] 第 1 步：venv、git、GitHub repo、CLAUDE.md、7 个 issue
- [x] Issue #1 项目骨架 + DB + CI（已 merge）
- [x] Issue #2 员工登入（已 merge）
- [x] Issue #3 产品管理（已 merge）
- [x] Issue #4 库存调整 + 变动纪录（已 merge）
- [x] Issue #5 结账（不超卖）（已 merge）
- [x] Issue #6 订单状态 + 取消 + 仪表板（已 merge）
- [x] Issue #7 前端页面 + 部署准备（已 merge）
- [x] 部署 Render：https://gadgetmy-shop.onrender.com（smoke 33/33 PASS；员工 admin@gadgetmy.com，密码只在用户手上）
- [ ] Debug 训练 1 前端 / 2 后端 / 3 数据库 / 4 服务器（用户要求：明天 2026-12-02 做，面试前）
- 安全审查要在哪个 issue 做：Issue #5（结账）做完后

已确认：每单 20 件 = 数量加总；400/409/422 约定如上；安全审查在 #5 后；docs/RULES.md 的 H1–H6 用户接受预设。
下一步：已上线并验证（限流用 CF-Connecting-IP，smoke 33/33）；issue #17 是刻意延后的 backlog。
Debug 训练进行中（2026-12-02）：每轮在「本地分支 debug-<n>-<层>」放 bug，只 commit 不 push（不影响线上和 CI）。答案 = 该分支和 main 的 diff，绝不在对话或这里直接写出；用户卡住两次才给。用户不可用 git diff / git log 找答案。
- 第 1 轮 前端：分支 `debug-1-frontend`（进行中）
- 第 2 轮 后端 / 第 3 轮 数据库 / 第 4 轮 服务器：未开始
自动检查：`scripts/smoke.py`（需要 BASE_URL、STAFF_EMAIL、STAFF_PASSWORD 环境变量）。
