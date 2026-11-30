"""Next-week prediction helpers for the HemoCare web app (Phase 3).

The model was trained on one row per hospital / blood group / day.
To predict the coming week for a hospital, we build one feature row
per blood group from the hospital's own recent history:

- Reference day: the day AFTER the latest demand record we have for
  that hospital and group (the seeded data ends 2025-12-30, so "today"
  on the wall clock would find no recent records — the latest record
  date is the honest reference point).
- day_of_week / month: from that reference day.
- dengue_season: September, October, November (same rule as the
  dataset generator).
- ramadan: the reference day inside one of the generator's Ramadan
  windows (11 Mar – 9 Apr 2024, 1 – 30 Mar 2025). This is an
  approximation carried forward from the seeded data: future Ramadan
  dates are not in the dataset, so a prediction for a date far beyond
  the data keeps the flag of the latest known day. The dashboard says
  so in a footnote.
- scheduled_surgeries: average of the last 7 days, rounded.
- accidents_7d: the most recent day's value (in the training data this
  column is the accident count for that day).
- demand_7d: units actually needed in the last 7 days for that
  hospital and group (the same definition as the training column:
  sum of units_needed over the 7 days before the reference day).
- current_stock: the hospital's live BloodStock row for the group.

Returns None for a group with no demand records at all, so the
dashboard can say "no recent data" instead of guessing.
"""
from datetime import timedelta

from app import db
from app.models import BLOOD_GROUPS, BloodStock, DemandRecord
from app.services.dataset_generator import DENGUE_MONTHS, RAMADAN_WINDOWS


def is_ramadan(day):
    """True if the date falls in one of the dataset's Ramadan windows."""
    return any(start <= day <= end for start, end in RAMADAN_WINDOWS)


def build_next_week_features(hospital_id, blood_group):
    """Build the feature dict for the day after the latest record.

    Returns None when the hospital has no demand records for the
    group at all.
    """
    latest = (DemandRecord.query
              .filter_by(hospital_id=hospital_id, blood_group=blood_group)
              .order_by(DemandRecord.date.desc()).first())
    if latest is None:
        return None
    reference = latest.date + timedelta(days=1)
    week_start = latest.date - timedelta(days=6)
    recent = (DemandRecord.query
              .filter(DemandRecord.hospital_id == hospital_id,
                      DemandRecord.blood_group == blood_group,
                      DemandRecord.date >= week_start,
                      DemandRecord.date <= latest.date)
              .all())
    demand_7d = sum(r.units_needed for r in recent)
    surgeries = (round(sum(r.scheduled_surgeries for r in recent) / len(recent))
                 if recent else 0)
    stock_row = BloodStock.query.filter_by(
        hospital_id=hospital_id, blood_group=blood_group).first()
    return {
        'hospital_id': int(hospital_id),
        'blood_group': blood_group,
        'day_of_week': reference.weekday(),
        'month': reference.month,
        'dengue_season': int(reference.month in DENGUE_MONTHS),
        'ramadan': int(is_ramadan(reference)),
        'scheduled_surgeries': int(surgeries),
        'accidents_7d': int(latest.accidents_7d),
        'demand_7d': int(demand_7d),
        'current_stock': int(stock_row.units) if stock_row else 0,
        'reference_date': reference,
    }


def predict_week_for_hospital(hospital_id):
    """Predict next week's demand band for all 8 blood groups.

    Returns a list of dicts (one per group with recent data), each
    with band, probabilities, confidence, shortage risk, expected
    units and the risk message. Raises FileNotFoundError if the
    trained model is missing — the caller turns that into the
    "train first" message instead of crashing.
    """
    from app.ml_engine.benchmark import predict_demand
    from app.ml_engine.shortage import shortage_risk

    predictions = []
    for group in BLOOD_GROUPS:
        features = build_next_week_features(hospital_id, group)
        if features is None:
            continue
        band, probabilities, confidence = predict_demand(features)
        risk, expected, message = shortage_risk(
            band, features['current_stock'], features['demand_7d'])
        predictions.append({
            'blood_group': group,
            'band': band,
            'probabilities': probabilities,
            'confidence': confidence,
            'risk': risk,
            'expected_units': expected,
            'message': message,
            'current_stock': features['current_stock'],
            'demand_7d': features['demand_7d'],
            'reference_date': features['reference_date'],
        })
    return predictions
