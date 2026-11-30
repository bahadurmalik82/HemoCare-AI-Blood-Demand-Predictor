"""Routes package.

Phase 3 blueprints: landing (public), auth (register/login/logout),
dashboard, predict, stock, donors and models (benchmark report).
Phase 4 adds alerts (shortage and low-stock alert history).
Each blueprint lives in its own module; this package only re-exports
them for the app factory.
"""
from app.routes.alerts import alerts_bp
from app.routes.auth import auth_bp
from app.routes.dashboard import dashboard_bp
from app.routes.donors import donors_bp
from app.routes.landing import landing_bp
from app.routes.ml_models import models_bp
from app.routes.predict import predict_bp
from app.routes.stock import stock_bp

__all__ = ['landing_bp', 'auth_bp', 'dashboard_bp', 'predict_bp',
           'stock_bp', 'donors_bp', 'models_bp', 'alerts_bp']
