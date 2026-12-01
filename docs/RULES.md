# GadgetMY — 规则测试表（正式版）

状态：✅ 已实作 + 有测试（E–F 在 tests/test_checkout.py、test_orders.py；G 在 test_frontend.py + Edge 无头浏览器 + CI Postgres）
审查重点：**规则对不对？有没有漏？预期的状态码合不合理？** 不用看代码。

## A. 全局规则
| # | 规则 | 输入 | 预期 | 测试 | 状态 |
|---|---|---|---|---|---|
| A1 | 价格 > 0，整数 sen | `price_sen: 0` / `-1` | 422 | `test_price_must_be_positive` | ✅ |
| A2 | 价格必须是整数 | `12.5` / `"1250"` | 422 | `test_price_must_be_integer` | ✅ |
| A3 | DB 也挡价格 ≤ 0 | 直接写 DB | IntegrityError | `test_db_rejects_non_positive_price` | ✅ |
| A4 | 库存 >= 0 | `stock: -1` | 422 | `test_stock_not_negative` | ✅ |
| A5 | DB 也挡库存 < 0 | 直接写 DB | IntegrityError | `test_db_rejects_negative_stock` | ✅ |
| A6 | 测试不碰开发 DB | 跑 pytest | 用临时 DB | `test_tests_use_separate_db` | ✅ |
| A7 | Render 网址转换 | `postgresql://…` | `postgresql+psycopg://…` | `test_normalize_db_url` | ✅ |

## B. 员工登入（#2）
| # | 规则 | 输入 | 预期 | 测试 | 状态 |
|---|---|---|---|---|---|
| B1 | 正确登入 | 对的 email + 密码 | 200 + token | `test_correct_login_returns_token` | ✅ |
| B2 | email 不分大小写 | `STAFF@…` | 200 | `test_login_email_is_case_insensitive` | ✅ |
| B3 | 密码错 | 错密码 | 401「Invalid email or password」 | `test_wrong_password_401` | ✅ |
| B4 | email 不存在，讯息一样 | 不存在的 email | 401 同一句 | `test_unknown_email_401_same_message` | ✅ |
| B5 | email 格式错 | `abc` | 422 | `test_invalid_email_format_422` | ✅ |
| B6 | 没 token | 打员工 API | 401 | `test_me_without_token_401` | ✅ |
| B7 | 假 token | `Bearer xyz` | 401 | `test_me_with_bad_token_401` | ✅ |
| B8 | 登出后 token 失效 | 用旧 token | 401 | `test_token_rejected_after_logout` | ✅ |
| B9 | token 8 小时过期 | 过期 token | 401 | `test_expired_token_rejected` | ✅ |
| B10 | 密码只存 bcrypt hash | 看 DB | 不是明文，`$2` 开头 | `test_password_stored_as_bcrypt_hash` | ✅ |
| B11 | token 只存 hash | 看 DB | 不是原 token | `test_token_stored_hashed` | ✅ |

## C. 产品管理（#3）
| # | 规则 | 输入 | 预期 | 测试 | 状态 |
|---|---|---|---|---|---|
| C1 | 新增产品 | 正常资料 | 201 + 写 1 笔「initial stock」纪录 | `test_create_ok` | ✅ |
| C2 | 门槛 >= 0 | `low_stock_threshold: -1` | 422 | `test_threshold_not_negative` | ✅ |
| C3 | 名称不能空白 | `"   "` | 422 | `test_blank_name_422` | ✅ |
| C4 | SKU 不重复（不分大小写） | `IP15` 和 `ip15` | 第 2 次 409 | `test_duplicate_sku_409` | ✅ |
| C5 | 新增/编辑/下架要登入 | 没 token | 401 | `test_create_requires_login` 等 | ✅ |
| C6 | 编辑不能改库存 | PATCH `stock: 999` | 422（要走库存调整） | `test_edit_cannot_change_stock` | ✅ |
| C7 | 编辑不存在的产品 | id 9999 | 404 | `test_edit_missing_product_404` | ✅ |
| C8 | 下架后顾客看不到，员工看得到 | 下架 | 公开列表没有、DB 保留 | `test_deactivate_hides_from_public` | ✅ |
| C9 | 搜索名称或 SKU | `q=iphone` / `q=gpx` | 只回相符的 | `test_search` | ✅ |
| C10 | 搜索 `%` 不会变万用字元 | `q=%` | 空 | `test_search_wildcard_is_literal` | ✅ |
| C11 | 低库存 = 库存 ≤ 门槛 | 库存 3/门槛 5；6/5 | true；false | `test_low_stock_flag` | ✅ |
| C12 | 顾客看不到内部栏位 | 公开列表 | 没有门槛、is_active | `test_public_hides_internal_fields` | ✅ |

