# Deploy to Render

## Settings
| Item | Value |
|---|---|
| Service type | Web Service (Python) |
| Build Command | `pip install -r requirements.txt` |
| Start Command | `uvicorn app.main:app --host 0.0.0.0 --port $PORT` |
| Health Check Path | `/health` |
| Env `PYTHON_VERSION` | `3.14.0` (or the newest 3.14.x Render supports) |
| Env `DATABASE_URL` | Render Postgres **Internal Database URL** |

`app/db.py` converts `postgresql://` → `postgresql+psycopg://` automatically.
Tables are created on startup (`Base.metadata.create_all`).

## First staff account
Render free plan has no Shell, so run the script **locally** against the Render DB
using the **External Database URL** (PowerShell):

```powershell
$env:DATABASE_URL="<External Database URL>"
python -m scripts.create_staff admin@gadgetmy.com
Remove-Item Env:DATABASE_URL
```

Use a strong password — the site is public.

## Verify
```powershell
$env:BASE_URL="https://<your-app>.onrender.com"
$env:STAFF_EMAIL="admin@gadgetmy.com"; $env:STAFF_PASSWORD="<password>"
python -m scripts.smoke
```
Note: smoke creates a test product (deactivated at the end) and 2 test orders.
