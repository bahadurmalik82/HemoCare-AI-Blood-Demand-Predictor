"""Demand-band benchmark for HemoCare (Phase 2).

Trains four classifiers on the demand data, compares them on the same
test split, and keeps the best by F1-score. The best model (a full
sklearn Pipeline, preprocessor included) is saved to
saved_models/best_demand_classifier.pkl with a JSON report next to it.

Leakage rules followed here, stated plainly:
- The data is split into train/test FIRST (75/25, stratified).
- The preprocessor is fitted only inside a Pipeline on the training
  split, so cross-validation refits it per fold and the test split is
  never seen during fitting or cross-validation.
- Cross-validation runs on the TRAIN split only.

All demand numbers are realistic SYNTHETIC data (see
app/services/dataset_generator.py).
"""
import json
import os
from datetime import datetime, timezone

import joblib
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (accuracy_score, confusion_matrix, f1_score,
                             precision_score, recall_score)
from sklearn.model_selection import cross_val_score, train_test_split
from sklearn.neighbors import KNeighborsClassifier
from sklearn.pipeline import Pipeline
from sklearn.svm import SVC

from app.ml_engine.features import (BAND_LABELS, FEATURE_COLUMNS,
                                    make_preprocessor)

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
DEFAULT_MODEL_DIR = os.path.join(PROJECT_ROOT, 'saved_models')
DEFAULT_MODEL_PATH = os.path.join(DEFAULT_MODEL_DIR, 'best_demand_classifier.pkl')
DEFAULT_REPORT_PATH = os.path.join(DEFAULT_MODEL_DIR, 'benchmark_report.json')

# Model order is also the tie-break order: if two models tie on F1, the
# one listed first wins.
MODEL_SPECS = [
    ('SVM', SVC(kernel='rbf', C=1.0, probability=True, random_state=42)),
    ('KNN', KNeighborsClassifier(n_neighbors=3, weights='distance')),
    ('Random Forest', RandomForestClassifier(n_estimators=100, random_state=42)),
    ('Logistic Regression', LogisticRegression(max_iter=1000)),
]

_MODEL_CACHE = {}


def stratified_split(X, y, test_size=0.25, random_state=42):
    """Stratified train/test split that also returns the row indices,
    so callers (and tests) can prove the test rows never took part in
    training or cross-validation."""
    indices = np.arange(len(X))
    train_idx, test_idx = train_test_split(
        indices, test_size=test_size, random_state=random_state,
        stratify=y)
    if isinstance(X, np.ndarray):
        X_train, X_test = X[train_idx], X[test_idx]
    else:
        X_train = X.iloc[train_idx]
        X_test = X.iloc[test_idx]
    if isinstance(y, np.ndarray):
        y_train, y_test = y[train_idx], y[test_idx]
    else:
        y_train = y.iloc[train_idx]
        y_test = y.iloc[test_idx]
    return X_train, X_test, y_train, y_test, train_idx, test_idx


def load_model(model_path=None):
    """Load the saved best model. Raises a clear error if the file is
    missing (train first) or unreadable (re-train)."""
    path = model_path or DEFAULT_MODEL_PATH
    if path in _MODEL_CACHE:
        return _MODEL_CACHE[path]
    if not os.path.exists(path):
        raise FileNotFoundError(
            f'No trained model found at {path}. '
            'Run venv/bin/python train_models.py first.')
    try:
        model = joblib.load(path)
    except Exception as exc:
        raise ValueError(
            f'Saved model file at {path} is corrupt or unreadable '
            f'({exc}). Re-run venv/bin/python train_models.py to rebuild it.')
    _MODEL_CACHE[path] = model
    return model


