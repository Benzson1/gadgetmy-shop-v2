# GadgetMY Shop

Order & inventory system for GadgetMY, a Malaysian e-commerce shop selling limited-edition gadgets.

**Live:** https://gadgetmy-shop.onrender.com (free tier — first request after idle may take ~50 s)

| Page | For | What |
|---|---|---|
| `/` | Customers | Browse, search, multi-item cart, checkout |
| `/admin` | Staff | Login, dashboard, products, stock adjustments + history, orders |
| `/docs` | Developers | Interactive API docs |

## Key rules
- Money stored as integer **sen** (RM 12.50 = `1250`); price > 0, stock ≥ 0
- Quantity 1–10 per line, max 20 items per order, valid email
- **No overselling:** each item is a conditional `UPDATE ... WHERE stock >= :q` inside one transaction; any failure rolls back the whole order → `409`
- Orders: `pending → paid → shipped`; cancelling (pending/paid) returns stock
- Every stock change is logged in `stock_movements` (who, when, how much, why)
- Status codes: `400` business-invalid, `401` auth, `404` not found, `409` state conflict, `422` validation, `429` rate limit

Full rule ↔ test table: [docs/RULES.md](docs/RULES.md)

## Stack
FastAPI · SQLAlchemy 2 · Pydantic v2 · SQLite (local) / PostgreSQL (prod) · vanilla HTML/JS · pytest · GitHub Actions (SQLite + Postgres) · Render

```
app/
  main.py        app, pages, security headers
  db.py          DATABASE_URL, engine, session
  models.py      tables + DB CHECK constraints
  schemas.py     request/response validation
  auth.py        bcrypt, hashed session tokens, require_staff
  routers/       auth, products, inventory, orders, dashboard
static/          store + admin (no innerHTML, CSP-safe)
scripts/         create_staff.py, smoke.py
tests/           pytest
```

## Run locally (Windows)
```powershell
py -V:3.14 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python -m scripts.create_staff admin@gadgetmy.com
uvicorn app.main:app --reload
```
Open http://127.0.0.1:8000/ and http://127.0.0.1:8000/admin

## Test
```powershell
pytest                       # unit/integration tests
python -m scripts.smoke      # end-to-end against a running server (BASE_URL, STAFF_EMAIL, STAFF_PASSWORD)
```

## Deploy
See [docs/DEPLOY.md](docs/DEPLOY.md). Merging to `main` auto-deploys on Render.

## How this was built
AI-assisted, ticket by ticket: spec + rule test table in each GitHub issue → branch → code + tests → CI → PR → human review & merge. Project rules for the AI live in [CLAUDE.md](CLAUDE.md).
