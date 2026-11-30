"""Phase 4 tests for HemoCare (alerts + polish).

Run from the project root with the project venv:

    venv/bin/python -m unittest discover -s tests

The tests use a small in-memory database: two hospitals, two staff
users, and 7 days of demand records for hospital 1. The real trained
model (saved_models/best_demand_classifier.pkl) is used for the
integration checks, exactly as the live app uses it. The service
rules (generation, dedupe) are also tested with fabricated
predictions, so they do not depend on what the model happens to
predict for a given group.
"""
import os
import re
import sys
import unittest
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app import create_app, db  # noqa: E402
from app.models import (BLOOD_GROUPS, Alert, BloodStock, DemandRecord,  # noqa: E402
                        Donor, Hospital, StaffUser)
from app.services.alert_service import (acknowledge_alert,  # noqa: E402
                                        generate_alerts_for_hospital,
                                        unread_count)

CSRF_RE = re.compile(r'name="csrf_token" type="hidden" value="([^"]+)"')


def make_user(email, password, hospital_id, name='Test User'):
    user = StaffUser(name=name, email=email, hospital_id=hospital_id,
                     role='hospital')
    user.set_password(password)
    return user


def fake_predictions():
    """Predictions with fixed risk levels, so the service rules can
    be tested without depending on the trained model.

    O+ is High risk with 1 unit in stock; B+ is Low risk but also
    down to 1 unit (low stock alone must raise an alert); A+ is Low
    risk with 30 units (no alert); AB+ is Medium risk with 30 units
    (no alert — Medium alone is not enough).
    """
    return [
        {'blood_group': 'O+', 'band': 'High', 'risk': 'High',
         'expected_units': 48.0,
         'message': 'High shortage risk for this group.',
         'current_stock': 1, 'demand_7d': 20},
        {'blood_group': 'B+', 'band': 'Low', 'risk': 'Low',
         'expected_units': 0.0,
         'message': 'Low shortage risk for this group.',
         'current_stock': 1, 'demand_7d': 0},
        {'blood_group': 'A+', 'band': 'Low', 'risk': 'Low',
         'expected_units': 0.0,
         'message': 'Low shortage risk for this group.',
         'current_stock': 30, 'demand_7d': 0},
        {'blood_group': 'AB+', 'band': 'Medium', 'risk': 'Medium',
         'expected_units': 10.5,
         'message': 'Medium shortage risk for this group.',
         'current_stock': 30, 'demand_7d': 8},
    ]


class LabelAuditParser(HTMLParser):
    """Collects form controls and checks each has an accessible name:
    a <label for="...">, a wrapping <label>, or an aria-label /
    aria-labelledby. Hidden inputs and submit buttons are skipped —
    they need no label.
    """
    def __init__(self):
        super().__init__()
        self.label_fors = set()
        self.label_depth = 0
        self.inputs = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'label':
            self.label_depth += 1
            if attrs.get('for'):
                self.label_fors.add(attrs['for'])
        if tag in ('input', 'select', 'textarea'):
            kind = attrs.get('type', 'text') if tag == 'input' else tag
            if kind in ('hidden', 'submit', 'button'):
                return
            self.inputs.append({
                'tag': tag, 'id': attrs.get('id'),
                'name': attrs.get('name'),
                'aria': bool(attrs.get('aria-label')
                            or attrs.get('aria-labelledby')),
                'inside_label': self.label_depth > 0,
            })

    def handle_endtag(self, tag):
        if tag == 'label' and self.label_depth > 0:
            self.label_depth -= 1

    def unlabeled(self):
        """Inputs with no accessible name at all."""
        return [i for i in self.inputs
                if not i['aria'] and not i['inside_label']
                and not (i['id'] and i['id'] in self.label_fors)]


