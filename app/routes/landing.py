"""Public landing page (Phase 3).

No login needed: the hero, the problem in plain numbers, how the
system works, the blood compatibility checker and the hospitals
covered. All numbers shown are computed from the seeded database
(realistic SYNTHETIC data — the page says so).
"""
from flask import Blueprint, render_template
from sqlalchemy import func

from app import db
from app.models import BLOOD_GROUPS, DemandRecord, Donor, Hospital
from app.services.compatibility import DONOR_TO_RECIPIENTS, compatible_donors

landing_bp = Blueprint('landing', __name__)


@landing_bp.route('/')
def index():
    total_needed = db.session.query(
        func.coalesce(func.sum(DemandRecord.units_needed), 0)).scalar()
    total_supplied = db.session.query(
        func.coalesce(func.sum(DemandRecord.units_supplied), 0)).scalar()
    hospitals = Hospital.query.order_by(Hospital.province, Hospital.city,
                                        Hospital.name).all()
    cities = sorted({h.city for h in hospitals})
    stats = {
        'hospitals': len(hospitals),
        'cities': len(cities),
        'donors': Donor.query.count(),
        'total_needed': int(total_needed),
        'total_supplied': int(total_supplied),
        'shortfall': int(total_needed) - int(total_supplied),
    }
    # Full compatibility table for the page (donor rows, recipient columns).
    compat_table = {group: [g in DONOR_TO_RECIPIENTS[group] for g in BLOOD_GROUPS]
                    for group in BLOOD_GROUPS}
    return render_template(
        'landing.html',
        stats=stats,
        hospitals=hospitals,
        cities=cities,
        blood_groups=BLOOD_GROUPS,
        compat_table=compat_table,
        compat_map=DONOR_TO_RECIPIENTS,
        compatible_donors=compatible_donors,
    )
