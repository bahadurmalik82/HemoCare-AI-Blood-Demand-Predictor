"""Benchmark report loader for the HemoCare web app (Phase 3).

Reads saved_models/benchmark_report.json, written by
train_models.py (Phase 2). Returns None when the report does not
exist yet, so the models page can show the "train first" message
instead of crashing.
"""
import json
import os

from app.ml_engine.benchmark import DEFAULT_REPORT_PATH


def load_benchmark_report(report_path=None):
    """Return the benchmark report dict, or None if not trained yet."""
    path = report_path or DEFAULT_REPORT_PATH
    if not os.path.exists(path):
        return None
    try:
        with open(path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except (ValueError, OSError):
        return None