class Phase4TestCase(unittest.TestCase):
    def setUp(self):
        self.app = create_app('testing')
        self.ctx = self.app.app_context()
        self.ctx.push()
        db.create_all()
        self.hospital1 = Hospital(name='Civil Hospital Sukkur', city='Sukkur',
                                  province='Sindh', type='public', beds=550)
        self.hospital2 = Hospital(name='Civil Hospital Quetta', city='Quetta',
                                  province='Balochistan', type='public', beds=800)
        db.session.add_all([self.hospital1, self.hospital2])
        db.session.flush()
        # Stock: hospital 1 is short on O+ (1 unit) and B+ (1 unit)
        # and comfortable everywhere else (60 units — above the
        # highest expected weekly demand of 48, so no alert can fire
        # for those groups whatever the model predicts).
        # Hospital 2 is comfortable everywhere.
        for group in BLOOD_GROUPS:
            units1 = {'O+': 1, 'B+': 1}.get(group, 60)
            db.session.add(BloodStock(hospital_id=self.hospital1.id,
                                      blood_group=group, units=units1))
            db.session.add(BloodStock(hospital_id=self.hospital2.id,
                                      blood_group=group, units=20))
        self.user1 = make_user('nurse1@sukkur.example.pk', 'password123',
                               self.hospital1.id, name='Nurse One')
        self.user2 = make_user('nurse2@quetta.example.pk', 'password123',
                               self.hospital2.id, name='Nurse Two')
        db.session.add_all([self.user1, self.user2])
        # 7 days of demand for hospital 1, every group. B+ had no
        # demand at all that week (all zeros) — it is the low-stock,
        # low-risk case. Hospital 2 has no demand records.
        start = date(2025, 12, 24)
        needed = [2, 1, 0, 3, 1, 2, 1]
        for group in BLOOD_GROUPS:
            daily = [0] * 7 if group == 'B+' else needed
            for i, units in enumerate(daily):
                day = start + timedelta(days=i)
                db.session.add(DemandRecord(
                    hospital_id=self.hospital1.id, blood_group=group,
                    date=day, units_needed=units,
                    units_supplied=units, day_of_week=day.weekday(),
                    month=day.month, dengue_season=False, ramadan=False,
                    scheduled_surgeries=4 if units else 0, accidents_7d=3,
                    demand_7d=sum(daily[:i + 1]), current_stock=10))
        db.session.commit()
        self.client = self.app.test_client()

    def tearDown(self):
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

    # Alert generation (service, fabricated predictions) --------------
    def test_generation_creates_high_and_low_stock_alerts_only(self):
        created = generate_alerts_for_hospital(
            self.hospital1.id, predictions=fake_predictions())
        groups = {a.blood_group for a in created}
        self.assertEqual(groups, {'O+', 'B+'})
        by_group = {a.blood_group: a for a in created}
        # High risk keeps the shortage message; low stock alone gets
        # a plain stock message.
        self.assertEqual(by_group['O+'].risk_level, 'High')
        self.assertIn('High shortage risk', by_group['O+'].title)
        self.assertEqual(by_group['B+'].risk_level, 'Low')
        self.assertIn('Low stock', by_group['B+'].title)
        self.assertIn('1 unit', by_group['B+'].message)
        self.assertEqual(by_group['O+'].current_stock, 1)
        self.assertFalse(by_group['O+'].is_read)
        # Well-stocked Low and Medium groups raise nothing.
        self.assertEqual(
            Alert.query.filter_by(hospital_id=self.hospital1.id).count(), 2)

    def test_generation_dedupe_within_24_hours(self):
        first = generate_alerts_for_hospital(
            self.hospital1.id, predictions=fake_predictions())
        self.assertEqual(len(first), 2)
        # Running it again right away creates nothing new.
        second = generate_alerts_for_hospital(
            self.hospital1.id, predictions=fake_predictions())
        self.assertEqual(second, [])
        self.assertEqual(
            Alert.query.filter_by(hospital_id=self.hospital1.id).count(), 2)
        # Acknowledging clears the block for that group only.
        self.assertTrue(acknowledge_alert(first[0].id, self.user1))
        third = generate_alerts_for_hospital(
            self.hospital1.id, predictions=fake_predictions())
        self.assertEqual(len(third), 1)
        self.assertEqual(third[0].blood_group, first[0].blood_group)
        # An alert older than 24 hours does not block either.
        stale = Alert.query.filter_by(
            hospital_id=self.hospital1.id, blood_group='B+',
            is_read=False).first()
        stale.created_at = (datetime.now(timezone.utc)
                            .replace(tzinfo=None) - timedelta(hours=25))
        db.session.commit()
        fourth = generate_alerts_for_hospital(
            self.hospital1.id, predictions=fake_predictions())
        self.assertEqual(len(fourth), 1)
        self.assertEqual(fourth[0].blood_group, 'B+')

    def test_generation_with_real_model(self):
        # Integration check with the trained model: O+ (1 unit in
        # stock, 10 needed last week) must raise a High alert, and
        # no group with 60 units in stock may raise one.
        created = generate_alerts_for_hospital(self.hospital1.id)
        by_group = {a.blood_group: a for a in created}
        self.assertIn('O+', by_group)
        self.assertEqual(by_group['O+'].risk_level, 'High')
        self.assertIn('B+', by_group)  # 1 unit left — low stock
        self.assertNotIn('A+', by_group)
        self.assertNotIn('AB+', by_group)
        # Hospital 2 has no demand records, so nothing is predicted
        # and no alert is created for it.
        self.assertEqual(generate_alerts_for_hospital(self.hospital2.id), [])
        self.assertEqual(
            Alert.query.filter_by(hospital_id=self.hospital2.id).count(), 0)

    # Acknowledgement + scoping ---------------------------------------
    def test_acknowledge_marks_read_and_counts_drop(self):
        generate_alerts_for_hospital(
            self.hospital1.id, predictions=fake_predictions())
        self.assertEqual(unread_count(self.hospital1.id), 2)
        alert = Alert.query.filter_by(
            hospital_id=self.hospital1.id, blood_group='O+').first()
        self.assertTrue(acknowledge_alert(alert.id, self.user1))
        self.assertTrue(Alert.query.get(alert.id).is_read)
        self.assertEqual(unread_count(self.hospital1.id), 1)

    def test_acknowledge_refuses_other_hospitals_alert(self):
        generate_alerts_for_hospital(
            self.hospital1.id, predictions=fake_predictions())
        alert = Alert.query.filter_by(
            hospital_id=self.hospital1.id, blood_group='O+').first()
        self.assertFalse(acknowledge_alert(alert.id, self.user2))
        self.assertFalse(Alert.query.get(alert.id).is_read)
        self.assertFalse(acknowledge_alert(999999, self.user1))

    def test_alerts_page_is_hospital_scoped(self):
        generate_alerts_for_hospital(
            self.hospital1.id, predictions=fake_predictions())
        self.login()
        text = self.client.get('/alerts/').get_data(as_text=True)
        self.assertIn('High shortage risk', text)
        self.assertIn('Low stock', text)
        # User 2 sees none of hospital 1's alerts.
        self.client.get('/auth/logout', follow_redirects=True)
        self.login('nurse2@quetta.example.pk')
        text = self.client.get('/alerts/').get_data(as_text=True)
        self.assertNotIn('High shortage risk', text)
        self.assertNotIn('Low stock', text)
        self.assertIn('Nothing here', text)
        # And user 2 cannot acknowledge hospital 1's alert.
        alert = Alert.query.filter_by(
            hospital_id=self.hospital1.id, blood_group='O+').first()
        token = self.csrf_token('/alerts/')
        response = self.client.post(
            f'/alerts/{alert.id}/acknowledge',
            data={'csrf_token': token}, follow_redirects=True)
        self.assertIn('not found', response.get_data(as_text=True))
        self.assertFalse(Alert.query.get(alert.id).is_read)

    def test_alerts_page_filters(self):
        # Log in first: the login lands on the dashboard, which
        # generates alerts. Clear those so the manual rows below are
        # the only ones the filters can see.
        self.login()
        Alert.query.delete()
        db.session.commit()
        db.session.add_all([
            Alert(hospital_id=self.hospital1.id, blood_group='O+',
                  risk_level='High', title='High shortage risk — O+',
                  message='High risk.', expected_units=48.0,
                  current_stock=1, is_read=False),
            Alert(hospital_id=self.hospital1.id, blood_group='AB-',
                  risk_level='Medium', title='Medium risk — AB-',
                  message='Medium risk.', expected_units=10.5,
                  current_stock=20, is_read=False),
            Alert(hospital_id=self.hospital1.id, blood_group='B-',
                  risk_level='Low', title='Low stock — B-',
                  message='Low stock.', expected_units=0.0,
                  current_stock=1, is_read=True),
        ])
        db.session.commit()
        all_text = self.client.get('/alerts/?filter=all').get_data(as_text=True)
        self.assertEqual(all_text.count('alert-item alert-'), 3)
        unread_text = self.client.get(
            '/alerts/?filter=unread').get_data(as_text=True)
        self.assertEqual(unread_text.count('alert-item alert-'), 2)
        self.assertNotIn('Low stock — B-', unread_text)
        high_text = self.client.get(
            '/alerts/?filter=high').get_data(as_text=True)
        self.assertEqual(high_text.count('alert-item alert-'), 1)
        self.assertIn('High shortage risk — O+', high_text)

    def test_acknowledge_button_on_page(self):
        generate_alerts_for_hospital(
            self.hospital1.id, predictions=fake_predictions())
        self.login()
        alert = Alert.query.filter_by(
            hospital_id=self.hospital1.id, blood_group='O+').first()
        token = self.csrf_token('/alerts/')
        response = self.client.post(
            f'/alerts/{alert.id}/acknowledge',
            data={'csrf_token': token}, follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn('Alert acknowledged', response.get_data(as_text=True))
        self.assertTrue(Alert.query.get(alert.id).is_read)

    def test_dashboard_generates_alerts_once(self):
        self.login()
        self.client.get('/dashboard/')
        self.assertEqual(
            Alert.query.filter_by(hospital_id=self.hospital1.id).count(), 2)
        # A second dashboard load does not duplicate them.
        self.client.get('/dashboard/')
        self.assertEqual(
            Alert.query.filter_by(hospital_id=self.hospital1.id).count(), 2)
        # The nav badge shows the unread count.
        text = self.client.get('/dashboard/').get_data(as_text=True)
        self.assertIn('nav-badge', text)
        self.assertIn('>2<', text)

    def test_check_button_and_csrf(self):
        self.login()
        # The login landed on the dashboard, which already generated
        # the alerts. Clear them so the button has work to do.
        Alert.query.delete()
        db.session.commit()
        # POST without a token is rejected.
        response = self.client.post('/alerts/check', data={})
        self.assertEqual(response.status_code, 400)
        token = self.csrf_token('/alerts/')
        response = self.client.post('/alerts/check', data={
            'csrf_token': token}, follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn('2 new alerts', response.get_data(as_text=True))
        self.assertEqual(
            Alert.query.filter_by(hospital_id=self.hospital1.id).count(), 2)

    def test_anonymous_users_are_redirected(self):
        response = self.client.get('/alerts/')
        self.assertEqual(response.status_code, 302)
        self.assertIn('/auth/login', response.headers['Location'])

    # Logo + developer badge ------------------------------------------
    def test_logo_is_valid_svg_and_used_everywhere(self):
        project_root = os.path.abspath(
            os.path.join(os.path.dirname(__file__), '..'))
        logo_path = os.path.join(project_root, 'app', 'static', 'img',
                                 'logo.svg')
        self.assertTrue(os.path.exists(logo_path), 'logo.svg is missing')
        tree = ET.parse(logo_path)
        root = tree.getroot()
        self.assertTrue(root.tag.endswith('svg'))
        self.assertIn('viewBox', root.attrib)
        favicon_path = os.path.join(project_root, 'app', 'static', 'img',
                                    'favicon.svg')
        self.assertTrue(os.path.exists(favicon_path), 'favicon.svg missing')
        ET.parse(favicon_path)  # must be well-formed XML too
        text = self.client.get('/').get_data(as_text=True)
        self.assertIn('img/logo.svg', text)
        self.assertIn('img/favicon.svg', text)
        self.assertIn('alt="HemoCare logo"', text)

    def test_landing_has_developer_badge_and_about_card(self):
        text = self.client.get('/').get_data(as_text=True)
        self.assertIn('developer-badge', text)
        self.assertIn('Built by Bahadur Ali', text)
        self.assertIn('Aspiring ML Engineer', text)
        self.assertIn('About the developer', text)
        self.assertIn('Sukkur IBA University', text)

    # Accessibility: every input has a label ---------------------------
    def test_all_form_inputs_have_labels(self):
        pages = ['/', '/auth/login', '/auth/register']
        for url in pages:
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200, url)
            parser = LabelAuditParser()
            parser.feed(response.get_data(as_text=True))
            self.assertEqual(parser.unlabeled(), [], f'unlabeled on {url}')
        self.login()
        for url in ('/dashboard/', '/predict/', '/predict/week',
                    '/stock/', '/donors/', '/donors/add', '/alerts/'):
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200, url)
            parser = LabelAuditParser()
            parser.feed(response.get_data(as_text=True))
            self.assertEqual(parser.unlabeled(), [], f'unlabeled on {url}')

    def test_stock_inputs_have_unique_ids(self):
        self.login()
        text = self.client.get('/stock/').get_data(as_text=True)
        parser = LabelAuditParser()
        parser.feed(text)
        visible_ids = [i['id'] for i in parser.inputs if i['id']]
        self.assertEqual(len(visible_ids), len(set(visible_ids)),
                         'duplicate input ids on the stock page')

    # Mobile CSS ---------------------------------------------------------
    def test_mobile_css_rules_exist(self):
        project_root = os.path.abspath(
            os.path.join(os.path.dirname(__file__), '..'))
        with open(os.path.join(project_root, 'app', 'static', 'css',
                               'style.css'), encoding='utf-8') as handle:
            css = handle.read()
        self.assertIn('@media (max-width: 480px)', css)
        self.assertIn('overflow-x: auto', css)  # tables scroll in cards
        self.assertIn('flex-direction: column', css)  # header/alerts stack
        self.assertIn('alert-pulse', css)  # High-risk badge pulse
        self.assertIn('focus-visible', css)  # visible keyboard focus


if __name__ == '__main__':
    unittest.main()