def predict_demand(features_dict, model_path=None):
    """Predict the demand band for one hospital/group/day.

    features_dict must hold every column in FEATURE_COLUMNS
    (hospital_id, blood_group, day_of_week, month, dengue_season,
    ramadan, scheduled_surgeries, accidents_7d, demand_7d,
    current_stock). Returns (band, {label: probability}, confidence).
    """
    import pandas as pd

    missing = [c for c in FEATURE_COLUMNS if c not in features_dict]
    if missing:
        raise ValueError(f'Missing features for prediction: {missing}')
    row = {c: features_dict[c] for c in FEATURE_COLUMNS}
    row['dengue_season'] = int(bool(row['dengue_season']))
    row['ramadan'] = int(bool(row['ramadan']))
    frame = pd.DataFrame([row], columns=FEATURE_COLUMNS)
    model = load_model(model_path)
    band = str(model.predict(frame)[0])
    proba = model.predict_proba(frame)[0]
    probabilities = {str(label): float(p)
                     for label, p in zip(model.classes_, proba)}
    return band, probabilities, float(max(probabilities.values()))


class DemandBenchmark:
    """Train and compare the four classifiers on demand-band data."""

    def __init__(self, output_dir=None):
        self.output_dir = output_dir or DEFAULT_MODEL_DIR
        self.model_path = os.path.join(self.output_dir, 'best_demand_classifier.pkl')
        self.report_path = os.path.join(self.output_dir, 'benchmark_report.json')

    def train_and_benchmark(self, X, y, test_size=0.25, random_state=42, cv_folds=5):
        """X is the RAW feature frame (as produced by records_to_frame);
        y holds the band labels. Split happens first, then every model
        is fitted inside its own Pipeline on the training split only.
        Cross-validation runs on the training split only.

        Returns the report dict (also written to benchmark_report.json).
        """
        y = np.asarray(y)
        X_train, X_test, y_train, y_test, train_idx, test_idx = stratified_split(
            X, y, test_size=test_size, random_state=random_state)

        results = {}
        best_name = None
        best_f1 = -1.0
        best_model = None
        best_predictions = None

        for name, estimator in MODEL_SPECS:
            pipeline = Pipeline([
                ('preprocessor', make_preprocessor()),
                ('classifier', estimator),
            ])
            # Cross-validation on the TRAIN split only: each fold refits
            # the preprocessor, and no test row ever appears in a fold.
            cv_scores = cross_val_score(pipeline, X_train, y_train,
                                        cv=cv_folds, scoring='f1_weighted')
            pipeline.fit(X_train, y_train)
            predictions = pipeline.predict(X_test)
            f1 = float(f1_score(y_test, predictions, average='weighted'))
            results[name] = {
                'accuracy': float(accuracy_score(y_test, predictions)),
                'precision': float(precision_score(y_test, predictions, average='weighted', zero_division=0)),
                'recall': float(recall_score(y_test, predictions, average='weighted', zero_division=0)),
                'f1': f1,
                'cv_mean': float(cv_scores.mean()),
                'cv_std': float(cv_scores.std()),
                'cv_scores': [float(s) for s in cv_scores],
            }
            # Strictly greater, so a tie keeps the earlier model (the
            # order SVM, KNN, Random Forest, Logistic Regression).
            if f1 > best_f1:
                best_f1 = f1
                best_name = name
                best_model = pipeline
                best_predictions = predictions

        matrix = confusion_matrix(y_test, best_predictions, labels=BAND_LABELS)
        class_counts = {label: int((y == label).sum()) for label in BAND_LABELS}

        os.makedirs(self.output_dir, exist_ok=True)
        joblib.dump(best_model, self.model_path)

        report = {
            'trained_at': datetime.now(timezone.utc).isoformat(),
            'data_note': 'Realistic synthetic data (see app/services/dataset_generator.py).',
            'band_cutoffs': {'Low': '0 units', 'Medium': '1-2 units',
                             'High': '3+ units'},
            'class_counts': class_counts,
            'n_total': int(len(y)),
            'n_train': int(len(y_train)),
            'n_test': int(len(y_test)),
            'cv_n_samples': int(len(y_train)),
            'cv_folds': cv_folds,
            'test_size': test_size,
            'random_state': random_state,
            'feature_columns': FEATURE_COLUMNS,
            'models': results,
            'best_model': best_name,
            'best_f1': best_f1,
            'confusion_matrix': {
                'labels': BAND_LABELS,
                'matrix': [[int(v) for v in row] for row in matrix],
            },
        }
        with open(self.report_path, 'w', encoding='utf-8') as f:
            json.dump(report, f, indent=2)
        return report
