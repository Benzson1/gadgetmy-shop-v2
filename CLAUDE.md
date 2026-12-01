# CLAUDE.md — GadgetMY Shop

Project instructions for AI-assisted development (Claude Code).

## Brief
GadgetMY is a Malaysian e-commerce shop selling limited-edition gadgets. Build its order & inventory system.

- Storefront: browse/search products, multi-item cart, checkout.
- Staff login with hashed passwords (bcrypt).
- Product management: create / edit / deactivate (soft delete, `is_active=false`) / search.
- Stock adjustments require a reason; every stock change (adjustment, order, cancellation) writes a `stock_movements` row.
- Orders: `pending → paid → shipped`; cancelling (pending/paid only) returns stock.
- Per-product `low_stock_threshold`.
- Dashboard: today's orders, today's revenue (excluding cancelled), low-stock product count. "Today" = Malaysia time (UTC+8).

## Business rules (must not be broken)
| Rule | Detail |
|---|---|
| Price | `> 0`, stored as integer sen (RM 12.50 = `1250`), never float |
| Stock | `>= 0` |
| Quantity per line | 1–10 |
| Items per order | sum of quantities ≤ 20 |
| Email | valid (Pydantic `EmailStr`) |
| No overselling | one transaction; per item `UPDATE products SET stock = stock - :q WHERE id = :id AND stock >= :q AND is_active`; any rowcount 0 → roll back the whole order → 409 |

### Status codes
| Code | Used for |
|---|---|
| 400 | well-formed but business-invalid (duplicate product line, adjustment delta 0) |
| 401 | not logged in / bad token / wrong credentials |
| 404 | resource not found |
| 409 | conflicts with current state (not enough stock, invalid status transition, stock would go < 0, duplicate SKU, inactive product) |
| 422 | validation errors (price ≤ 0, quantity out of range, invalid email, > 20 items, blank reason) |
| 429 | rate limited (login, checkout; per client IP) |

Full rule ↔ test table: `docs/RULES.md`.

## Tech
- Python 3.14 (Windows: `py -V:3.14`), venv in `.venv/`
- FastAPI + SQLAlchemy 2.x + Pydantic v2
- SQLite locally (`sqlite:///./gadgetmy.db`); Postgres in production via `DATABASE_URL` (`postgresql://` is converted to `postgresql+psycopg://`)
- Frontend: vanilla HTML/JS served from `static/`
- Tests: pytest + TestClient; CI: GitHub Actions (SQLite + Postgres); deploy: Render

## Code rules
- Layout: `app/main.py`, `app/db.py`, `app/models.py`, `app/schemas.py`, `app/auth.py`, `app/ratelimit.py`, `app/routers/*.py`, `static/`, `tests/`.
- Money is always integer sen; convert to `RM x.xx` only for display.
- All SQL through SQLAlchemy (parameterized), never string-built.
- Store only bcrypt password hashes and SHA-256 token hashes; never log or return passwords or tokens.
- Staff APIs require login (401); customer APIs (browse, checkout) do not.
- Every stock write also writes `stock_movements`, in the same transaction.
- Frontend never inserts data as HTML (no `innerHTML`); pages work under CSP `default-src 'self'`.
- Client IP for rate limiting: on Render use `CF-Connecting-IP` (Render passes client `X-Forwarded-For` through; see #19).
- Keep it simple: no unrequested features or extra abstraction layers.
- Every business rule has at least one test; tests use a separate database.

## Workflow (per ticket)
1. Branch from latest `main`: `issue-<n>-<short-name>`.
2. Spec + rule test table live in the GitHub issue; agree on it before coding.
3. Implement + tests → `pytest` green.
4. Commit → push → `gh pr create --base main` with `Closes #<n>` and the key code to review.
5. CI must be green. A human reviews and merges; the AI never merges.
6. After deploy: run `scripts/smoke.py` against the live URL.

## Commands
```
py -V:3.14 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python -m scripts.create_staff admin@gadgetmy.com
uvicorn app.main:app --reload
pytest
python -m scripts.smoke   # needs BASE_URL, STAFF_EMAIL, STAFF_PASSWORD
```

## Status
- Issues #1–#7 done and deployed: https://gadgetmy-shop.onrender.com
- Security review fixes: #15, #19. Backlog: #17.
