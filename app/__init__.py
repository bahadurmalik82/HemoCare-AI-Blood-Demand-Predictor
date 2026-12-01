"""HemoCare application factory.

Phase 1: app factory, data models and the dataset generator.
Phase 2: ML engine (benchmark, clustering, shortage rule).
Phase 3: web routes (landing, auth, dashboard, predict, stock,
donors, models), CSRF protection, login lockout migration and
friendly error pages.
Redesign (Dec 2026): security headers on every response, and the
model-missing / model-broken paths in the routes below show a clean
in-app notice instead of a 500.
"""
import os

from flask import Flask, render_template
from flask_login import LoginManager
from flask_sqlalchemy import SQLAlchemy
from flask_wtf.csrf import CSRFProtect

from config import config_by_name

db = SQLAlchemy()
login_manager = LoginManager()
login_manager.login_view = 'auth.login'
login_manager.login_message = 'Please log in to continue.'
login_manager.login_message_category = 'info'
csrf = CSRFProtect()


@login_manager.user_loader
def load_user(user_id):
    from app.models import StaffUser
    return StaffUser.query.get(int(user_id))


def _ensure_staff_lockout_columns(app):
    """Add the Phase 3 login-lockout columns to staff_users if the
    database was created by Phase 1 (which did not have them).

    Only runs for SQLite, and only when the table already exists.
    A fresh database (tests, or a re-seed) gets the columns from
    db.create_all() instead. The seeded demand data is never touched.
    """
    uri = app.config.get('SQLALCHEMY_DATABASE_URI', '')
    if not uri.startswith('sqlite:'):
        return
    with app.app_context():
        from sqlalchemy import text
        columns = {row[1] for row in
                   db.session.execute(text('PRAGMA table_info(staff_users)'))}
        if not columns:
            return  # table does not exist yet; create_all() will add it
        changed = False
        if 'failed_logins' not in columns:
            db.session.execute(text(
                'ALTER TABLE staff_users '
                'ADD COLUMN failed_logins INTEGER NOT NULL DEFAULT 0'))
            changed = True
        if 'locked_until' not in columns:
            db.session.execute(text(
                'ALTER TABLE staff_users ADD COLUMN locked_until DATETIME'))
            changed = True
        if changed:
            db.session.commit()


def create_app(config_name=None):
    """Create and configure the Flask app."""
    config_name = config_name or os.environ.get('HEMOCARE_CONFIG', 'development')
    if config_name == 'production':
        key = os.environ.get('SECRET_KEY', '')
        if not key or key == 'dev-only-change-me':
            raise RuntimeError('Production needs a real SECRET_KEY in the environment.')
    app = Flask(__name__)
    app.config.from_object(config_by_name[config_name])
    db.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)
    db_uri = app.config.get('SQLALCHEMY_DATABASE_URI', '')
    if db_uri.startswith('sqlite:///'):
        folder = os.path.dirname(os.path.abspath(db_uri[len('sqlite:///'):]))
        os.makedirs(folder, exist_ok=True)
    _ensure_staff_lockout_columns(app)
    # Import the models BEFORE create_all() below: the blueprints
    # (which import the models) are only registered afterwards, so
    # without this a fresh database would get no tables at all.
    # (A plain "import app.models" would rebind the local name
    # "app" to the package — use the from-import form instead.)
    from app import models  # noqa: F401
    # Create any missing tables on startup (a fresh install has no
    # database yet — the app must still boot and show the landing
    # page). create_all() never touches existing tables or data.
    with app.app_context():
        db.create_all()

    from app.routes import (alerts_bp, auth_bp, dashboard_bp, donors_bp,
                            landing_bp, models_bp, predict_bp, stock_bp)
    app.register_blueprint(landing_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(predict_bp)
    app.register_blueprint(stock_bp)
    app.register_blueprint(donors_bp)
    app.register_blueprint(models_bp)
    app.register_blueprint(alerts_bp)

    @app.context_processor
    def inject_unread_alert_count():
        """Unread-alert count for the nav badge (Phase 4).

        Anonymous visitors get 0. The query is wrapped so a problem
        with the alerts table can never break a page render (an error
        page must still render).
        """
        from flask_login import current_user
        count = 0
        try:
            if current_user.is_authenticated and current_user.hospital_id:
                from app.services.alert_service import unread_count
                count = unread_count(current_user.hospital_id)
        except Exception:
            count = 0
        return {'unread_alert_count': count}

    @app.after_request
    def set_security_headers(response):
        """Security headers on every response (Redesign, Dec 2026).

        The site is fully self-contained — no CDN, no external fonts,
        no inline scripts or styles — so the Content-Security-Policy
        can stay strict: everything must come from this same origin.
        Sessions stay HttpOnly + SameSite=Lax (see config.py); the
        Secure cookie flag is production-only, because local use runs
        over plain http://127.0.0.1.
        """
        response.headers['Content-Security-Policy'] = (
            "default-src 'self'; "
            "script-src 'self'; "
            "style-src 'self'; "
            "img-src 'self' data:; "
            "font-src 'self'; "
            "object-src 'none'; "
            "base-uri 'self'; "
            "form-action 'self'; "
            "frame-ancestors 'none'"
        )
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['X-Frame-Options'] = 'DENY'
        response.headers['Referrer-Policy'] = 'strict-origin-when-cross-origin'
        response.headers['Permissions-Policy'] = (
            'camera=(), microphone=(), geolocation=()'
        )
        return response

    @app.errorhandler(400)
    def bad_request(error):
        return render_template('errors/400.html'), 400

    @app.errorhandler(404)
    def page_not_found(error):
        return render_template('errors/404.html'), 404

    @app.errorhandler(500)
    def server_error(error):
        return render_template('errors/500.html'), 500

    return app
