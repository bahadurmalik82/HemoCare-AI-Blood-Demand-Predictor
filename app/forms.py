"""Forms for HemoCare (Phase 3).

All forms are FlaskForm, so every POST carries a CSRF token.
No form ever trusts a hospital_id from the browser — the server
always uses current_user.hospital_id for hospital-scoped actions.
"""
from flask_wtf import FlaskForm
from wtforms import (BooleanField, DateField, HiddenField, IntegerField,
                     PasswordField, SelectField, StringField, SubmitField)
from wtforms.validators import (DataRequired, Email, EqualTo, Length,
                                NumberRange, Optional, ValidationError)

from app.models import BLOOD_GROUPS

WEEKDAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday',
            'Saturday', 'Sunday']
MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July',
          'August', 'September', 'October', 'November', 'December']


class RegisterForm(FlaskForm):
    name = StringField('Full name', validators=[
        DataRequired(), Length(min=2, max=200)])
    email = StringField('Work email', validators=[
        DataRequired(), Email(), Length(max=200)])
    hospital_id = SelectField('Your hospital', coerce=int, validators=[
        DataRequired()])
    password = PasswordField('Password', validators=[
        DataRequired(), Length(min=8, message='Password must be at least 8 characters.')])
    confirm_password = PasswordField('Confirm password', validators=[
        DataRequired(),
        EqualTo('password', message='Passwords do not match.')])
    submit = SubmitField('Create account')

    def validate_email(self, field):
        from app.models import StaffUser
        if StaffUser.query.filter_by(email=field.data.strip().lower()).first():
            raise ValidationError(
                'An account with this email already exists. Please log in instead.')


class LoginForm(FlaskForm):
    email = StringField('Email', validators=[DataRequired(), Email()])
    password = PasswordField('Password', validators=[DataRequired()])
    remember = BooleanField('Keep me logged in on this device')
    submit = SubmitField('Log in')


class PredictForm(FlaskForm):
    blood_group = SelectField('Blood group', choices=[
        (g, g) for g in BLOOD_GROUPS], validators=[DataRequired()])
    day_of_week = SelectField('Day of the week', coerce=int, choices=[
        (i, name) for i, name in enumerate(WEEKDAYS)], validators=[DataRequired()])
    month = SelectField('Month', coerce=int, choices=[
        (i + 1, name) for i, name in enumerate(MONTHS)], validators=[DataRequired()])
    dengue_season = BooleanField('Dengue season (September – November)')
    ramadan = BooleanField('Ramadan')
    scheduled_surgeries = IntegerField('Scheduled surgeries that day', validators=[
        DataRequired(), NumberRange(min=0, max=200)])
    accidents_7d = IntegerField('Accidents in the last 7 days', validators=[
        DataRequired(), NumberRange(min=0, max=500)])
    demand_7d = IntegerField('Units needed in the last 7 days', validators=[
        DataRequired(), NumberRange(min=0, max=2000)])
    current_stock = IntegerField('Units of this group in stock now', validators=[
        DataRequired(), NumberRange(min=0, max=5000)])
    submit = SubmitField('Predict demand')


class StockUpdateForm(FlaskForm):
    blood_group = HiddenField('Blood group', validators=[DataRequired()])
    units = IntegerField('Units in stock', validators=[
        DataRequired(), NumberRange(min=0, max=5000)])
    submit = SubmitField('Update stock')

    def validate_blood_group(self, field):
        if field.data not in BLOOD_GROUPS:
            raise ValidationError('Unknown blood group.')


class CheckAlertsForm(FlaskForm):
    """Empty form, used only for its CSRF token.

    The "Check for new alerts" button and each alert's Acknowledge
    button are plain POSTs; they carry no fields of their own, but
    they still need a CSRF token.
    """
    submit = SubmitField('Check for new alerts')


class DonorForm(FlaskForm):
    name = StringField('Full name', validators=[
        DataRequired(), Length(min=2, max=200)])
    blood_group = SelectField('Blood group', choices=[
        (g, g) for g in BLOOD_GROUPS], validators=[DataRequired()])
    city = StringField('City', validators=[
        DataRequired(), Length(min=2, max=100)])
    phone = StringField('Phone (optional)', validators=[Optional(), Length(max=30)])
    last_donation_date = DateField('Last donation date (optional)',
                                   format='%Y-%m-%d', validators=[Optional()])
    is_available = BooleanField('Available to donate now', default=True)
    submit = SubmitField('Add donor')
