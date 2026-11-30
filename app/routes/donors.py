"""Donor pages (Phase 3).

Donors are shared across hospitals — a donor in Sukkur can help any
hospital — so the list is global. Filters narrow it by blood group
and city, and /donors/compatible lists the donors who can give red
cells to one needed group.
"""
from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import login_required

from app import db
from app.forms import DonorForm
from app.models import BLOOD_GROUPS, Donor
from app.services.compatibility import can_donate

donors_bp = Blueprint('donors', __name__, url_prefix='/donors')


@donors_bp.route('/')
@login_required
def index():
    group = request.args.get('group', '')
    city = request.args.get('city', '')
    query = Donor.query
    if group in BLOOD_GROUPS:
        query = query.filter_by(blood_group=group)
    else:
        group = ''
    if city:
        query = query.filter_by(city=city)
    donors = query.order_by(Donor.city, Donor.name).all()
    cities = sorted({d.city for d in Donor.query.all()})
    return render_template('donors.html', donors=donors,
                           blood_groups=BLOOD_GROUPS, cities=cities,
                           selected_group=group, selected_city=city)


@donors_bp.route('/compatible')
@login_required
def compatible():
    group = request.args.get('group', '')
    if group not in BLOOD_GROUPS:
        flash('Please choose a blood group first.', 'error')
        return redirect(url_for('donors.index'))
    donors = [d for d in Donor.query.filter_by(is_available=True)
              .order_by(Donor.city, Donor.name).all()
              if can_donate(d.blood_group, group)]
    return render_template('donors.html', donors=donors,
                           blood_groups=BLOOD_GROUPS,
                           cities=sorted({d.city for d in Donor.query.all()}),
                           selected_group=group, selected_city='',
                           compatible_for=group)


@donors_bp.route('/add', methods=['GET', 'POST'])
@login_required
def add():
    form = DonorForm()
    if form.validate_on_submit():
        donor = Donor(
            name=form.name.data.strip(),
            blood_group=form.blood_group.data,
            city=form.city.data.strip(),
            phone=form.phone.data.strip() if form.phone.data else None,
            last_donation_date=form.last_donation_date.data,
            is_available=form.is_available.data,
        )
        db.session.add(donor)
        db.session.commit()
        flash(f'Donor {donor.name} ({donor.blood_group}) added.', 'success')
        return redirect(url_for('donors.index'))
    return render_template('donors_add.html', form=form)
