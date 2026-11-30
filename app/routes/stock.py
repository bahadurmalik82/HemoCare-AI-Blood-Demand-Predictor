"""Blood stock pages (Phase 3).

GET /stock lists the logged-in hospital's own stock. POST
/stock/update changes one group's units. The hospital id always
comes from the logged-in user — never from the form — so a hospital
cannot touch another hospital's stock, even by editing the request.
"""
from datetime import datetime, timezone

from flask import Blueprint, flash, redirect, render_template, url_for
from flask_login import current_user, login_required

from app import db
from app.forms import StockUpdateForm
from app.models import BLOOD_GROUPS, BloodStock

stock_bp = Blueprint('stock', __name__, url_prefix='/stock')


@stock_bp.route('/')
@login_required
def index():
    stocks = (BloodStock.query
              .filter_by(hospital_id=current_user.hospital_id)
              .order_by(BloodStock.blood_group).all())
    forms = {}
    for stock in stocks:
        form = StockUpdateForm()
        form.blood_group.data = stock.blood_group
        form.units.data = stock.units
        forms[stock.blood_group] = form
    # Any group with no stock row yet gets an empty form too.
    existing = {s.blood_group for s in stocks}
    for group in BLOOD_GROUPS:
        if group not in existing:
            form = StockUpdateForm()
            form.blood_group.data = group
            form.units.data = 0
            forms[group] = form
    return render_template('stock.html', hospital=current_user.hospital,
                           stocks=stocks, forms=forms,
                           blood_groups=BLOOD_GROUPS)


@stock_bp.route('/update', methods=['POST'])
@login_required
def update():
    form = StockUpdateForm()
    if not form.validate_on_submit():
        for field, errors in form.errors.items():
            for error in errors:
                flash(f'{field}: {error}', 'error')
        return redirect(url_for('stock.index'))
    group = form.blood_group.data
    units = form.units.data
    stock = (BloodStock.query
             .filter_by(hospital_id=current_user.hospital_id,
                        blood_group=group).first())
    if stock is None:
        stock = BloodStock(hospital_id=current_user.hospital_id,
                           blood_group=group, units=units)
        db.session.add(stock)
    else:
        stock.units = units
    stock.updated_at = datetime.now(timezone.utc)
    db.session.commit()
    flash(f'Stock for {group} updated to {units} units.', 'success')
    return redirect(url_for('stock.index'))
