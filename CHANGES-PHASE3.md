# HemoCare — Phase 3 changelog (web app)

Phase 3 turns the Phase 1 data and Phase 2 model into a working
website: public landing page, hospital registration and login,
dashboard, single-group prediction, next-week prediction for all
groups, stock management, donors and a model benchmark page.

## Files created

Routes (`app/routes/`):
- `landing.py` — public landing page (hero, problem numbers, how it
  works, compatibility checker + full compatibility table, the 12
  hospitals, synthetic-data notice).
- `auth.py` — register / login / logout. Passwords hashed with
  Werkzeug bcrypt. Login errors never say whether the email or the
  password was wrong. 5 failed attempts lock the account for 15
  minutes (stored in the database, survives restarts). The `next`
  redirect after login only accepts relative paths inside the site.
- `dashboard.py` — the hospital's own stock, next-week prediction
  for all 8 groups, shortage alerts, demand-pattern cluster badge.
- `predict.py` — single-group prediction form (pre-filled from the
  hospital's recent history) and `/predict/week` for all groups.
- `stock.py` — stock list + per-group update (POST, CSRF-protected).
- `donors.py` — donor list with group/city filters, compatible-donor
  search for one needed group, add-donor form.
- `ml_models.py` — benchmark report page: per-model metrics, best
  model, confusion matrix, band cutoffs, hospital clusters.

Services:
- `app/services/prediction.py` — `build_next_week_features()` and
  `predict_week_for_hospital()`. See "How next-week features are
  built" below.
- `app/services/model_report.py` — `load_benchmark_report()`; returns
  None when the model has not been trained yet.

Forms: `app/forms.py` — RegisterForm, LoginForm, PredictForm,
StockUpdateForm, DonorForm (all FlaskForm, so every POST carries a
CSRF token).

Templates (`app/templates/`): `base.html` (header with text wordmark
+ inline SVG drop glyph, nav, flash messages, footer with the
developer credit), `landing.html`, `auth/login.html`,
`auth/register.html`, `dashboard.html`, `predict.html`,
`predict_week.html`, `stock.html`, `donors.html`, `donors_add.html`,
`models.html`, `errors/400.html`, `errors/404.html`,
`errors/500.html`.

Static: `app/static/css/style.css` (one stylesheet, deep teal
#0f5257 + white + soft grey, crimson only for blood/alerts, system
fonts only — the site works fully offline), `app/static/js/main.js`
(compatibility checker + flash auto-dismiss).

Tests: `tests/test_phase3.py` — 14 tests (see below).

## Files changed from Phase 1 / Phase 2 (genuine integration needs)

- `app/__init__.py` — CSRFProtect enabled for all POST routes;
  `login_manager.login_view = 'auth.login'`; startup migration that
  adds the lockout columns to an existing Phase 1 database (PRAGMA
  table_info + ALTER TABLE, seeded data untouched — verified on the
  real database: 70,080 demand rows still there); `db.create_all()`
  on startup so a fresh install boots and shows the landing page
  even before seeding; friendly 400/404/500 error pages; all seven
  blueprints registered.
- `app/models.py` — `StaffUser.failed_logins` (int, default 0) and
  `StaffUser.locked_until` (datetime, nullable) for the lockout.
- `config.py` — session cookie hardening on the base config
  (`SESSION_COOKIE_HTTPONLY=True`, `SESSION_COOKIE_SAMESITE='Lax'`,
  so development and production both get it);
  `SESSION_COOKIE_SECURE=True` in production only; testing config
  now keeps CSRF ON (`WTF_CSRF_ENABLED=True`) so the security tests
  can prove a POST without a token is rejected.
- `tests/test_phase1.py` — `test_create_app_testing` updated: the
  landing page now exists, so `GET /` is 200 and a bogus path is the
  404 case. Nothing else in Phase 1/2 tests changed.

## How next-week features are built

For each blood group, the reference day is the day AFTER the latest
demand record for that hospital and group (the seeded data ends
2025-12-30, so the wall-clock "today" would find no recent records
— the latest record date is the honest reference point):
- day_of_week / month: from the reference day.
- dengue_season: month in September–November (same rule as the
  generator).
- ramadan: the reference day inside the generator's Ramadan windows
  (11 Mar – 9 Apr 2024, 1 – 30 Mar 2025). Approximation, stated on
  the dashboard: a date far beyond the data keeps the flag of the
  latest known day.
- scheduled_surgeries: average of the last 7 days, rounded.
- accidents_7d: the most recent day's value.
- demand_7d: units actually needed in the last 7 days for that
  hospital and group (same definition as the training column).
- current_stock: the hospital's live BloodStock row for the group.

Groups with no demand records get no prediction ("no recent data"
instead of a guess). If the trained model file is missing, every
prediction page shows "Model not trained yet — run
venv/bin/python train_models.py" instead of crashing.

## Security measures implemented

- Every app page except the landing page, login and register requires
  login (Flask-Login; anonymous users are redirected to
  `/auth/login?next=...`).
- Hospital scoping is server-side only: every dashboard, prediction
  and stock query uses `current_user.hospital_id`. No hospital id is
  ever taken from a form or URL. Proven by tests (user A cannot see
  user B's hospital name or stock numbers, and a stock update touches
  only the user's own hospital).
- CSRF on every POST (Flask-WTF CSRFProtect + FlaskForm). A POST
  without a token is rejected with 400 and a friendly page. Proven
  by tests.
- Passwords hashed with bcrypt; registration requires a valid unique
  email and a password of at least 8 characters.
- Login lockout: 5 failed attempts -> 15-minute lock (database
  backed). Generic error messages throughout.
- Session cookies: HttpOnly + SameSite=Lax everywhere, Secure in
  production. SECRET_KEY still required in production.
- All user input is escaped by Jinja autoescaping; the only
  `| tojson` output is the project's own static compatibility map.
- Friendly 400/404/500 pages — no stack traces shown to users.

## Tests

Full suite: **53 tests, all passing** (15 Phase 1 + 24 Phase 2 +
14 Phase 3), run with `venv/bin/python -m unittest discover -s tests`.

Phase 3 covers: landing loads with wordmark, compatibility section
and synthetic-data notice; anonymous users are redirected to login
on all 7 protected pages; register -> login -> dashboard end to end;
registration validation (short password, duplicate email);
hospital scoping (name and stock numbers); stock update touches
only the own hospital; CSRF token present and POST without it is
rejected (400) on login and predict; predict POST returns a band,
probabilities and shortage risk; predict-week page lists all 8
groups; donor add + compatible-donor search (unavailable donors
excluded); donor group filter; models page renders the report
(Logistic Regression, F1 0.724, confusion matrix); login lockout
after 5 failures and unlock; 404 page.

Live smoke test on the real server (development, seeded database):
register -> login -> dashboard -> predict week -> stock -> donors ->
models all returned 200 with the expected content; a predict POST
returned a band and shortage risk; a stock update flashed
confirmation. The smoke-test user was deleted afterwards and the
stock value restored, so the seeded database is unchanged.

## What Phase 4 will add

Logo design (proper SVG/PNG mark to replace the text wordmark +
drop glyph), the developer badge as a designed element, professional
animations and final visual polish, shortage alert emails or
in-app alert history, and the final accessibility pass. No route or
model changes are expected — Phase 4 is presentation on top of this
working app.
