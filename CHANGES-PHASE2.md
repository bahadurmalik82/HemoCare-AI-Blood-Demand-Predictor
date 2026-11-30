# HemoCare — Phase 2 changes

Phase 2: the ML core — demand-band classifier, hospital clustering and
the shortage-risk rule. No web UI, no login and no landing page yet —
those are Phase 3.

## Files created

- `app/ml_engine/features.py` — feature building and the two targets:
  demand band (Low / Medium / High) and the derived shortage flag.
  One shared ColumnTransformer (one-hot blood group + hospital,
  standard scaling for numerics) so train and predict use the identical
  pipeline. Includes `build_features()` (fits only on the records it is
  given — train split only) and `transform_features()` for test rows.
- `app/ml_engine/benchmark.py` — `DemandBenchmark` class:
  SVM (RBF, C=1.0, probability=True), KNN (k=3, distance weights),
  Random Forest (100 trees), Logistic Regression (max_iter=1000).
  75/25 stratified split, 5-fold CV on the TRAIN split only, best model
  by test F1-score, saved as a full Pipeline to
  `saved_models/best_demand_classifier.pkl` with
  `saved_models/benchmark_report.json`. Also `predict_demand()` and
  `load_model()` with clear errors for a missing or corrupt model file.
- `app/ml_engine/clustering.py` — per-hospital demand features and
  K-Means (k=3) grouping, re-labelled by mean demand into
  'High-demand', 'Steady', 'Low-demand', with a rule-based fallback
  when K-Means cannot run (fewer than 3 hospitals / distinct points).
- `app/ml_engine/shortage.py` — deterministic shortage-risk rule (NOT a
  trained model): band midpoint -> expected weekly units, compared with
  stock on hand. Returns (risk, expected_units, message).
- `train_models.py` — loads the seeded DB (seeds it first if missing),
  trains the benchmark, prints the report, prints the hospital groups,
  and shows one live prediction + shortage check. Run with
  `venv/bin/python train_models.py`.
- `tests/test_phase2.py` — 24 Phase 2 tests.
- `CHANGES-PHASE2.md` — this file.

## Files changed

- None from Phase 1. (One small fix in `app/ml_engine/benchmark.py`
  during this phase: the band_cutoffs report entry is now plain text
  — '0 units' / '1-2 units' / '3+ units'.)

## Demand-band cutoffs — chosen from the data, not guessed

Daily units_needed is small and zero-heavy (median 1; 42% of days need
zero units for a given hospital and group), so the originally planned
0-5 / 6-15 / 16+ bands would have left the High class almost empty.
After inspecting the seeded data (70,080 rows), the cutoffs are:

    Low    = 0 units      29,498 rows (42.1%)
    Medium = 1-2 units    18,688 rows (26.7%)
    High   = 3+ units     21,894 rows (31.2%)

Expected weekly units per band (band midpoints, for the shortage
rule): Low 0, Medium 10.5 (7 x 1.5), High 48.0 (7 x 6.855, where
6.855 is the measured mean daily units among High-band rows).

Shortage flag (derived label, for reporting only): 1 when the last 7
days' demand already exceeds the stock on hand — true for 50,257 of
70,080 rows (71.7%). It is NOT a trained target.

## Benchmark numbers (8,000-row stratified subsample, 6,000 train / 2,000 test)

The benchmark trains on a stratified subsample of 8,000 rows, not the
full 70,080. Deliberate: the RBF-kernel SVM with probability estimates
scales poorly past roughly ten thousand rows (a single fit on 8,000
rows took ~11s). The subsample preserves the class balance and the
report records the exact sample counts, so nothing is hidden.

| Model               | Accuracy | Precision | Recall | F1    | CV mean |
|---------------------|----------|-----------|--------|-------|---------|
| SVM (RBF)           | 0.724    | 0.710     | 0.724  | 0.714 | 0.723   |
| KNN (k=3)           | 0.687    | 0.684     | 0.687  | 0.685 | 0.680   |
| Random Forest       | 0.709    | 0.699     | 0.709  | 0.703 | 0.718   |
| Logistic Regression | 0.730    | 0.721     | 0.730  | 0.724 | 0.731   |

Best model: **Logistic Regression** (test F1 0.724). It wins narrowly —
the band is driven mostly by the numeric demand/stock features, where
a linear model does well, and the differences between the top three
models are small (F1 0.703-0.724). KNN is last, as expected: distance
in this mixed feature space is noisy.

Confusion matrix for the best model (rows = true, columns = predicted;
labels Low, Medium, High):
    [[712, 122, 11], [214, 235, 86], [9, 98, 513]]
The model is strongest on Low (712/845 correct) and High (513/620);
Medium is the hardest band (235/535), because 1-2 units sits on the
boundary of the other two.

## Hospital clusters (K-Means, k=3)

- High-demand: Civil Hospital Karachi (5.63 units/day), Jinnah
  Postgraduate Medical Centre Karachi (3.73), Liaquat University
  Hospital Hyderabad (4.00).
- Steady: Ghulam Muhammad Mahar Medical College Hospital Sukkur (1.39),
  Aga Khan University Hospital Karachi (2.38), Chandka Medical College
  Hospital Larkana (3.16), Peoples Medical College Hospital Nawabshah
  (2.56), Civil Hospital Quetta (2.26), Bolan Medical Complex Quetta
  (1.84), Combined Military Hospital Quetta (1.13).
- Low-demand: Civil Hospital Sukkur (1.57), Al-Khidmat Hospital Sukkur
  (0.33).

Honest note: labels come from each cluster's mean demand, and K-Means
works on four scaled features, not demand alone — so individual
hospitals can sit near a boundary (Civil Hospital Sukkur at 1.57 lands
in Low-demand while CMH Quetta at 1.13 lands in Steady, because their
other features differ). The grouping is a guide for the dashboard, not
a ranking.

## Tests

Full suite: **39 tests, all passing** (15 Phase 1 + 24 Phase 2),
run with `venv/bin/python -m unittest discover -s tests` (~25s).
Phase 2 tests cover: feature matrix shape (2,000 x 28) and no NaNs;
exact band counts; all four models training with metrics; best model
picked by F1 and the saved .pkl reloading to identical predictions;
CV running on the train split only (split indices disjoint, CV sample
count equals train size); K-Means labels and the rule fallback;
shortage-rule tiers and error cases; missing/corrupt model file
errors; predict_demand probabilities summing to 1.

Training run: `venv/bin/python train_models.py` (~40s) rebuilds the
benchmark on the 8,000-row subsample and rewrites
`saved_models/best_demand_classifier.pkl` and `benchmark_report.json`.

## What Phase 3 will use

- `predict_demand(features_dict)` -> (band, probabilities, confidence)
  for the prediction page; `load_model()` raises a clear error if the
  model file is missing or corrupt.
- `shortage_risk(band, current_stock, demand_7d)` -> (risk, expected
  units, message) for the dashboard alerts.
- `cluster_hospitals()` labels for grouping hospitals on the dashboard
  and analytics pages.
- `saved_models/benchmark_report.json` for the model-benchmark page.
