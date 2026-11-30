"""Hospital staff registration, login and logout (Phase 3).

Security notes, kept plain:
- Passwords are hashed with Werkzeug (bcrypt) — never stored plain.
- Login errors never say whether the email or the password was
  wrong, so an attacker cannot probe for real accounts.
- 5 failed attempts lock the account for 15 minutes; a successful
  login resets the counter. The lockout lives in the database, so it
  survives an app restart.
- Registration picks one of the 12 seeded hospitals. There is no
  public admin signup — role is always 'hospital'.
"""
from datetime import datetime, timedelta, timezone

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user

from app import db
from app.forms import LoginForm, RegisterForm
from app.models import Hospital, StaffUser

auth_bp = Blueprint('auth', __name__, url_prefix='/auth')

MAX_FAILED_LOGINS = 5
LOCKOUT_MINUTES = 15


def _hospital_choices():
    hospitals = Hospital.query.order_by(Hospital.name).all()
    return [(h.id, f'{h.name} — {h.city}') for h in hospitals]


@auth_bp.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard.index'))
    form = RegisterForm()
    form.hospital_id.choices = _hospital_choices()
    if form.validate_on_submit():
        user = StaffUser(
            name=form.name.data.strip(),
            email=form.email.data.strip().lower(),
            hospital_id=form.hospital_id.data,
            role='hospital',
        )
        user.set_password(form.password.data)
        db.session.add(user)
        db.session.commit()
        flash('Account created. Please log in with your email and password.',
              'success')
        return redirect(url_for('auth.login'))
    return render_template('auth/register.html', form=form)


@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard.index'))
    form = LoginForm()
    if form.validate_on_submit():
        email = form.email.data.strip().lower()
        user = StaffUser.query.filter_by(email=email).first()
        now = datetime.now(timezone.utc)
        if user is not None and user.locked_until is not None:
            locked_until = user.locked_until
            if locked_until.tzinfo is None:
                locked_until = locked_until.replace(tzinfo=timezone.utc)
            if locked_until > now:
                flash('Too many failed sign-in attempts. '
                      'Please try again in a few minutes.', 'error')
                return render_template('auth/login.html', form=form)
        if user is not None and user.is_active and user.check_password(form.password.data):
            user.failed_logins = 0
            user.locked_until = None
            db.session.commit()
            login_user(user, remember=form.remember.data)
            flash(f'Welcome back, {user.name}.', 'success')
            next_page = request.args.get('next')
            # Only allow relative paths inside this site — a value
            # starting with // would be an off-site redirect.
            if next_page and next_page.startswith('/') \
                    and not next_page.startswith('//'):
                return redirect(next_page)
            return redirect(url_for('dashboard.index'))
        if user is not None:
            user.failed_logins = (user.failed_logins or 0) + 1
            if user.failed_logins >= MAX_FAILED_LOGINS:
                user.locked_until = now + timedelta(minutes=LOCKOUT_MINUTES)
            db.session.commit()
        # Same message whether the email exists or not.
        flash('Email or password is incorrect. Please try again.', 'error')
    return render_template('auth/login.html', form=form)


@auth_bp.route('/logout')
@login_required
def logout():
    logout_user()
    flash('You have been logged out.', 'info')
    return redirect(url_for('landing.index'))
