"""Phase 3 tests for HemoCare (web app).

Run from the project root with the project venv:

    venv/bin/python -m unittest discover -s tests

The tests use a small in-memory database: two hospitals, two staff
users, a few donors and 7 days of demand records for hospital 1.
The real trained model (saved_models/best_demand_classifier.pkl)
is used for predictions, exactly as the live app uses it.
"""
import os
import re
import sys
import unittest
from datetime import date, timedelta

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app import create_app, db  # noqa: E402
from app.models import (BLOOD_GROUPS, BloodStock, DemandRecord, Donor,  # noqa: E402
                        Hospital, StaffUser)

CSRF_RE = re.compile(r'name="csrf_token" type="hidden" value="([^"]+)"')


def make_user(email, password, hospital_id, name='Test User'):
    user = StaffUser(name=name, email=email, hospital_id=hospital_id,
                     role='hospital')
    user.set_password(password)
    return user


class Phase3TestCase(unittest.TestCase):
    def setUp(self):
        self.app = create_app('testing')
        self.ctx = self.app.app_context()
        self.ctx.push()
        db.create_all()
        # Two hospitals, so scoping can be tested.
        self.hospital1 = Hospital(name='Civil Hospital Sukkur', city='Sukkur',
                                  province='Sindh', type='public', beds=550)
        self.hospital2 = Hospital(name='Civil Hospital Quetta', city='Quetta',
                                  province='Balochistan', type='public', beds=800)
        db.session.add_all([self.hospital1, self.hospital2])
        db.session.flush()
        # Stock: deliberately different numbers per hospital.
        for group in BLOOD_GROUPS:
            units1 = {'O+': 11, 'A+': 5, 'AB-': 1}.get(group, 10)
            units2 = {'O+': 77}.get(group, 20)
            db.session.add(BloodStock(hospital_id=self.hospital1.id,
                                      blood_group=group, units=units1))
            db.session.add(BloodStock(hospital_id=self.hospital2.id,
                                      blood_group=group, units=units2))
        self.user1 = make_user('nurse1@sukkur.example.pk', 'password123',
                               self.hospital1.id, name='Nurse One')
        self.user2 = make_user('nurse2@quetta.example.pk', 'password123',
                               self.hospital2.id, name='Nurse Two')
        db.session.add_all([self.user1, self.user2])
        # Donors: one universal donor, one unavailable donor.
        db.session.add_all([
            Donor(name='Universal Donor', blood_group='O-', city='Sukkur',
                  phone='+92 300 0000001', is_available=True),
            Donor(name='Karachi Donor', blood_group='A+', city='Karachi',
                  phone='+92 300 0000002', is_available=True),
            Donor(name='Busy Donor', blood_group='B+', city='Sukkur',
                  phone='+92 300 0000003', is_available=False),
        ])
        # 7 days of demand for hospital 1, every group, so the
        # dashboard and the week prediction have real recent data.
        start = date(2025, 12, 24)
        needed = [2, 1, 0, 3, 1, 2, 1]
        for group in BLOOD_GROUPS:
            for i, units in enumerate(needed):
                day = start + timedelta(days=i)
                db.session.add(DemandRecord(
                    hospital_id=self.hospital1.id, blood_group=group,
                    date=day, units_needed=units,
                    units_supplied=units, day_of_week=day.weekday(),
                    month=day.month, dengue_season=False, ramadan=False,
                    scheduled_surgeries=4, accidents_7d=3,
                    demand_7d=sum(needed[:i + 1]), current_stock=10))
        db.session.commit()
        self.client = self.app.test_client()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.ctx.pop()

    # Helpers ---------------------------------------------------------
    def csrf_token(self, url):
        """Fetch the CSRF token from the form on the given page."""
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

    # Landing page ----------------------------------------------------
    def test_landing_loads(self):
        response = self.client.get('/')
        self.assertEqual(response.status_code, 200)
        text = response.get_data(as_text=True)
        self.assertIn('HemoCare', text)
        self.assertIn('Who can give blood to whom?', text)
        self.assertIn('Civil Hospital Sukkur', text)
        self.assertIn('Civil Hospital Quetta', text)
        self.assertIn('synthetic', text.lower())

    # Access control --------------------------------------------------
    def test_anonymous_users_are_redirected_to_login(self):
        for url in ('/dashboard/', '/predict/', '/predict/week',
                    '/stock/', '/donors/', '/donors/add', '/models/'):
            response = self.client.get(url)
            self.assertEqual(response.status_code, 302, url)
            self.assertIn('/auth/login', response.headers['Location'], url)

    # Registration + login flow ---------------------------------------
    def test_register_login_dashboard_flow(self):
        token = self.csrf_token('/auth/register')
        response = self.client.post('/auth/register', data={
            'name': 'New Nurse',
            'email': 'newnurse@sukkur.example.pk',
            'hospital_id': str(self.hospital1.id),
            'password': 'password123',
            'confirm_password': 'password123',
            'csrf_token': token,
        }, follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn('Account created', response.get_data(as_text=True))
        response = self.login('newnurse@sukkur.example.pk')
        text = response.get_data(as_text=True)
        self.assertIn('Civil Hospital Sukkur', text)
        self.assertIn('Current stock', text)

    def test_register_validation(self):
        token = self.csrf_token('/auth/register')
        # Short password is refused.
        response = self.client.post('/auth/register', data={
            'name': 'Short Pass', 'email': 'short@example.pk',
            'hospital_id': str(self.hospital1.id),
            'password': 'short', 'confirm_password': 'short',
            'csrf_token': token,
        })
        self.assertIn('at least 8 characters', response.get_data(as_text=True))
        # A duplicate email is refused.
        response = self.client.post('/auth/register', data={
            'name': 'Copy Cat', 'email': 'nurse1@sukkur.example.pk',
            'hospital_id': str(self.hospital1.id),
            'password': 'password123', 'confirm_password': 'password123',
            'csrf_token': token,
        })
        self.assertIn('already exists', response.get_data(as_text=True))

    # Hospital scoping -------------------------------------------------
    def test_user_sees_only_own_hospital(self):
        self.login()
        text = self.client.get('/dashboard/').get_data(as_text=True)
        self.assertIn('Civil Hospital Sukkur', text)
        self.assertNotIn('Civil Hospital Quetta', text)
        self.assertIn('11 units', text)      # hospital 1 O+ stock
        self.assertNotIn('77 units', text)   # hospital 2 O+ stock
        text = self.client.get('/stock/').get_data(as_text=True)
        self.assertIn('11 units', text)
        self.assertNotIn('77 units', text)

    def test_stock_update_touches_only_own_hospital(self):
        self.login()
        token = self.csrf_token('/stock/')
        response = self.client.post('/stock/update', data={
            'blood_group': 'O+', 'units': '30', 'csrf_token': token,
        }, follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn('Stock for O+ updated to 30 units',
                      response.get_data(as_text=True))
        stock1 = BloodStock.query.filter_by(
            hospital_id=self.hospital1.id, blood_group='O+').first()
        stock2 = BloodStock.query.filter_by(
            hospital_id=self.hospital2.id, blood_group='O+').first()
        self.assertEqual(stock1.units, 30)
        self.assertEqual(stock2.units, 77)

    # CSRF --------------------------------------------------------------
    def test_csrf_token_present_and_required(self):
        self.assertIsNotNone(CSRF_RE.search(
            self.client.get('/auth/login').get_data(as_text=True)))
        # POST without a token is rejected with 400.
        response = self.client.post('/auth/login', data={
            'email': 'nurse1@sukkur.example.pk', 'password': 'password123',
        })
        self.assertEqual(response.status_code, 400)
        self.login()
        self.assertIsNotNone(CSRF_RE.search(
            self.client.get('/predict/').get_data(as_text=True)))
        response = self.client.post('/predict/', data={
            'blood_group': 'O+', 'day_of_week': '2', 'month': '12',
            'scheduled_surgeries': '5', 'accidents_7d': '8',
            'demand_7d': '14', 'current_stock': '11',
        })
        self.assertEqual(response.status_code, 400)

    # Predict ------------------------------------------------------------
    def test_predict_post_returns_band_and_risk(self):
        self.login()
        token = self.csrf_token('/predict/?group=O%2B')
        response = self.client.post('/predict/', data={
            'blood_group': 'O+', 'day_of_week': '2', 'month': '12',
            'scheduled_surgeries': '5', 'accidents_7d': '8',
            'demand_7d': '14', 'current_stock': '11',
            'csrf_token': token,
        })
        self.assertEqual(response.status_code, 200)
        text = response.get_data(as_text=True)
        self.assertIn('Prediction for O+', text)
        self.assertTrue(any(band in text for band in ('Low', 'Medium', 'High')))
        self.assertIn('Shortage risk', text)
        self.assertIn('How sure is the model?', text)

    def test_predict_week(self):
        self.login()
        response = self.client.get('/predict/week')
        self.assertEqual(response.status_code, 200)
        text = response.get_data(as_text=True)
        for group in BLOOD_GROUPS:
            self.assertIn(group, text)
        self.assertTrue(any(band in text for band in ('Low', 'Medium', 'High')))

    # Donors --------------------------------------------------------------
    def test_donors_add_and_compatible(self):
        self.login()
        token = self.csrf_token('/donors/add')
        response = self.client.post('/donors/add', data={
            'name': 'New Donor', 'blood_group': 'AB-', 'city': 'Sukkur',
            'phone': '+92 300 0000009', 'is_available': 'y',
            'csrf_token': token,
        }, follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn('New Donor', response.get_data(as_text=True))
        # AB+ can receive from everyone: the available O- and A+
        # donors show up, the unavailable B+ donor does not.
        text = self.client.get('/donors/compatible?group=AB%2B') \
            .get_data(as_text=True)
        self.assertIn('Universal Donor', text)
        self.assertIn('Karachi Donor', text)
        self.assertNotIn('Busy Donor', text)

    def test_donors_filter_by_group(self):
        self.login()
        text = self.client.get('/donors/?group=O-').get_data(as_text=True)
        self.assertIn('Universal Donor', text)
        self.assertNotIn('Karachi Donor', text)

    # Models page ----------------------------------------------------------
    def test_models_page_renders_report(self):
        self.login()
        response = self.client.get('/models/')
        self.assertEqual(response.status_code, 200)
        text = response.get_data(as_text=True)
        self.assertIn('Logistic Regression', text)
        self.assertIn('0.724', text)
        self.assertIn('Confusion matrix', text)
        self.assertIn('Hospital demand groups', text)

    # Login lockout ---------------------------------------------------------
    def test_login_lockout_after_five_failures(self):
        token = self.csrf_token('/auth/login')
        for _ in range(5):
            response = self.client.post('/auth/login', data={
                'email': 'nurse1@sukkur.example.pk', 'password': 'wrongpass',
                'csrf_token': token,
            })
            self.assertIn('incorrect', response.get_data(as_text=True))
        # Even the right password is refused while locked.
        response = self.client.post('/auth/login', data={
            'email': 'nurse1@sukkur.example.pk', 'password': 'password123',
            'csrf_token': token,
        })
        self.assertIn('Too many failed', response.get_data(as_text=True))
        # Clearing the lock (as an admin would) lets the user in again.
        user = StaffUser.query.filter_by(email='nurse1@sukkur.example.pk').first()
        user.locked_until = None
        user.failed_logins = 0
        db.session.commit()
        response = self.login()
        self.assertIn('Civil Hospital Sukkur', response.get_data(as_text=True))

    # Errors ------------------------------------------------------------------
    def test_404_page(self):
        response = self.client.get('/no-such-page')
        self.assertEqual(response.status_code, 404)
        self.assertIn('Page not found', response.get_data(as_text=True))


if __name__ == '__main__':
    unittest.main()
