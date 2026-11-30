# HemoCare — Test Report

Date: 30 November 2026
Project: HemoCare — Emergency Blood Demand Predictor (Flask + scikit-learn)
Repository: `bahadurmalik82/HemoCare-AI-Blood-Demand-Predictor`

All numbers below come from runs actually done on this date. Nothing in
this report is estimated or copied from an earlier phase without
re-running it.

## Environment

- Python 3.12
- All dependencies pinned in `requirements.txt`: Flask 3.0.3,
  Flask-SQLAlchemy 3.1.1, Flask-Login 0.6.3, Flask-WTF 1.2.1,
  WTForms 3.1.2, Werkzeug 3.0.6, Jinja2 3.1.4, SQLAlchemy 2.0.36,
  scikit-learn 1.5.2, scipy 1.14.1, pandas 2.2.3, numpy 1.26.4,
  python-dotenv 1.0.1, email-validator 2.2.0
- Test command (project venv): `venv/bin/python -m unittest discover -s tests`

## Test suite: 69/69 passing

| File | Tests | Covers |
|---|---|---|
| `tests/test_phase1.py` | 15 | Dataset generator determinism, 12 hospitals, 70,080 demand records, blood-group shares, compatibility map, stock levels, donors, app factory, seed script |
| `tests/test_phase2.py` | 24 | Feature matrix, demand bands, all four models, best-model selection by F1, no leakage (CV on train split only), K-Means clusters, shortage rule, model save/reload |
| `tests/test_phase3.py` | 14 | Landing page, register/login flow, hospital scoping, CSRF rejection, predictions, stock updates, donors, models page, login lockout |
| `tests/test_phase4.py` | 16 | Alert generation, dedupe, hospital scoping, acknowledgement, alerts page filters, logo, form-label audit |
| **Total** | **69** | |

Run on the real project on 30 November 2026: **69 tests, 0 failures
(56.5 s)**. Run again on the fresh-install copy the same day:
**69 tests, 0 failures (41.4 s)**.

## Fresh-install proof

A clean copy of the project (no `venv/`, no `data/`, no
`saved_models/`, no `__pycache__`) was built from scratch in
`/tmp/hemocare-fresh` and verified step by step:

```bash
python3 -m venv venv
venv/bin/pip install -r requirements.txt   # OK; Flask 3.0.3, scikit-learn 1.5.2
venv/bin/python seed_data.py
venv/bin/python train_models.py
venv/bin/python -m unittest discover -s tests
venv/bin/python run.py                      # then curl the pages
```

Results:

- Seed: Hospitals 12, Blood stock 96, Demand records 70,080, Donors 14
- Train: best model Logistic Regression, test F1 0.724, accuracy 0.730;
  SVM 0.714, KNN 0.685, Random Forest 0.703 (F1). Same numbers as the
  Phase 2 run — the training is deterministic (seed 42).
- Hospital clusters reproduced exactly: High-demand — Civil Hospital
  Karachi, JPMC, Liaquat Hyderabad; Low-demand — Civil Hospital
  Sukkur, Al-Khidmat Sukkur; the other 7 Steady.
- Tests on the fresh copy: 69/69 passing.
- Live server on the fresh copy: `GET /` 200 (contains HemoCare),
  `GET /auth/login` 200, anonymous `GET /dashboard/` 302 (redirect to
  login), anonymous `GET /models/` 302, `GET /no-such-page` 404,
  `GET /static/img/logo.svg` 200. Server log had no errors.
- Live flow on the fresh copy (test client, real seeded data):
  register → login → dashboard (own hospital only) → predict week →
  stock update → donors → alerts → models. All 8 checks passed.
  Dashboard load generated 8 alerts for Civil Hospital Sukkur.

The fresh copy was deleted after verification.

## Secrets scan

Command (run 30 November 2026, excluding `venv/`, `__pycache__/` and
`*.db`):

