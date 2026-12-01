"""Hospital dashboard (Phase 3).

Everything here is scoped to the logged-in user's own hospital —
current_user.hospital_id is the only hospital id the server ever
uses, so one hospital can never see another hospital's stock,
predictions or alerts.
"""
from flask import Blueprint, current_app, render_template
from flask_login import current_user, login_required

from app import db
from app.ml_engine.clustering import cluster_hospitals, hospital_features
from app.ml_engine.features import records_to_frame
from app.models import BloodStock, DemandRecord
from app.services.alert_service import generate_alerts_for_hospital
from app.services.prediction import predict_week_for_hospital

dashboard_bp = Blueprint('dashboard', __name__, url_prefix='/dashboard')


def _hospital_cluster(hospital_id):
    """The hospital's K-Means demand cluster, or None if the data
    cannot support one yet (for example a fresh test database)."""
    try:
        records = DemandRecord.query.all()
        if len(records) < 3:
            return None
        frame = records_to_frame(records)
        stats = hospital_features(frame)
        if hospital_id not in stats.index:
            return None
        labels = cluster_hospitals(stats)
        return labels.get(hospital_id)
    except Exception:
        return None


@dashboard_bp.route('/')
@login_required
def index():
    hospital = current_user.hospital
    stocks = (BloodStock.query
              .filter_by(hospital_id=hospital.id)
              .order_by(BloodStock.blood_group).all())
    stock_by_group = {s.blood_group: s for s in stocks}
    model_missing = False
    model_broken = False
    predictions = []
    try:
        predictions = predict_week_for_hospital(hospital.id)
    except FileNotFoundError:
        model_missing = True
    except ValueError as exc:
        # A saved model file that cannot be read (for example one
        # pickled under a different scikit-learn version) must not
        # crash the page — the template shows a rebuild notice and
        # the rest of the dashboard still renders.
        current_app.logger.warning('Model file unreadable: %s', exc)
        model_broken = True
    alerts = [p for p in predictions
              if p['risk'] == 'High' or p['current_stock'] <= 2]
    # Persist the alerts for the alerts page (Phase 4): reuse the
    # predictions just computed, so the model is not run twice.
    # A missing or unreadable model means there is nothing to
    # persist yet.
    if not model_missing and not model_broken:
        try:
            generate_alerts_for_hospital(
                hospital.id, predictions=predictions)
        except (FileNotFoundError, ValueError) as exc:
            current_app.logger.warning(
                'Could not generate alerts: %s', exc)
    # Groups with no recent demand data get no prediction at all.
    predicted_groups = {p['blood_group'] for p in predictions}
    missing_groups = [s.blood_group for s in stocks
                      if s.blood_group not in predicted_groups]
    cluster = _hospital_cluster(hospital.id)
    return render_template(
        'dashboard.html',
        hospital=hospital,
        stocks=stocks,
        stock_by_group=stock_by_group,
        predictions=predictions,
        alerts=alerts,
        missing_groups=missing_groups,
        model_missing=model_missing,
        model_broken=model_broken,
        cluster=cluster,
    )
