"""Model benchmark page (Phase 3).

Shows the Phase 2 benchmark report — per-model metrics, the best
model, the confusion matrix, the band cutoffs and the hospital
clusters — plus the synthetic-data notice. If the model has not
been trained yet, the page says so instead of crashing.
"""
from flask import Blueprint, render_template
from flask_login import login_required

from app import db
from app.ml_engine.clustering import cluster_hospitals, hospital_features
from app.ml_engine.features import records_to_frame
from app.models import DemandRecord, Hospital
from app.services.model_report import load_benchmark_report

models_bp = Blueprint('models', __name__, url_prefix='/models')


def _clusters():
    """Hospital demand clusters, or None if the data cannot support
    one yet (for example a fresh test database with no records)."""
    try:
        records = DemandRecord.query.all()
        if len(records) < 3:
            return None, None
        frame = records_to_frame(records)
        stats = hospital_features(frame)
        labels, info = cluster_hospitals(stats, return_info=True)
        hospitals = {h.id: h for h in Hospital.query.all()}
        grouped = {}
        for hospital_id, label in labels.items():
            hospital = hospitals.get(hospital_id)
            if hospital is not None:
                grouped.setdefault(label, []).append(hospital)
        return grouped, info
    except Exception:
        return None, None


@models_bp.route('/')
@login_required
def index():
    report = load_benchmark_report()
    clusters, cluster_info = _clusters()
    return render_template('models.html', report=report,
                           clusters=clusters, cluster_info=cluster_info)
