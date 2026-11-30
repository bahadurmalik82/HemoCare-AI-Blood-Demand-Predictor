"""Shortage-risk rule for HemoCare (Phase 2).

This is a deterministic, explainable rule — NOT a trained model. The
classifier predicts the demand band; this rule turns the band, the
stock on hand and the last 7 days' actual demand into a risk level a
blood bank officer can read and trust.

Expected weekly units come from the band midpoint (see
BAND_WEEKLY_EXPECTED in app/ml_engine/features.py): Low 0, Medium
10.5, High 48.0. The last 7 days' actual demand is used as a floor:
we expect at least what just happened, and at least what the band
implies. Then:
    expected > stock        -> High risk
    expected > 0.7 * stock  -> Medium risk
    otherwise               -> Low risk
"""
from app.ml_engine.features import BAND_WEEKLY_EXPECTED


def shortage_risk(predicted_band, current_stock, demand_7d):
    """Return (risk_level, expected_units, message).

    predicted_band is 'Low', 'Medium' or 'High'. current_stock and
    demand_7d are unit counts (both must be >= 0).
    """
    if predicted_band not in BAND_WEEKLY_EXPECTED:
        raise ValueError(
            f"Unknown demand band '{predicted_band}'. "
            "Expected one of: Low, Medium, High.")
    if current_stock < 0 or demand_7d < 0:
        raise ValueError('current_stock and demand_7d must not be negative.')
    expected = max(BAND_WEEKLY_EXPECTED[predicted_band], float(demand_7d))
    if expected > current_stock:
        risk = 'High'
        advice = 'arrange more units now — a donor drive or a transfer from another bank.'
    elif expected > 0.7 * current_stock:
        risk = 'Medium'
        advice = 'watch stock closely and line up donors for this group.'
    else:
        risk = 'Low'
        advice = 'stock looks sufficient for the coming week.'
    message = (
        f'{risk} shortage risk for this group: expected about {expected:.0f} units '
        f'needed next week ({predicted_band} demand band), with {int(current_stock)} '
        f'units in stock — {advice}'
    )
    return risk, float(expected), message
