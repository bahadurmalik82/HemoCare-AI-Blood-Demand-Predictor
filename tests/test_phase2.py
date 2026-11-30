"""Phase 2 tests for HemoCare (ML core).

Run from the project root with the project venv:

    venv/bin/python -m unittest discover -s tests

The benchmark test trains on a 6,000-row stratified sample of the
seeded data (not the full 70,080 rows) and writes its model to a
temporary directory, so the real saved_models/ artifact is never
touched by the tests. The full training run is train_models.py.
"""
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest

import joblib
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app.ml_engine import benchmark as bench  # noqa: E402
from app.ml_engine import clustering  # noqa: E402
from app.ml_engine import features as feat  # noqa: E402
from app.ml_engine import shortage  # noqa: E402
from app.ml_engine.benchmark import DemandBenchmark, load_model, predict_demand  # noqa: E402
from app.ml_engine.clustering import cluster_hospitals, hospital_features  # noqa: E402
from app.ml_engine.features import (build_features, demand_band,  # noqa: E402
                                    records_to_frame, transform_features)
from app.ml_engine.shortage import shortage_risk  # noqa: E402

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
DB_PATH = os.path.join(PROJECT_ROOT, 'data', 'hemocare.db')

SAMPLE_ROWS = 6000


def _load_frame():
    """Load the seeded demand records straight from the SQLite file."""
    if not os.path.exists(DB_PATH):
        subprocess.run([sys.executable, 'seed_data.py'], cwd=PROJECT_ROOT,
                       check=True, capture_output=True)
    con = sqlite3.connect(DB_PATH)
    try:
        df = pd.read_sql_query(
            'SELECT hospital_id, blood_group, day_of_week, month, '
            'dengue_season, ramadan, scheduled_surgeries, accidents_7d, '
            'demand_7d, current_stock, units_needed FROM demand_records',
            con)
    finally:
        con.close()
    return records_to_frame(df.to_dict('records'))


class Phase2DataMixin(unittest.TestCase):
    """Shared frame for all Phase 2 tests (loaded once)."""
    frame = None

    @classmethod
    def setUpClass(cls):
        cls.frame = _load_frame()


class TestFeatures(Phase2DataMixin):

    def test_records_to_frame_columns(self):
        rows = [
            {'hospital_id': 1, 'blood_group': 'O+', 'day_of_week': 0,
             'month': 1, 'dengue_season': False, 'ramadan': False,
             'scheduled_surgeries': 3, 'accidents_7d': 2, 'demand_7d': 9,
             'current_stock': 12, 'units_needed': 0},
            {'hospital_id': 2, 'blood_group': 'AB-', 'day_of_week': 5,
             'month': 9, 'dengue_season': True, 'ramadan': False,
             'scheduled_surgeries': 8, 'accidents_7d': 5, 'demand_7d': 4,
             'current_stock': 2, 'units_needed': 4},
        ]
        frame = records_to_frame(rows)
        self.assertEqual(list(frame['band']), ['Low', 'High'])
        self.assertEqual(list(frame['shortage']), [0, 1])
        for column in feat.FEATURE_COLUMNS:
            self.assertIn(column, frame.columns)

    def test_band_cutoffs_three_nonempty_classes(self):
        # Exact counts on the seeded data (seed 42, deterministic).
        counts = self.frame['band'].value_counts().to_dict()
        self.assertEqual(counts, {'Low': 29498, 'Medium': 18688, 'High': 21894})
        for label in ('Low', 'Medium', 'High'):
            self.assertGreater(counts[label], 10000)

    def test_demand_band_boundaries(self):
        self.assertEqual(demand_band(0), 'Low')
        self.assertEqual(demand_band(1), 'Medium')
        self.assertEqual(demand_band(2), 'Medium')
        self.assertEqual(demand_band(3), 'High')
        self.assertEqual(demand_band(36), 'High')

    def test_shortage_flag_balance(self):
        # Derived label: last 7 days' demand above stock on hand.
        fraction = self.frame['shortage'].mean()
        self.assertTrue(0.70 < fraction < 0.74, fraction)
        self.assertEqual(sorted(self.frame['shortage'].unique()), [0, 1])

    def test_build_features_shape_and_no_nans(self):
        sample = self.frame.sample(n=2000, random_state=42)
        preprocessor, X, y_band, y_shortage = build_features(sample)
        # 8 blood groups + 12 hospitals one-hot + 8 numeric = 28 columns.
        self.assertEqual(X.shape, (2000, 28))
        self.assertFalse(np.isnan(X.toarray() if hasattr(X, 'toarray') else X).any())
        self.assertEqual(len(y_band), 2000)
        self.assertEqual(len(y_shortage), 2000)
        # Transforming the same rows with the fitted preprocessor gives
        # the identical matrix.
        X2 = transform_features(preprocessor, sample)
        np.testing.assert_array_equal(
            X.toarray() if hasattr(X, 'toarray') else X,
            X2.toarray() if hasattr(X2, 'toarray') else X2)


