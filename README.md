# HemoCare

HemoCare is an emergency blood demand predictor for hospitals in Sindh and
Balochistan. It predicts which blood group will be needed, where and when,
so blood banks can stock the right groups **before** a shortage happens,
instead of after.

The project is built in five phases, all complete: the setup and
hospital datasets, the machine learning core, the full web app, the
shortage alerts with the final visual polish, and the final full test
pass, delivery and GitHub push. The test evidence is in
`TEST-REPORT.md`.

## Important: the data is realistic SYNTHETIC data

No real hospital gave us data. Every demand number in the database is
generated with a seeded random generator (seed 42) using realistic
patterns — hospital size, blood-group shares, weekend accident bumps,
dengue season (September-November), lower donations in Ramadan, and
steady thalassemia demand at the big hospitals. The hospital names are
real; all demand numbers are synthetic. The data is marked synthetic
everywhere it is shown, and real blood bank data can replace it later
with no code change in the models or the web app.

## Hospitals in the dataset (12)

Sukkur, Sindh: Civil Hospital Sukkur; Ghulam Muhammad Mahar Medical
College Hospital Sukkur; Al-Khidmat Hospital Sukkur.

Sindh (other cities): Aga Khan University Hospital Karachi; Civil
Hospital Karachi; Jinnah Postgraduate Medical Centre Karachi; Liaquat
University Hospital Hyderabad; Chandka Medical College Hospital Larkana;
Peoples Medical College Hospital Nawabshah.

Balochistan: Civil Hospital Quetta; Bolan Medical Complex Quetta;
Combined Military Hospital Quetta.

## Tech stack

- Python 3.12 (recommended), Flask 3.0, Flask-SQLAlchemy, Flask-Login, Flask-WTF
- SQLite (development), scikit-learn, pandas, NumPy
- All versions are pinned in `requirements.txt`. On Python 3.13 or newer,
  use `requirements-py315.txt` instead — the versions in `requirements.txt`
  have no ready-made wheels past Python 3.12, so pip falls back to
  building from source, which is very slow on Windows.

## What the site does

- **Landing page** — the problem in plain numbers, how the system works,
  an interactive blood-compatibility checker and the full compatibility
  table, the 12 hospitals covered, and an About the developer card.
- **Hospital registration and login** — staff create an account for one
  of the 12 hospitals; passwords are hashed, and 5 failed logins lock
  the account for 15 minutes. Every hospital sees only its own data.
- **Dashboard** — the hospital's current stock, next week's predicted
  demand band for all 8 blood groups, shortage risk, and its K-Means
  demand-pattern group.
- **Alerts** — shortage and low-stock alerts are saved when the
  dashboard loads or when "Check for new alerts" is pressed. Staff
  work through the list and acknowledge each alert. A badge in the
  navigation shows the unread count.
- **Predict** — predict one blood group (with "what if" values) or all
  8 groups at once, with the model's confidence and the shortage risk.
- **Stock** — update the units on hand for each blood group; groups at
  2 units or fewer are flagged low.
- **Donors** — donors shared across hospitals, with group and city
  filters, a compatible-donor search for a needed group, and an
  add-donor form.
- **Models** — the benchmark report: all four models compared on
  accuracy, precision, recall, F1 and cross-validation, the best model
  highlighted, the confusion matrix, the demand bands and the hospital
  clusters.

## The machine learning core

Four classifiers — SVM, K-Nearest Neighbours, Random Forest and
Logistic Regression — train on 8,000 daily demand rows (a stratified
sample of the 70,080), split 75/25 with 5-fold cross-validation on the
training split only. The best model by F1-score is saved and used live:
**Logistic Regression, F1 0.724, accuracy 0.730**. Demand bands are Low
(0 units a day), Medium (1–2) and High (3+), chosen from the real
distribution of the data. A deterministic shortage rule turns the
predicted band, the stock on hand and the last 7 days' demand into a
High / Medium / Low risk. K-Means groups the 12 hospitals into
High-demand, Steady and Low-demand by their demand pattern.

## How to run it

```bash
# 1. Create the virtual environment and install dependencies
python3 -m venv venv
venv/bin/pip install -r requirements.txt
# On Python 3.13 or newer, use requirements-py315.txt instead:
# venv/bin/pip install -r requirements-py315.txt

# 2. Build the database from the synthetic dataset (deletes and recreates it)
venv/bin/python seed_data.py

# 3. Start the app
venv/bin/python run.py
```

Then open http://127.0.0.1:5000

For production, set a real `SECRET_KEY` in the environment (copy
`.env.example` to `.env` and fill it in). Production refuses to start
without one.

## A first look (demo flow)

1. Open the landing page and try the compatibility checker.
2. Register a hospital account — pick e.g. Civil Hospital Sukkur, any
   name and email, a password of at least 8 characters.
3. Log in. The dashboard shows the stock, next week's prediction for
   all 8 groups, and any alerts (AB- sits at 1 unit, so it flags low).
4. Open **Alerts** from the navigation to see the saved alerts, and
   acknowledge one.
5. Try **Predict** for one group, change a value to test a "what if",
   then **Predict next week for all groups**.
6. Update a stock value on the **Stock** page and watch the dashboard
   and alerts change.
7. Open **Models** to see how the four models compare and why
   Logistic Regression won.

## Tests

```bash
venv/bin/python -m unittest discover -s tests
```

The suite covers the generator (determinism, record counts,
blood-group shares), the compatibility map, the stock levels, the
donors, the app factory, the seed script, the ML core (features,
bands, all four models, best-model selection, no leakage, clustering,
the shortage rule), the web app (landing, register/login, hospital
scoping, CSRF, predictions, stock updates, donors, the models page,
the login lockout) and the alerts (generation, dedupe, scoping,
acknowledgement, page filters, the logo and the label audit).

## Project layout

```
run.py                  Entry point
config.py               Development / Testing / Production configs
seed_data.py            Builds data/hemocare.db from the generator
train_models.py         Trains the four models, saves the best one
app/
  __init__.py           create_app() factory
  models.py             Hospital, BloodStock, DemandRecord, Donor,
                        StaffUser, Alert
  forms.py              Register, Login, Predict, StockUpdate,
                        Donor, CheckAlerts forms
  routes/               landing, auth, dashboard, predict, stock,
                        donors, models, alerts
  services/
    dataset_generator.py  Seeded synthetic dataset (seed 42)
    compatibility.py      Blood group compatibility rules
    prediction.py         Next-week feature building + predictions
    model_report.py       Benchmark report loading
    alert_service.py      Alert generation, dedupe, acknowledgement
  ml_engine/
    features.py         Feature building, demand bands
    benchmark.py        Four-model training + comparison
    clustering.py       K-Means hospital groups
    shortage.py         Shortage-risk rule
  static/               css/style.css, js/main.js, img/logo.svg,
                        img/favicon.svg
  templates/            HTML templates (incl. alerts.html,
                        errors/400.html, 404.html, 500.html)
tests/
  test_phase1.py        Setup + data tests
  test_phase2.py        ML core tests
  test_phase3.py        Web app tests
  test_phase4.py        Alerts + polish tests
data/                   SQLite database (created by seed_data.py)
saved_models/           Trained model + benchmark report (Phase 2)
```

## Testing and delivery

The full test suite (69 tests) passes, a fresh install from a clean
copy was verified end to end, and the project is published on GitHub
as `bahadurmalik82/HemoCare-AI-Blood-Demand-Predictor` in five commits, one per phase. The
evidence is in `TEST-REPORT.md`. Email alerts are a possible later
addition; no email is configured yet, so alerts are in-app only for
now.