## D. 库存调整（#4）
| # | 规则 | 输入 | 预期 | 测试 | 状态 |
|---|---|---|---|---|---|
| D1 | 加库存 | 5 + 3 | 200，库存 8，多 1 笔纪录 | `test_add_stock` | ✅ |
| D2 | 减库存 | 5 − 2 | 200，库存 3 | `test_remove_stock` | ✅ |
| D3 | 可以减到刚好 0 | 5 − 5 | 200，库存 0 | `test_remove_to_exactly_zero` | ✅ |
| D4 | 不能减到 < 0 | 5 − 6 | 409，库存仍 5，没新纪录 | `test_never_below_zero` | ✅ |
| D5 | 一定要写原因 | `""` / `"   "` / 没给 | 422 | `test_reason_required` 等 | ✅ |
| D6 | 调整量不能是 0 | `delta: 0` | 400 | `test_delta_zero_400` | ✅ |
| D7 | 调整量是整数 | `1.5` | 422 | `test_delta_must_be_integer` | ✅ |
| D8 | 产品不存在 | id 9999 | 404 | `test_missing_product_404` | ✅ |
| D9 | 要登入 | 没 token | 401 | `test_adjust_requires_login` | ✅ |
| D10 | 纪录：新到旧，有员工 email | 调整 2 次 | 3 笔，最新在上 | `test_history_newest_first_with_staff` | ✅ |

## E. 结账（#5）
| # | 规则 | 输入 | 预期 | 状态 |
|---|---|---|---|---|
| E1 | 正常下单 | 2 种产品，库存够 | 201，库存减少，总额对，状态 pending | ✅ |
| E2 | email 要有效 | `bad-email` | 422 | ✅ |
| E3 | 每行数量 1–10 | 0 / 11 | 422 | ✅ |
| E4 | 每单最多 20 件（加总） | 3 行 × 10 | 422 | ✅ |
| E5 | 购物车不能空 | `items: []` | 422 | ✅ |
| E6 | 同产品不能重复两行 | 同 id 两次 | 400 | ✅ |
| E7 | 产品不存在 | id 9999 | 404 | ✅ |
| E8 | 不能买已下架产品 | 下架的 id | 409 | ✅ |
| E9 | 库存不够 | 库存 2，买 3 | 409，什么都没变 | ✅ |
| E10 | **全部或全不**（核心） | A 够、B 不够 | 409，A 库存不变，没有订单 | ✅ |
| E11 | 不信任前端价格 | 多传 `price: 1` | 总额用 DB 价格 | ✅ |
| E12 | 每件写库存纪录 | 下单成功 | 每行 1 笔「order #id」 | ✅ |
| E13 | 同时抢最后一件 | 8 个人同时买最后 1 件 | 刚好 1 个成功、7 个 409 | ✅ |

