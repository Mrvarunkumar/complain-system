# Smart Complaint Management System

A civic technology platform where citizens report problems (potholes, garbage,
water leaks, streetlight failures, etc.), an AI model classifies and routes
them to the right department, and department staff resolve them under
tracked SLA deadlines.

- **Frontend:** HTML5 + CSS3 + vanilla JavaScript (no framework), Chart.js, Leaflet/OpenStreetMap
- **Backend:** Python 3.12 + Flask REST API, SQLAlchemy ORM, JWT auth, bcrypt
- **Database:** PostgreSQL (designed for [Neon](https://neon.tech))
- **AI/ML:** scikit-learn (TF-IDF + Multinomial Naive Bayes), trained and saved with joblib

---

## 1. Architecture at a glance

```
Browser (static HTML/CSS/JS)  ──fetch()──>  Flask REST API  ──SQLAlchemy──>  PostgreSQL (Neon)
                                                 │
                                                 ├──> scikit-learn model (ml/complaint_model.pkl)
                                                 ├──> Flask-Mail (SMTP, optional)
                                                 └──> local disk or Cloudinary (complaint photos)

Separate process: backend/scheduler.py  ──hourly──> checks SLA deadlines, emails admin on overdue items
```

The frontend and backend are **fully decoupled**: the frontend talks to the
API only through `fetch()` calls (see `frontend/assets/js/api.js`), authenticated
with a JWT stored in `localStorage`. This means you can host the frontend as
static files anywhere (Netlify, S3, GitHub Pages, or just a local dev server)
independently of where the Flask API runs.

### Project structure

```
SmartComplaintManagement/
├── backend/                 Flask application
│   ├── app.py                Application factory + CLI commands
│   ├── config.py              All settings, read from environment variables
│   ├── extensions.py          Shared Flask extension instances
│   ├── seed.py                 Seeds default departments + SLA targets
│   ├── scheduler.py            Separate process: hourly SLA overdue check
│   ├── wsgi.py                  Gunicorn entry point
│   ├── models/                  SQLAlchemy models (one file per table)
│   ├── routes/                  Flask Blueprints (one file per API area)
│   ├── services/                 AI classification, email, SLA calc, uploads
│   ├── utils/                     Decorators, validators, helpers
│   ├── migrations/                 Flask-Migrate/Alembic migration scripts
│   └── requirements.txt
├── ml/                        AI/ML pipeline
│   ├── dataset.csv             Labeled training data (demo dataset -- see note below)
│   ├── train_model.py            Trains TF-IDF + Naive Bayes, saves complaint_model.pkl
│   ├── evaluate_model.py          Sanity-checks the trained model on sample text
│   └── complaint_model.pkl         The trained model (generated, already included)
├── frontend/                  Static site, no build step
│   ├── index.html, about.html, login.html, register.html, track-complaint.html
│   ├── citizen/dashboard.html, admin/dashboard.html, department/dashboard.html
│   └── assets/css/styles.css, assets/js/*.js
├── tests/                     pytest suite (29 tests, see section 6)
├── .env.example
└── README.md
```

---

## 2. Prerequisites

- Python 3.12+ and `pip`
- A [Neon](https://neon.tech) account (free tier is enough) for PostgreSQL
- A modern browser
- (Optional) VS Code with the "Live Server" extension, or just Python's
  built-in `http.server`, to serve the static frontend

---

## 3. Backend setup (Windows PowerShell)

```powershell
# 1. Clone/unzip the project, then move into it
cd SmartComplaintManagement

# 2. Create and activate a virtual environment
python -m venv venv
venv\Scripts\Activate.ps1

# 3. Install dependencies
cd backend
pip install -r requirements.txt

# 4. Configure environment variables
copy ..\.env.example .env
notepad .env
```

In `.env`, at minimum set `DATABASE_URL` to your Neon connection string
(Neon dashboard → your project → **Connection Details** → copy the
`postgresql://...` URI, which already includes `?sslmode=require`).
Leaving `DATABASE_URL` unset falls back to a local SQLite file so you can
try the app immediately, but **production must use Neon/Postgres**, per
the project's database requirement.

```powershell
# 5. Create the database schema
$env:FLASK_APP="app.py"
flask db upgrade

# 6. Seed default departments and SLA targets
python seed.py

# 7. Create your administrator account (interactive -- never hardcoded)
flask create-admin

# 8. Run the development server
python app.py
```

The API is now running at `http://localhost:5000`. Check it with:
`curl http://localhost:5000/api/health`

**macOS/Linux** users: replace `venv\Scripts\Activate.ps1` with
`source venv/bin/activate`, and `$env:FLASK_APP="app.py"` with
`export FLASK_APP=app.py`.

### Running the SLA scheduler (optional, separate process)

```powershell
# In a second terminal, with the venv activated:
cd backend
python scheduler.py
```

This checks for overdue complaints once an hour and emails the address in
`ADMIN_NOTIFICATION_EMAIL`. With no SMTP configured (see below) it logs
what it would have sent instead of claiming delivery.

### Enabling real email delivery (optional)

By default `MAIL_ENABLED=false`, so the app runs normally but every
"email sent" response is honestly reported as `false` and nothing is
actually delivered -- the project's requirement is to never claim an email
was sent unless it really was. To turn it on, set `MAIL_ENABLED=true` and
fill in `MAIL_SERVER` / `MAIL_USERNAME` / `MAIL_PASSWORD` in `.env` (for
Gmail, use an [app password](https://myaccount.google.com/apppasswords),
not your normal password).

### Enabling Cloudinary for image uploads (optional)

By default, complaint photos are saved to `backend/uploads/` and served at
`/uploads/...`. For a real deployment, create a free
[Cloudinary](https://cloudinary.com) account and set `CLOUDINARY_URL` in
`.env` -- uploads will then go there automatically and the image URLs
stored in PostgreSQL will point at Cloudinary instead of local disk.

---

## 4. Frontend setup

No build step. Serve the `frontend/` folder with any static file server, e.g.:

```powershell
cd frontend
python -m http.server 5500
```

Then open `http://localhost:5500` in your browser. The default
`CORS_ORIGINS` in `config.py` already allows `http://localhost:5500`.

If you deploy the frontend somewhere else (a different port or domain),
add that origin to `CORS_ORIGINS` in `.env`, **and** set it before the API
base URL constant in `frontend/assets/js/api.js` is used -- either edit
`API_BASE_URL` directly in that file, or add this line in each HTML page
before `api.js` loads:

```html
<script>window.SCM_API_BASE_URL = "https://your-deployed-api.com/api";</script>
```

---

## 5. The AI/ML classifier

`ml/dataset.csv` ships with **80 labeled example complaints (10 per
category)** so the full pipeline -- train → evaluate → serve predictions →
confidence-gated auto-routing -- works end-to-end out of the box. This is
explicitly a **demonstration dataset, not real complaint history**, and the
model trained on it has deliberately modest confidence scores. That's not
a bug: the AI service (`backend/services/ai_service.py`) refuses to
auto-assign a department whenever confidence is below
`AI_CONFIDENCE_THRESHOLD` (default 0.55) and instead flags the complaint
for administrator review, exactly as the project's AI requirements specify.

To retrain (e.g. after replacing `dataset.csv` with real historical
complaint text, which you should do before relying on this in production):

```powershell
cd ml
pip install -r ../backend/requirements.txt   # scikit-learn/pandas/joblib are in there
python train_model.py      # writes complaint_model.pkl and metrics.json
python evaluate_model.py   # sanity-check predictions on sample text
```

The script trains both Multinomial Naive Bayes and Linear SVM, prints a
full classification report for each, and ships whichever is selected
(Naive Bayes by default, since it's the one that can report a confidence
score -- see the comments in `train_model.py` for the exact logic).

---

## 6. Running the tests

```powershell
cd SmartComplaintManagement
pip install -r backend/requirements.txt   # pytest is included
python -m pytest tests/ -v
```

29 tests cover: registration/login/validation, duplicate-email rejection,
JWT-protected routes, citizens only seeing their own complaints, staff only
seeing their own department's complaints (and being blocked from others),
invalid status-transition rejection, resolution requiring remarks +
evidence, feedback rules, admin-only endpoints, department/staff CRUD, and
deactivated accounts being blocked at login. Tests run against an
in-memory SQLite database, so they need no Neon connection.

---

## 7. Default login flow for a first test run

1. `flask create-admin` → log in at `/login.html` with that email/password → lands on `admin/dashboard.html`.
2. From the admin dashboard, go to **Staff** → **New Staff Account**, pick a department, set a temporary password → that account logs in and lands on `department/dashboard.html`.
3. Register a normal citizen account from `/register.html` → logs in and lands on `citizen/dashboard.html` → **Submit Complaint**.
4. If the complaint's AI prediction is confident enough, it's auto-routed to a department immediately. Otherwise, go to the admin's **Complaints** tab and assign it manually -- this is expected with the small demo dataset (see section 5).
5. As the department staff user, open the complaint and move it through **Acknowledged → In Progress → Resolved** (remarks + a resolution photo required for the last step).
6. Back on the citizen dashboard, open the complaint to leave a star rating.
7. Anyone (logged in or not) can look up the same complaint on `/track-complaint.html` using its tracking number.

---

## 8. What's deliberately simplified in this build

Being upfront about this so nothing here is mistaken for more than it is:

- **ML dataset is a small demo set** (80 rows). See section 5 -- this is by design, not an oversight, and the confidence-threshold safety net is the correct behavior around it.
- **Email and Cloudinary are off by default** and require your own SMTP/Cloudinary credentials to actually send mail or store images off-disk -- there's no working transport without them, by necessity (we can't ship working credentials for a service we don't operate).
- **Profile editing** on the citizen dashboard is read-only; the UI is there but there's no `PATCH` endpoint wired up yet.
- **Password reset** issues a real token server-side but logs it instead of emailing it when `MAIL_ENABLED=false` (check the Flask console).
- **The admin complaint map** only plots complaints that have GPS coordinates (ones submitted via "Use My Location" or a dragged pin) -- address-only complaints won't have a pin.
- The SLA background check (`scheduler.py`) is a separate long-running process, not a thread inside the web server -- that's standard practice (web workers shouldn't also run background loops), but it does mean you need to run it explicitly if you want SLA escalation emails.

None of these affect the core request → classify → assign → resolve →
feedback workflow, which is fully functional and covered by the test suite.

---

## 9. Deployment notes

- **API:** `gunicorn --bind 0.0.0.0:8000 --workers 3 wsgi:app` from `backend/`. Set all `.env` variables as real environment variables on your host instead of a `.env` file in most PaaS setups (Render, Railway, Fly.io, etc. all support this).
- **Database:** point `DATABASE_URL` at your Neon connection string; run `flask db upgrade` once against production before first boot.
- **HTTPS:** terminate TLS at your platform's load balancer/proxy (Render, Railway, etc. do this for you); set `FLASK_ENV=production` so secure cookie flags turn on.
- **Frontend:** any static host (Netlify, Vercel, S3+CloudFront, GitHub Pages). Remember to set `window.SCM_API_BASE_URL` to your deployed API's URL, and add that frontend origin to `CORS_ORIGINS` on the backend.
- **SLA scheduler:** deploy `scheduler.py` as a second worker/service (most PaaS platforms support a "worker" process type alongside the "web" one), or as a cron job that calls `run_once()`.

---

## 10. API reference (summary)

All endpoints are prefixed `/api`. Full detail is in the route files under
`backend/routes/`; every response is JSON with a `success` boolean.

| Area | Endpoints |
|---|---|
| Auth | `POST /auth/register`, `/auth/login`, `/auth/logout`, `GET /auth/me`, `/auth/forgot-password`, `/auth/reset-password` |
| Complaints | `POST /complaints`, `GET /complaints`, `GET /complaints/<id>`, `PATCH /complaints/<id>/status`, `POST /complaints/<id>/assign`, `GET /complaints/track/<number>`, `POST /complaints/<id>/feedback`, `GET /public/stats` |
| Citizen | `GET /citizen/dashboard` |
| Department | `GET /department/dashboard`, `GET /department/complaints`, `GET /department/complaints/<id>` |
| Admin | `GET /admin/dashboard`, `/admin/analytics`, `/admin/users`, `/admin/departments` (+POST/PATCH), `/admin/staff` (+POST/PATCH), `/admin/sla-config` (+POST), `/admin/reports` (`?format=csv` for export) |
| AI | `POST /ai/classify` (preview), `GET /ai/model-status` |
| Notifications | `GET /notifications`, `PATCH /notifications/<id>/read` |

Every route enforces its own role check **server-side** via
`utils/decorators.py` -- the frontend's role-based routing is a UX
convenience only, never the real access control.
