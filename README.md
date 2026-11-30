# GadgetMY Shop

Order & inventory system for GadgetMY, a Malaysian e-commerce shop selling limited-edition gadgets.

- Backend: FastAPI + SQLAlchemy + Pydantic
- DB: SQLite (local), PostgreSQL (production, via `DATABASE_URL`)
- Frontend: vanilla HTML/JS
- Tests: pytest, CI: GitHub Actions, Deploy: Render

## Run locally (Windows)

```powershell
py -V:3.14 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload
pytest
```

See `CLAUDE.md` for requirements, rules and workflow.
