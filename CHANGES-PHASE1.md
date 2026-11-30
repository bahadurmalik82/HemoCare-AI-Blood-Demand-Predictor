# HemoCare — Phase 1 changes

Phase 1: project setup + hospital datasets + seed data + tests.
No ML models, no web UI, no login and no landing page yet — those are
later phases.

## Files created

- `run.py` — entry point (`python run.py`, http://127.0.0.1:5000)
- `config.py` — Development / Testing / Production configs; production
  refuses to start without a real SECRET_KEY
- `requirements.txt` — all versions pinned (Flask 3.0.3, scikit-learn
  1.5.2, pandas 2.2.3, NumPy 1.26.4, and the rest)
- `.env.example` — placeholder values only, never real secrets
- `.gitignore` — blocks .env, venv/, __pycache__, data/*.db,
  saved_models/*.pkl, *.zip, logs/
- `README.md` — what HemoCare is, how to run it, and the explicit note
  that all hospital demand data is realistic SYNTHETIC data
- `app/__init__.py` — create_app() factory (SQLAlchemy + Flask-Login)
- `app/models.py` — Hospital, BloodStock, DemandRecord, Donor, StaffUser
  (bcrypt password hashing via Werkzeug)
- `app/routes/__init__.py` — empty placeholder blueprint (routes in Phase 3)
- `app/services/__init__.py`
- `app/services/dataset_generator.py` — seeded (seed 42) synthetic dataset
- `app/services/compatibility.py` — blood group compatibility rules
- `app/ml_engine/__init__.py` — placeholder (models in Phase 2)
- `app/static/` and `app/templates/` — empty directories for Phase 3
- `seed_data.py` — builds data/hemocare.db from scratch (deletes first)
- `tests/__init__.py`
- `tests/test_phase1.py` — Phase 1 test suite
- `venv/` — project virtual environment (Python 3.12)

## Hospitals in the dataset (12, names real, numbers synthetic)

Sukkur, Sindh (3): Civil Hospital Sukkur; Ghulam Muhammad Mahar Medical
College Hospital Sukkur; Al-Khidmat Hospital Sukkur.

Sindh, other cities (6): Aga Khan University Hospital Karachi; Civil
Hospital Karachi; Jinnah Postgraduate Medical Centre Karachi; Liaquat
University Hospital Hyderabad; Chandka Medical College Hospital Larkana;
Peoples Medical College Hospital Nawabshah.

Balochistan (3): Civil Hospital Quetta; Bolan Medical Complex Quetta;
Combined Military Hospital Quetta.

## Dataset assumptions and patterns

- 2 years of DAILY demand records (730 days, 1 Jan 2024 – 30 Dec 2025)
  for each hospital x blood group: 12 x 8 x 730 = 70,080 DemandRecords.
- Current stock for each hospital x group: 12 x 8 = 96 BloodStock rows.
- 14 sample donors across all 8 blood groups and 6 cities (Sukkur,
  Karachi, Hyderabad, Larkana, Nawabshah, Quetta). Phone numbers are
  clearly fake placeholders.
- Base demand scales with hospital beds (about 0.02 units per bed per
  day, all groups). Blood-group shares roughly: O+ 37%, A+ 28%, B+ 20%,
  AB+ 5%, O- 6%, A- 2%, B- 1.5%, AB- 0.5%.
- Weekend accident bump: Saturday/Sunday about 20% higher, Friday
  about 5% higher. Dengue season (Sep-Nov) raises demand about 25%.
- Ramadan: donations fall, so units_supplied falls short more often
  (18% of days vs 8% normally); units_needed stays steady.
- Steady thalassemia demand: +0.7 units/day for O+, A+ and B+ at AKUH,
  Civil Karachi, JPMC and Liaquat Hyderabad.
- Daily counts are Poisson draws around the expected value.
- units_supplied is usually units_needed (plus a 0-2 buffer) and
  sometimes 1-3 units short; never negative.
- Six stock groups are deliberately low (AB- 1 unit at Civil Sukkur,
  B- 2 at Civil Sukkur, O- 1 at Chandka Larkana, A- 1 at Bolan Quetta,
  AB+ 2 at CMH Quetta, O- 2 at Liaquat Hyderabad) so Phase 4 shortage
  alerts have something to show.
- Blood compatibility follows standard red-cell ABO/Rh rules: O-
  donates to all 8 groups, AB+ receives from all 8.

## What Phase 2 will build on top

- Demand-band classifier: Low / Medium / High units needed next week.
- Shortage-risk model: will this group run short in the next 7 days?
- K-Means grouping of hospitals by demand pattern.
- SVM, KNN, Random Forest and Logistic Regression trained and compared;
  best by F1-score saved to saved_models/ and used live.
- The features come straight from DemandRecord: hospital, blood group,
  day of week, month, dengue season, Ramadan, scheduled surgeries,
  accidents in the last 7 days, demand in the last 7 days, current stock.
