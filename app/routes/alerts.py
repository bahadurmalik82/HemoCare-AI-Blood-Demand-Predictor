"""Shortage and low-stock alerts page (Phase 4).

Everything here is scoped to the logged-in user's own hospital —
current_user.hospital_id is the only hospital id the server ever
uses, so one hospital can never see, generate or acknowledge
another hospital's alerts.
"""
from flask import (Blueprint, current_app, flash, redirect, render_template,
                   request, url_for)
from flask_login import current_user, login_required

from app.forms import CheckAlertsForm
from app.models import Alert
from app.services.alert_service import (
    acknowledge_alert, generate_alerts_for_hospital)

alerts_bp = Blueprint('alerts', __name__, url_prefix='/alerts')

FILTERS = ('all', 'unread', 'high')


@alerts_bp.route('/')
@login_required
def index():
    selected = request.args.get('filter', 'unread')
    if selected not in FILTERS:
        selected = 'unread'
    query = Alert.query.filter_by(hospital_id=current_user.hospital_id)
    if selected == 'unread':
        query = query.filter_by(is_read=False)
    elif selected == 'high':
        query = query.filter_by(risk_level='High')
    alerts = query.order_by(Alert.created_at.desc()).all()
    unread = Alert.query.filter_by(
        hospital_id=current_user.hospital_id, is_read=False).count()
    high = Alert.query.filter_by(
        hospital_id=current_user.hospital_id, risk_level='High').count()
    return render_template(
        'alerts.html',
        hospital=current_user.hospital,
        alerts=alerts,
        selected=selected,
        unread_count=unread,
        high_count=high,
        total_count=Alert.query.filter_by(
            hospital_id=current_user.hospital_id).count(),
        check_form=CheckAlertsForm(),
        ack_form=CheckAlertsForm(),
    )


@alerts_bp.route('/check', methods=['POST'])
@login_required
def check():
    form = CheckAlertsForm()
    if not form.validate_on_submit():
        flash('Could not check for alerts. Please try again.', 'error')
        return redirect(url_for('alerts.index'))
    try:
        created = generate_alerts_for_hospital(current_user.hospital_id)
    except FileNotFoundError:
        flash('The demand model is not trained yet. Run '
              'venv\\Scripts\\python train_models.py first.', 'error')
        return redirect(url_for('alerts.index'))
    except ValueError as exc:
        # A saved model file that cannot be read (for example one
        # pickled under a different scikit-learn version) must not
        # crash the page — say so plainly instead.
        current_app.logger.warning('Model file unreadable: %s', exc)
        flash('The demand model file needs rebuilding. Run '
              'venv\\Scripts\\python train_models.py first.', 'error')
        return redirect(url_for('alerts.index'))
    if created:
        flash(f'{len(created)} new alert'
              f'{"s" if len(created) != 1 else ""} found.', 'success')
    else:
        flash('No new alerts — nothing needs attention right now.', 'info')
    return redirect(url_for('alerts.index'))


@alerts_bp.route('/<int:alert_id>/acknowledge', methods=['POST'])
@login_required
def acknowledge(alert_id):
    form = CheckAlertsForm()
    if not form.validate_on_submit():
        flash('Could not acknowledge that alert. Please try again.', 'error')
        return redirect(url_for('alerts.index'))
    if acknowledge_alert(alert_id, current_user):
        flash('Alert acknowledged.', 'success')
    else:
        # Same message whether the alert does not exist or belongs to
        # another hospital — one hospital cannot probe the other's.
        flash('That alert was not found.', 'error')
    selected = request.args.get('filter', 'unread')
    if selected not in FILTERS:
        selected = 'unread'
    return redirect(url_for('alerts.index', filter=selected))
