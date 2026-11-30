"""Shortage and low-stock alerts (Phase 4).

Alerts are the persistent, workable form of what the dashboard already
shows as a one-off list: the weekly prediction and the live stock are
checked for every blood group, and a row is saved whenever a group
needs attention. Staff work through the list on the alerts page and
acknowledge each alert when it has been handled.

Rules, kept plain:
- An alert is created when the shortage risk for a group is High, or
  when the stock on hand is 2 units or fewer (a group can be nearly
  empty even when the predicted band is Low).
- Dedupe: an UNREAD alert for the same hospital, blood group and risk
  level created within the last 24 hours blocks a new one, so a
  dashboard refresh does not flood the list. Acknowledging an alert
  clears the block, and an alert older than 24 hours does too.
- Everything is scoped to one hospital. The service never touches
  another hospital's alerts.

Triggers: the dashboard calls generate_alerts_for_hospital() on load
(for the logged-in hospital only, reusing the predictions it already
computed), and the alerts page has a "Check for new alerts" button
that runs it on demand. Email alerts are not part of this phase —
no email is configured — and are noted as future work in the
changelog.
"""
from datetime import datetime, timedelta, timezone

from app import db
from app.models import Alert
from app.services.prediction import predict_week_for_hospital

LOW_STOCK_UNITS = 2
DEDUPE_HOURS = 24


def _naive_utc_now():
    """Current time as naive UTC, matching how created_at is stored."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _alert_text(prediction):
    """Title and message for one prediction that needs an alert.

    A High shortage risk uses the risk message from the shortage
    rule. A group that is only low on stock (risk below High) gets a
    plain stock message instead.
    """
    group = prediction['blood_group']
    if prediction['risk'] == 'High':
        return (f'High shortage risk — {group}', prediction['message'])
    stock = prediction['current_stock']
    unit_word = 'unit' if stock == 1 else 'units'
    return (
        f'Low stock — {group}',
        f'Only {stock} {unit_word} of {group} left in stock. '
        f'Expected about {prediction["expected_units"]:.0f} units needed '
        f'next week — arrange a top-up soon.',
    )


def generate_alerts_for_hospital(hospital_id, predictions=None):
    """Check one hospital's groups and save any new alerts.

    predictions may be a list already computed by the caller (the
    dashboard passes its own, so the model is not run twice); when
    it is None the weekly predictions are computed here. Returns the
    list of Alert rows that were newly created. Raises
    FileNotFoundError when the trained model is missing and the
    predictions have to be computed here — the caller turns that
    into the "train first" message.
    """
    if predictions is None:
        predictions = predict_week_for_hospital(hospital_id)
    cutoff = _naive_utc_now() - timedelta(hours=DEDUPE_HOURS)
    created = []
    for prediction in predictions:
        risk = prediction['risk']
        stock = prediction['current_stock']
        if risk != 'High' and stock > LOW_STOCK_UNITS:
            continue
        duplicate = (Alert.query
                     .filter_by(hospital_id=hospital_id,
                                blood_group=prediction['blood_group'],
                                risk_level=risk, is_read=False)
                     .filter(Alert.created_at >= cutoff)
                     .first())
        if duplicate is not None:
            continue
        title, message = _alert_text(prediction)
        alert = Alert(
            hospital_id=hospital_id,
            blood_group=prediction['blood_group'],
            risk_level=risk,
            title=title,
            message=message,
            expected_units=float(prediction['expected_units']),
            current_stock=int(stock),
        )
        db.session.add(alert)
        created.append(alert)
    if created:
        db.session.commit()
    return created


def unread_count(hospital_id):
    """How many unread alerts one hospital has (for the nav badge)."""
    return Alert.query.filter_by(hospital_id=hospital_id,
                                 is_read=False).count()


def acknowledge_alert(alert_id, user):
    """Mark one alert as read, but only for the user's own hospital.

    Returns True when the alert was acknowledged, False when the
    alert does not exist or belongs to another hospital — the caller
    shows the same "not found" message either way, so one hospital
    cannot probe another hospital's alerts.
    """
    alert = Alert.query.get(alert_id)
    if alert is None or alert.hospital_id != user.hospital_id:
        return False
    alert.is_read = True
    db.session.commit()
    return True
