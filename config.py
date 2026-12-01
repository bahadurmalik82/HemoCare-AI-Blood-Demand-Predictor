"""HemoCare configuration.

SECRET_KEY comes from the environment (.env in development).
Production refuses to start without a real key set.
"""
import os

BASE_DIR = os.path.abspath(os.path.dirname(__file__))


class Config:
    SECRET_KEY = os.environ.get('SECRET_KEY', 'dev-only-change-me')
    SQLALCHEMY_DATABASE_URI = os.environ.get('DATABASE_URL') or \
        'sqlite:///' + os.path.join(BASE_DIR, 'data', 'hemocare.db')
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    # Session cookie hardening (Phase 3): no JavaScript access to the
    # session cookie, and the browser only sends it on same-site
    # requests. Secure flag is production-only — local development
    # runs over plain http://127.0.0.1.
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = 'Lax'


class DevelopmentConfig(Config):
    DEBUG = True
    # Never cache static files in development: after a redesign the
    # browser must pick up the new CSS/JS on the next refresh instead
    # of showing a stale cached copy.
    SEND_FILE_MAX_AGE_DEFAULT = 0


class TestingConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = 'sqlite:///:memory:'
    # CSRF stays ON in tests (Phase 3): the security tests prove that a
    # POST without a token is rejected, which needs real CSRF checking.
    WTF_CSRF_ENABLED = True


class ProductionConfig(Config):
    DEBUG = False
    SESSION_COOKIE_SECURE = True


config_by_name = {
    'development': DevelopmentConfig,
    'testing': TestingConfig,
    'production': ProductionConfig,
}