class TestBenchmark(Phase2DataMixin):
    """Trains the benchmark once (6,000-row sample, temp output dir)."""
    report = None
    tmpdir = None
    sample = None

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.sample = cls.frame.sample(n=SAMPLE_ROWS, random_state=42)
        cls.tmpdir = tempfile.mkdtemp(prefix='hemocare-phase2-')
        benchmark = DemandBenchmark(output_dir=cls.tmpdir)
        cls.report = benchmark.train_and_benchmark(
            cls.sample.drop(columns=['units_needed', 'band', 'shortage']),
            cls.sample['band'])
        cls.model_path = os.path.join(cls.tmpdir, 'best_demand_classifier.pkl')

    def test_all_four_models_trained_with_metrics(self):
        self.assertEqual(set(self.report['models'].keys()),
                         {'SVM', 'KNN', 'Random Forest', 'Logistic Regression'})
        for name, metrics in self.report['models'].items():
            for key in ('accuracy', 'precision', 'recall', 'f1', 'cv_mean', 'cv_std'):
                self.assertTrue(0.0 <= metrics[key] <= 1.0, (name, key, metrics[key]))
            self.assertEqual(len(metrics['cv_scores']), 5)

    def test_best_model_is_highest_f1(self):
        scores = {n: m['f1'] for n, m in self.report['models'].items()}
        expected = max(scores, key=scores.get)
        self.assertEqual(self.report['best_model'], expected)
        self.assertAlmostEqual(self.report['best_f1'], scores[expected])

    def test_model_file_exists_and_reloads_identically(self):
        self.assertTrue(os.path.exists(self.model_path))
        rows = self.sample.drop(columns=['units_needed', 'band', 'shortage']).head(25)
        first = joblib.load(self.model_path)
        second = joblib.load(self.model_path)
        np.testing.assert_array_equal(first.predict(rows), second.predict(rows))
        np.testing.assert_allclose(first.predict_proba(rows),
                                   second.predict_proba(rows))

    def test_confusion_matrix_for_best_model(self):
        matrix = self.report['confusion_matrix']
        self.assertEqual(matrix['labels'], ['Low', 'Medium', 'High'])
        arr = np.array(matrix['matrix'])
        self.assertEqual(arr.shape, (3, 3))
        self.assertEqual(int(arr.sum()), self.report['n_test'])

    def test_cv_runs_on_train_only(self):
        # The split indices are disjoint: no test row ever appears in a
        # cross-validation fold, because CV only ever sees the train rows.
        X = self.sample.drop(columns=['units_needed', 'band', 'shortage'])
        y = self.sample['band']
        _, _, _, _, train_idx, test_idx = bench.stratified_split(X, y)
        self.assertTrue(set(train_idx).isdisjoint(set(test_idx)))
        self.assertEqual(len(train_idx) + len(test_idx), len(self.sample))
        self.assertEqual(self.report['cv_n_samples'], self.report['n_train'])
        self.assertEqual(self.report['n_train'] + self.report['n_test'],
                         len(self.sample))

    def test_report_records_cutoffs_and_counts(self):
        self.assertEqual(self.report['band_cutoffs'],
                         {'Low': '0 units', 'Medium': '1-2 units', 'High': '3+ units'})
        # class_counts describe the data the benchmark was given (the
        # 6,000-row sample here); the full-data counts are covered by
        # test_band_cutoffs_three_nonempty_classes.
        self.assertEqual(self.report['class_counts'],
                         self.sample['band'].value_counts().to_dict())
        self.assertEqual(self.report['n_total'], len(self.sample))

    def test_predict_demand_returns_band_and_probabilities(self):
        row = self.sample.iloc[0]
        features = {c: row[c] for c in feat.FEATURE_COLUMNS}
        band, probabilities, confidence = predict_demand(features, model_path=self.model_path)
        self.assertIn(band, ('Low', 'Medium', 'High'))
        self.assertEqual(set(probabilities.keys()), {'Low', 'Medium', 'High'})
        self.assertAlmostEqual(sum(probabilities.values()), 1.0, places=5)
        self.assertTrue(0.0 <= confidence <= 1.0)
        self.assertAlmostEqual(confidence, max(probabilities.values()))

    def test_predict_demand_rejects_missing_features(self):
        with self.assertRaises(ValueError):
            predict_demand({'blood_group': 'O+'}, model_path=self.model_path)

    def test_missing_model_file_raises_clear_error(self):
        with self.assertRaises(FileNotFoundError) as ctx:
            load_model('/tmp/hemocare-no-such-model.pkl')
        self.assertIn('train_models.py', str(ctx.exception))

    def test_corrupt_model_file_raises_clear_error(self):
        bad_path = os.path.join(self.tmpdir, 'corrupt.pkl')
        with open(bad_path, 'wb') as f:
            f.write(b'this is not a model file')
        with self.assertRaises(ValueError) as ctx:
            load_model(bad_path)
        self.assertIn('corrupt', str(ctx.exception))