```bash
grep -rInE -iE "password\s*=\s*['\"][^'\"]{3,}['\"]|api[_-]?key\s*=\s*['\"][^'\"]+['\"]|secret\s*=\s*['\"][^'\"]{8,}['\"]|token\s*=\s*['\"][A-Za-z0-9_\-]{16,}['\"]|BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY|sk-[A-Za-z0-9]{16,}|ghp_[A-Za-z0-9]{20,}" .
```

Result: **clean**. The only two matches were the throwaway test-only
password `<redacted>` used by the login helpers in
`tests/test_phase3.py` and `tests/test_phase4.py` for accounts that
exist only inside throwaway test databases. No real password, key or
token exists anywhere in the code.

- No `.env` file exists in the project. `.env.example` holds placeholders
  only.
- `SECRET_KEY` comes from the environment in every config. The
  development default is literally `dev-only-change-me`; production
  refuses to start without a real key.
- `.gitignore` blocks `.env`, `venv/`, `__pycache__/`, `*.pyc`,
  `.pytest_cache/`, `data/*.db`, `saved_models/*.pkl`, `*.zip`, `logs/`.
  The database, the trained model file and the virtual environment are
  never pushed to GitHub.

## Security checks confirmed

- Hospital scoping is enforced server-side (`current_user.hospital_id`
  is used, never a value from the form): one hospital cannot see or
  change another hospital's stock, dashboard or alerts. Proven by
  tests and by a live two-hospital check.
- CSRF protection on every POST form; a POST without a token is
  rejected with 400.
- Passwords are hashed with Werkzeug (bcrypt); login errors never say
  whether the email or the password was wrong; 5 failed logins lock
  the account for 15 minutes (stored in the database, survives a
  restart).
- Session cookies are HttpOnly with SameSite=Lax (Secure in
  production).
- Friendly 400 / 404 / 500 pages; no stack traces reach the browser.

## Live-flow checklist (verified on the real seeded database)

| Step | Result |
|---|---|
| Landing page loads, compatibility checker works | Pass |
| Register a hospital account | Pass (redirects to login) |
| Log in | Pass (lands on dashboard) |
| Dashboard shows only the hospital's own stock, predictions and alerts | Pass |
| Predict one group (band + probabilities + shortage risk) | Pass |
| Predict next week for all 8 groups | Pass |
| Update stock (own hospital only) | Pass |
| Donors list, group/city filters, compatible-donor search | Pass |
| Alerts page, filters, acknowledge | Pass |
| Models page (benchmark table, confusion matrix, clusters) | Pass |
| Anonymous user is redirected to login on all protected pages | Pass |
| Alert generation on seeded data: 94 alerts (64 High-risk), second run creates 0 (dedupe) | Pass |
| Cross-hospital alert acknowledgement is refused | Pass |

## Known limitations (stated honestly)

- **All demand data is realistic synthetic data** (seeded generator,
  seed 42). Hospital names are real; every demand number is generated.
  Real blood bank data can replace it later with no code change.
- **No email alerts yet.** No email is configured, so alerts are
  in-app only.
- **No admin view.** Each account belongs to one hospital and sees
  only that hospital. There is no cross-hospital admin account.
- **SQLite database.** Fine for this project and for a single-hospital
  deployment; a multi-hospital production setup would move to
  PostgreSQL.
- **Single model file.** The live site uses the best model from the
  last `train_models.py` run (Logistic Regression, F1 0.724). If the
  data changes, re-run training.
- **Medium demand band is the hardest to predict** (1–2 units a day):
  the confusion matrix shows most errors are Low↔Medium and
  Medium↔High, not Low↔High.
- **Development server.** `run.py` uses Flask's development server.
  Production needs a WSGI server (Waitress/gunicorn) behind HTTPS.

## Phase 5 changes

- `TEST-REPORT.md` (this file) — created.
- `README.md` — two stale lines fixed: the intro now says all five
  phases are complete, and the "What Phase 5 will do" section is now
  "Testing and delivery" pointing at this report. No other file was
  changed in Phase 5; no feature was added or redesigned.
