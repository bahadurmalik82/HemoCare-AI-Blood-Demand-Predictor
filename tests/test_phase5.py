"""Phase 5 tests for HemoCare (redesign: security headers, graceful
model failure, sidebar).

Run from the project root with the project venv:

    venv/bin/python -m unittest discover -s tests

The fixture mirrors Phase 3: one hospital with 7 days of demand
records for every group, so the weekly prediction actually runs the
saved model. The corrupt-model tests point the model path at a
junk file (and clear the model cache) to prove the pages degrade
to a clean rebuild notice instead of a 500.
"""
import os
import re
import sys
import tempfile
import unittest
from datetime import date, timedelta

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

import app.ml_engine.benchmark as bench  # noqa: E402
import app.services.model_report as model_report  # noqa: E402
from app import create_app, db  # noqa: E402
from app.models import (BLOOD_GROUPS, BloodStock, DemandRecord,  # noqa: E402
                        Hospital, StaffUser)

CSRF_RE = re.compile(r'name="csrf_token" type="hidden" value="([^"]+)"')


def make_user(email, password, hospital_id, name='Test User'):
    user = StaffUser(name=name, email=email, hospital_id=hospital_id,
                     role='hospital')
    user.set_password(password)
    return user


class Phase5TestCase(unittest.TestCase):
    def setUp(self):
        self.app = create_app('testing')
        self.ctx = self.app.app_context()
        self.ctx.push()
        db.create_all()
        self.hospital = Hospital(name='Civil Hospital Sukkur', city='Sukkur',
                                 province='Sindh', type='public', beds=550)
        db.session.add(self.hospital)
        db.session.flush()
        for group in BLOOD_GROUPS:
            units = {'O+': 11, 'A+': 5, 'AB-': 1}.get(group, 10)
            db.session.add(BloodStock(hospital_id=self.hospital.id,
                                      blood_group=group, units=units))
        self.user = make_user('nurse1@sukkur.example.pk', 'password123',
                              self.hospital.id, name='Nurse One')
        db.session.add(self.user)
        start = date(2025, 12, 24)
        needed = [2, 1, 0, 3, 1, 2, 1]
        for group in BLOOD_GROUPS:
            for i, units in enumerate(needed):
                day = start + timedelta(days=i)
                db.session.add(DemandRecord(
                    hospital_id=self.hospital.id, blood_group=group,
                    date=day, units_needed=units,
                    units_supplied=units, day_of_week=day.weekday(),
                    month=day.month, dengue_season=False, ramadan=False,
                    scheduled_surgeries=4, accidents_7d=3,
                    demand_7d=sum(needed[:i + 1]), current_stock=10))
        db.session.commit()
        self.client = self.app.test_client()
        self._patched_model_path = None
        self._patched_report_path = None
        self.tmpdir = tempfile.mkdtemp()

    def tearDown(self):
        if self._patched_model_path is not None:
            bench.DEFAULT_MODEL_PATH = self._patched_model_path
        if self._patched_report_path is not None:
            model_report.DEFAULT_REPORT_PATH = self._patched_report_path
        bench._MODEL_CACHE.clear()
        db.session.remove()
        db.drop_all()
        self.ctx.pop()

    # Helpers ---------------------------------------------------------
    def csrf_token(self, url):
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200, url)
        match = CSRF_RE.search(response.get_data(as_text=True))
        self.assertIsNotNone(match, f'no CSRF token on {url}')
        return match.group(1)

    def login(self, email='nurse1@sukkur.example.pk', password='password123'):
        token = self.csrf_token('/auth/login')
        response = self.client.post('/auth/login', data={
            'email': email, 'password': password, 'csrf_token': token,
        }, follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        return response

    def _break_model(self):
        """Point the loader at a corrupt file, as if the .pkl came
        from a different scikit-learn version."""
        bad_path = os.path.join(self.tmpdir, 'corrupt.pkl')
        with open(bad_path, 'wb') as f:
            f.write(b'this is not a model file')
        self._patched_model_path = bench.DEFAULT_MODEL_PATH
        bench.DEFAULT_MODEL_PATH = bad_path
        bench._MODEL_CACHE.clear()

    def _remove_model(self):
        """Point the loader at a file that does not exist."""
        self._patched_model_path = bench.DEFAULT_MODEL_PATH
        bench.DEFAULT_MODEL_PATH = os.path.join(
            self.tmpdir, 'no-such-model.pkl')
        bench._MODEL_CACHE.clear()

    def _remove_report(self):
        self._patched_report_path = model_report.DEFAULT_REPORT_PATH
        model_report.DEFAULT_REPORT_PATH = os.path.join(
            self.tmpdir, 'no-such-report.json')

    # Security headers -------------------------------------------------
    def test_security_headers_on_public_page(self):
        response = self.client.get('/')
        headers = response.headers
        self.assertIn("default-src 'self'", headers['Content-Security-Policy'])
        self.assertIn("script-src 'self'", headers['Content-Security-Policy'])
        self.assertIn("style-src 'self'", headers['Content-Security-Policy'])
        self.assertIn("frame-ancestors 'none'",
                      headers['Content-Security-Policy'])
        self.assertEqual(headers['X-Content-Type-Options'], 'nosniff')
        self.assertEqual(headers['X-Frame-Options'], 'DENY')
        self.assertEqual(headers['Referrer-Policy'],
                         'strict-origin-when-cross-origin')
        self.assertIn('camera=()', headers['Permissions-Policy'])

    def test_security_headers_on_logged_in_page(self):
        self.login()
        response = self.client.get('/dashboard/')
        self.assertEqual(response.status_code, 200)
        self.assertIn("default-src 'self'",
                      response.headers['Content-Security-Policy'])
        self.assertEqual(response.headers['X-Frame-Options'], 'DENY')

    # Graceful model failure -------------------------------------------
    def test_corrupt_model_dashboard_shows_rebuild_notice(self):
        self.login()
        self._break_model()
        response = self.client.get('/dashboard/')
        self.assertEqual(response.status_code, 200)
        text = response.get_data(as_text=True)
        self.assertIn('Model file needs rebuilding', text)
        self.assertIn('train_models.py', text)
        self.assertNotIn('Traceback', text)
        self.assertIn('Current stock', text)  # non-model content renders

    def test_corrupt_model_predict_week_shows_rebuild_notice(self):
        self.login()
        self._break_model()
        response = self.client.get('/predict/week')
        self.assertEqual(response.status_code, 200)
        text = response.get_data(as_text=True)
        self.assertIn('Model file needs rebuilding', text)
        self.assertNotIn('Traceback', text)

    def test_corrupt_model_predict_post_shows_rebuild_notice(self):
        self.login()
        self._break_model()
        token = self.csrf_token('/predict/?group=O%2B')
        response = self.client.post('/predict/', data={
            'blood_group': 'O+', 'day_of_week': '2', 'month': '12',
            'scheduled_surgeries': '5', 'accidents_7d': '8',
            'demand_7d': '14', 'current_stock': '11',
            'csrf_token': token,
        }, follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        text = response.get_data(as_text=True)
        self.assertIn('Model file needs rebuilding', text)
        self.assertNotIn('Prediction for', text)
        self.assertNotIn('Traceback', text)

    def test_missing_model_dashboard_shows_train_notice(self):
        self.login()
        self._remove_model()
        response = self.client.get('/dashboard/')
        self.assertEqual(response.status_code, 200)
        text = response.get_data(as_text=True)
        self.assertIn('Model not trained yet', text)
        self.assertNotIn('Traceback', text)

    def test_missing_report_models_page_shows_train_notice(self):
        self.login()
        self._remove_report()
        response = self.client.get('/models/')
        self.assertEqual(response.status_code, 200)
        text = response.get_data(as_text=True)
        self.assertIn('Model not trained yet', text)
        self.assertNotIn('Traceback', text)

    def test_alerts_check_with_corrupt_model_flashes_rebuild(self):
        self.login()
        self._break_model()
        token = self.csrf_token('/alerts/')
        response = self.client.post('/alerts/check', data={
            'csrf_token': token}, follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        text = response.get_data(as_text=True)
        self.assertIn('needs rebuilding', text)
        self.assertNotIn('Traceback', text)

    # Sidebar ------------------------------------------------------------
    def test_sidebar_present_on_logged_in_pages(self):
        self.login()
        for url in ('/dashboard/', '/alerts/', '/predict/', '/stock/',
                    '/donors/', '/models/'):
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200, url)
            text = response.get_data(as_text=True)
            self.assertIn('class="sidebar"', text, url)
            self.assertIn('aria-current="page"', text, url)
            for item in ('Dashboard', 'Alerts', 'Predict', 'Stock',
                         'Donors', 'Models', 'Log out'):
                self.assertIn(item, text, f'{item} missing on {url}')
        # The dashboard run generated alerts, so the sidebar badge shows.
        text = self.client.get('/dashboard/').get_data(as_text=True)
        self.assertIn('nav-badge', text)

    def test_sidebar_absent_on_public_pages(self):
        for url in ('/', '/auth/login', '/auth/register'):
            text = self.client.get(url).get_data(as_text=True)
            self.assertNotIn('class="sidebar"', text, url)
            self.assertIn('site-header', text, url)

    # No inline scripts or styles (CSP stays strict) ----------------------
    def test_no_inline_script_or_style(self):
        text = self.client.get('/').get_data(as_text=True)
        self.assertNotIn('window.HEMOCARE_COMPAT', text)
        self.assertIn('id="compat-data"', text)
        self.login()
        token = self.csrf_token('/predict/?group=O%2B')
        response = self.client.post('/predict/', data={
            'blood_group': 'O+', 'day_of_week': '2', 'month': '12',
            'scheduled_surgeries': '5', 'accidents_7d': '8',
            'demand_7d': '14', 'current_stock': '11',
            'csrf_token': token,
        }, follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        self.assertNotIn('style="width', response.get_data(as_text=True))
        self.assertIn('data-width', response.get_data(as_text=True))

    # Hero numbers are static (Redesign v2) --------------------------------
    def test_hero_stats_are_static_final_values(self):
        # The fixture has 1 hospital in 1 city with 80 units needed
        # and 0 registered donors. The hero prints those final
        # values as plain text — no data-count, no count-up that a
        # screenshot could catch mid-flight at a wrong number.
        text = self.client.get('/').get_data(as_text=True)
        self.assertNotIn('data-count', text)
        self.assertIn('class="hero-stat-number">1<', text)
        self.assertIn('class="hero-stat-number">80<', text)
        self.assertIn('class="hero-stat-number">0<', text)
        self.assertEqual(text.count('hero-stat-number'), 4)

    # Cache-busting (Redesign v2) -------------------------------------------
    def test_static_assets_are_versioned(self):
        # ?v=2 on the CSS/JS links, so a browser that cached v1 can
        # never keep showing the old design after the v2 files land.
        text = self.client.get('/').get_data(as_text=True)
        self.assertIn('css/style.css?v=2', text)
        self.assertIn('js/main.js?v=2', text)

    def test_development_never_caches_static_files(self):
        from config import config_by_name
        self.assertEqual(
            config_by_name['development'].SEND_FILE_MAX_AGE_DEFAULT, 0)


if __name__ == '__main__':
    unittest.main()
