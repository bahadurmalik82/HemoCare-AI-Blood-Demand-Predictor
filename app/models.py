"""HemoCare data models (Phase 1).

Hospital, BloodStock, DemandRecord, Donor and StaffUser.
All demand numbers in the database are realistic SYNTHETIC data
(see app/services/dataset_generator.py) — no real hospital gave us data.
"""
from datetime import datetime, timezone

from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from app import db

BLOOD_GROUPS = ['A+', 'A-', 'B+', 'B-', 'AB+', 'AB-', 'O+', 'O-']
PROVINCES = ['Sindh', 'Balochistan']


class Hospital(db.Model):
    """A hospital that reports blood demand and holds blood stock."""
    __tablename__ = 'hospitals'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    city = db.Column(db.String(100), nullable=False)
    province = db.Column(db.String(50), nullable=False)
    type = db.Column(db.String(20), nullable=False, default='public')
    beds = db.Column(db.Integer, nullable=False, default=0)
    contact_email = db.Column(db.String(200))
    is_active = db.Column(db.Boolean, nullable=False, default=True)

    stocks = db.relationship('BloodStock', backref='hospital', lazy=True,
                             cascade='all, delete-orphan')
    demand_records = db.relationship('DemandRecord', backref='hospital', lazy=True,
                                     cascade='all, delete-orphan')

    def __repr__(self):
        return f'<Hospital {self.name} ({self.city})>'


class BloodStock(db.Model):
    """Current blood stock for one blood group at one hospital."""
    __tablename__ = 'blood_stock'

    id = db.Column(db.Integer, primary_key=True)
    hospital_id = db.Column(db.Integer, db.ForeignKey('hospitals.id'), nullable=False)
    blood_group = db.Column(db.String(3), nullable=False)
    units = db.Column(db.Integer, nullable=False, default=0)
    updated_at = db.Column(db.DateTime, nullable=False,
                           default=lambda: datetime.now(timezone.utc))

    __table_args__ = (
        db.UniqueConstraint('hospital_id', 'blood_group',
                            name='uq_stock_hospital_group'),
    )

    def __repr__(self):
        return f'<BloodStock {self.hospital_id} {self.blood_group}: {self.units}>'


class DemandRecord(db.Model):
    """One day of blood demand for one blood group at one hospital.

    units_needed is what the hospital needed that day; units_supplied is
    what it actually managed to give. Both are realistic SYNTHETIC values.
    """
    __tablename__ = 'demand_records'

    id = db.Column(db.Integer, primary_key=True)
    hospital_id = db.Column(db.Integer, db.ForeignKey('hospitals.id'), nullable=False)
    blood_group = db.Column(db.String(3), nullable=False)
    date = db.Column(db.Date, nullable=False)
    units_needed = db.Column(db.Integer, nullable=False, default=0)
    units_supplied = db.Column(db.Integer, nullable=False, default=0)
    day_of_week = db.Column(db.Integer, nullable=False)  # Monday=0 .. Sunday=6
    month = db.Column(db.Integer, nullable=False)
    dengue_season = db.Column(db.Boolean, nullable=False, default=False)
    ramadan = db.Column(db.Boolean, nullable=False, default=False)
    scheduled_surgeries = db.Column(db.Integer, nullable=False, default=0)
    accidents_7d = db.Column(db.Integer, nullable=False, default=0)
    demand_7d = db.Column(db.Integer, nullable=False, default=0)
    current_stock = db.Column(db.Integer, nullable=False, default=0)

    __table_args__ = (
        db.UniqueConstraint('hospital_id', 'blood_group', 'date',
                            name='uq_demand_hospital_group_date'),
    )

    def __repr__(self):
        return f'<DemandRecord {self.hospital_id} {self.blood_group} {self.date}: {self.units_needed}>'


class Donor(db.Model):
    """A sample blood donor. Phone numbers in the seed data are placeholders."""
    __tablename__ = 'donors'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    blood_group = db.Column(db.String(3), nullable=False)
    city = db.Column(db.String(100), nullable=False)
    phone = db.Column(db.String(30))
    last_donation_date = db.Column(db.Date)
    is_available = db.Column(db.Boolean, nullable=False, default=True)

    def __repr__(self):
        return f'<Donor {self.name} ({self.blood_group}, {self.city})>'


class Alert(db.Model):
    """A shortage or low-stock alert for one blood group at one hospital.

    Alerts are created by the alert service (Phase 4) from the weekly
    predictions and the live stock. They are a history staff can work
    through: each alert stays until somebody acknowledges it.
    created_at is stored as naive UTC so it round-trips cleanly
    through SQLite (aware datetimes come back naive from SQLite,
    which made the 24-hour dedupe comparison ambiguous).
    """
    __tablename__ = 'alerts'

    id = db.Column(db.Integer, primary_key=True)
    hospital_id = db.Column(db.Integer, db.ForeignKey('hospitals.id'), nullable=False)
    blood_group = db.Column(db.String(3), nullable=False)
    risk_level = db.Column(db.String(10), nullable=False)  # High / Medium / Low
    title = db.Column(db.String(200), nullable=False)
    message = db.Column(db.String(500), nullable=False)
    expected_units = db.Column(db.Float, nullable=True)
    current_stock = db.Column(db.Integer, nullable=True)
    is_read = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime, nullable=False,
                           default=lambda: datetime.now(timezone.utc).replace(tzinfo=None))

    hospital = db.relationship('Hospital', backref='alerts', lazy=True)

    def __repr__(self):
        return (f'<Alert {self.hospital_id} {self.blood_group} '
                f'{self.risk_level} read={self.is_read}>')


class StaffUser(db.Model, UserMixin):
    """A hospital staff member or an admin who logs into HemoCare."""
    __tablename__ = 'staff_users'

    id = db.Column(db.Integer, primary_key=True)
    hospital_id = db.Column(db.Integer, db.ForeignKey('hospitals.id'), nullable=True)
    name = db.Column(db.String(200), nullable=False)
    email = db.Column(db.String(200), nullable=False, unique=True)
    password_hash = db.Column(db.String(256), nullable=False)
    role = db.Column(db.String(20), nullable=False, default='hospital')
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    # Login lockout (Phase 3): after 5 failed attempts the account is
    # locked for 15 minutes. A successful login resets both fields.
    failed_logins = db.Column(db.Integer, nullable=False, default=0)
    locked_until = db.Column(db.DateTime, nullable=True)

    hospital = db.relationship('Hospital', backref='staff_users', lazy=True)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    def __repr__(self):
        return f'<StaffUser {self.email} ({self.role})>'