class TestClustering(Phase2DataMixin):

    def test_clusters_cover_all_hospitals_with_three_labels(self):
        stats = hospital_features(self.frame)
        self.assertEqual(len(stats), 12)
        labels = cluster_hospitals(stats)
        self.assertEqual(len(labels), 12)
        self.assertEqual(set(labels.values()),
                         {'High-demand', 'Steady', 'Low-demand'})
        # The busiest hospitals (big Karachi ones) must land in the
        # High-demand group; the small private one must not.
        self.assertEqual(labels[5], 'High-demand')   # Civil Hospital Karachi
        self.assertEqual(labels[3], 'Low-demand')    # Al-Khidmat Sukkur

    def test_fallback_when_too_few_hospitals(self):
        stats = pd.DataFrame([
            {'hospital_id': 1, 'mean_daily_demand': 4.0,
             'weekend_weekday_ratio': 1.2, 'dengue_ratio': 1.3, 'mean_stock': 10.0},
            {'hospital_id': 2, 'mean_daily_demand': 0.4,
             'weekend_weekday_ratio': 1.0, 'dengue_ratio': 1.0, 'mean_stock': 5.0},
        ]).set_index('hospital_id')
        labels, info = cluster_hospitals(stats, return_info=True)
        self.assertEqual(info['method'], 'rule_fallback')
        self.assertEqual(labels, {1: 'High-demand', 2: 'Low-demand'})

    def test_hospital_features_are_sane(self):
        stats = hospital_features(self.frame)
        self.assertTrue((stats['mean_daily_demand'] > 0).all())
        self.assertTrue((stats['weekend_weekday_ratio'] > 0).all())
        self.assertTrue((stats['dengue_ratio'] > 0).all())
        self.assertTrue((stats['mean_stock'] > 0).all())


class TestShortageRule(unittest.TestCase):

    def test_high_when_expected_above_stock(self):
        risk, expected, message = shortage_risk('High', 6, 5)
        self.assertEqual(risk, 'High')
        self.assertEqual(expected, 48.0)
        self.assertIn('High shortage risk', message)

    def test_low_when_stock_is_ample(self):
        risk, expected, message = shortage_risk('Low', 50, 0)
        self.assertEqual(risk, 'Low')
        self.assertEqual(expected, 0.0)
        risk, expected, _ = shortage_risk('Medium', 100, 3)
        self.assertEqual(risk, 'Low')
        self.assertEqual(expected, 10.5)

    def test_medium_between_tiers(self):
        # Medium band expects 10.5 units; stock 12 is above it but the
        # expectation is more than 70% of stock (8.4), so Medium.
        risk, expected, _ = shortage_risk('Medium', 12, 0)
        self.assertEqual(risk, 'Medium')
        self.assertEqual(expected, 10.5)

    def test_recent_demand_raises_the_expectation(self):
        # Low band expects 0, but last week actually needed 20 units.
        risk, expected, _ = shortage_risk('Low', 15, 20)
        self.assertEqual(risk, 'High')
        self.assertEqual(expected, 20.0)

    def test_invalid_band_raises_error(self):
        with self.assertRaises(ValueError):
            shortage_risk('Extreme', 10, 5)

    def test_negative_stock_raises_error(self):
        with self.assertRaises(ValueError):
            shortage_risk('Low', -1, 0)


if __name__ == '__main__':
    unittest.main()