## F. 订单状态 + 取消 + 仪表板（#6）
| # | 规则 | 输入 | 预期 | 状态 |
|---|---|---|---|---|
| F1 | pending → paid | | 200 | ✅ |
| F2 | paid → shipped | | 200 | ✅ |
| F3 | 不能跳步 | pending → shipped | 409 | ✅ |
| F4 | 不能倒退 | shipped → paid | 409 | ✅ |
| F5 | 不认识的状态 | `"done"` | 422 | ✅ |
| F6 | 取消 pending 加回库存 | 2 件的单 | 200，库存 +2，有纪录 | ✅ |
| F7 | 取消 paid 也可以 | | 200，库存加回 | ✅ |
| F8 | 已出货不能取消 | shipped | 409，库存不变 | ✅ |
| F9 | 取消两次不会加两次库存 | 连按 2 次 | 第 2 次 409，库存只 +2 | ✅ |
| F10 | 订单不存在 | id 9999 | 404 | ✅ |
| F11 | 要登入 | 没 token | 401 | ✅ |
| F12 | 今日订单数 | 今天 2 单（1 单取消） | 2 | ✅ |
| F13 | 今日营业额 | 同上 | 不算已取消那单 | ✅ |
| F14 | 低库存数 | 3/5 算，6/5 不算，下架不算 | 正确数量 | ✅ |
| F15 | 「今天」用马来西亚时间 | 晚上 11 点的单 | 算今天 | ✅ |

## G. 前端 + 上线（#7）
| # | 规则 | 输入 | 预期 | 状态 |
|---|---|---|---|---|
| G1 | 页面能开 | `/` 和 `/admin` | 200 HTML | ✅ |
| G2 | 显示 API 错误 | 买超过库存 | 显示讯息，购物车保留 | ✅ |
| G3 | 防 XSS | 产品名 `<img src=x onerror=alert(1)>` | 当文字显示，不跳 alert | ✅ |
| G4 | 金额显示 | 129900 | `RM 1,299.00` | ✅ |
| G5 | 后台要登入 | 没登入开 /admin | 只看到登入表单 | ✅ |
| G6 | 用 Postgres 跑 | 设 `DATABASE_URL` | smoke 全过 | ✅ |

## H. 需要你决定的业务问题（我先用了预设值）
| # | 问题 | 我的预设 | 你同意？ |
|---|---|---|---|
| H1 | 今日营业额要不要算还没付款（pending）的单？ | 算（只排除 cancelled） | |
| H2 | 已付款（paid）的单可以取消吗？（实际要退款） | 可以 | |
| H3 | 顾客能看到确切库存数（例如「剩 3 件」）吗？ | 可以 | |
| H4 | 已下架的产品还能调整库存吗？ | 可以 | |
| H5 | 员工登入多久过期？ | 8 小时 | |
| H6 | 顾客能查自己的订单吗？ | 不在范围内 | |

## I. 安全加固（#15，来自安全审查）
| # | 规则 | 输入 | 预期 | 测试 | 状态 |
|---|---|---|---|---|---|
| I1 | 登入限流 | 同 IP 1 分钟内第 6 次 | 429 + `Retry-After` | `test_login_rate_limited` | ✅ |
| I2 | 下单限流（防囤货） | 同 IP 1 分钟内第 11 单 | 429 | `test_order_rate_limited` | ✅ |
| I3 | 限流按 IP 分开 | IP A 满了 | IP B 不受影响 | `test_limits_are_per_ip` | ✅ |
| I4 | 伪造 X-Forwarded-For 无效 | 前面塞假 IP | 用 Render 加的最后一个 | `test_proxy_ip_uses_last_forwarded_entry` | ✅ |
| I5 | 不泄漏已下架产品名 | 买已下架产品 | 409，只回 id | `test_inactive_product_error_hides_name` | ✅ |
| I6 | hash 坏掉不回 500 | DB 里 hash 格式错 | 401 | `test_malformed_hash_is_401_not_500` | ✅ |
| I7 | 允许 HEAD | `HEAD /`、`/admin`、`/health` | 200 | `test_head_allowed` | ✅ |
| I8 | Render 上伪造 header 绕不过限流（#19） | 每次换假 `X-Forwarded-For` | 第 6 次仍 429（用 `CF-Connecting-IP`） | `test_spoofed_xff_cannot_bypass_login_limit` | ✅ |
| I9 | 搜索时购物车总额正确（#19） | 购物车有 A，搜索 B | A 仍正常显示和计价 | Edge 手动 / 代码 | ✅ |
| I10 | 后台数字输入检查（#19） | 门槛 `abc`、调整 `1.5` | 显示错误，不送出 | Edge 跑 `parseWholeNumber` | ✅ |
