"""Demand prediction pages (Phase 3).

GET /predict shows the form, pre-filled from the hospital's own
recent history for the selected group. POST runs the saved best
model and shows the band, the per-class probabilities and the
shortage risk. GET /predict/week predicts all 8 groups at once —
the same feature building the dashboard uses.
"""
from flask import Blueprint, current_app, render_template, request
from flask_login import current_user, login_required

from app.forms import PredictForm
from app.ml_engine.benchmark import predict_demand
from app.ml_engine.shortage import shortage_risk
from app.models import BLOOD_GROUPS, BloodStock
from app.services.prediction import (build_next_week_features,
                                     predict_week_for_hospital)

predict_bp = Blueprint('predict', __name__, url_prefix='/predict')


def _prefill_form(form, hospital_id, blood_group):
    """Pre-fill the form from the hospital's recent history, so the
    user only changes what they need to."""
    features = build_next_week_features(hospital_id, blood_group)
    if features is None:
        stock_row = BloodStock.query.filter_by(
            hospital_id=hospital_id, blood_group=blood_group).first()
        form.current_stock.data = stock_row.units if stock_row else 0
        return
    form.day_of_week.data = features['day_of_week']
    form.month.data = features['month']
    form.dengue_season.data = bool(features['dengue_season'])
    form.ramadan.data = bool(features['ramadan'])
    form.scheduled_surgeries.data = features['scheduled_surgeries']
    form.accidents_7d.data = features['accidents_7d']
    form.demand_7d.data = features['demand_7d']
    form.current_stock.data = features['current_stock']


@predict_bp.route('/', methods=['GET', 'POST'])
@login_required
def index():
    hospital = current_user.hospital
    group = request.args.get('group', 'O+')
    if group not in BLOOD_GROUPS:
        group = 'O+'
    form = PredictForm()
    result = None
    model_missing = False
    model_broken = False
    if form.validate_on_submit():
        features = {
            'hospital_id': hospital.id,
            'blood_group': form.blood_group.data,
            'day_of_week': form.day_of_week.data,
            'month': form.month.data,
            'dengue_season': int(bool(form.dengue_season.data)),
            'ramadan': int(bool(form.ramadan.data)),
            'scheduled_surgeries': form.scheduled_surgeries.data,
            'accidents_7d': form.accidents_7d.data,
            'demand_7d': form.demand_7d.data,
            'current_stock': form.current_stock.data,
        }
        try:
            band, probabilities, confidence = predict_demand(features)
            risk, expected, message = shortage_risk(
                band, features['current_stock'], features['demand_7d'])
            result = {
                'blood_group': features['blood_group'],
                'band': band,
                'probabilities': probabilities,
                'confidence': confidence,
                'risk': risk,
                'expected_units': expected,
                'message': message,
                'current_stock': features['current_stock'],
                'demand_7d': features['demand_7d'],
            }
        except FileNotFoundError:
            model_missing = True
        except ValueError as exc:
            # A saved model file that cannot be read (for example one
            # pickled under a different scikit-learn version) must
            # not crash the page — show the rebuild notice instead.
            current_app.logger.warning('Model file unreadable: %s', exc)
            model_broken = True
    elif not form.is_submitted():
        # First visit: pre-fill from the hospital's recent history.
        form.blood_group.data = group
        _prefill_form(form, hospital.id, group)
    return render_template('predict.html', form=form, result=result,
                           model_missing=model_missing,
                           model_broken=model_broken, hospital=hospital)


@predict_bp.route('/week')
@login_required
def week():
    hospital = current_user.hospital
    model_missing = False
    model_broken = False
    predictions = []
    try:
        predictions = predict_week_for_hospital(hospital.id)
    except FileNotFoundError:
        model_missing = True
    except ValueError as exc:
        current_app.logger.warning('Model file unreadable: %s', exc)
        model_broken = True
    return render_template('predict_week.html', hospital=hospital,
                           predictions=predictions,
                           model_missing=model_missing,
                           model_broken=model_broken)
