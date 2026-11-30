"""Phase 1 tests for HemoCare.

Run from the project root with the project venv:

    venv/bin/python -m unittest discover -s tests
"""
import os
import sqlite3
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app import create_app  # noqa: E402
from app.models import BLOOD_GROUPS  # noqa: E402
from app.services import compatibility as compat  # noqa: E402
from app.services.dataset_generator import (  # noqa: E402
    generate_demand_records,
    generate_donors,
    generate_hospitals,
    generate_stock_levels,
)

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
DB_PATH = os.path.join(PROJECT_ROOT, 'data', 'hemocare.db')


class TestGeneratorDeterministic(unittest.TestCase):
    def test_same_seed_same_output(self):
        self.assertEqual(generate_demand_records(seed=42),
                         generate_demand_records(seed=42))
        self.assertEqual(generate_stock_levels(seed=42),
                         generate_stock_levels(seed=42))
        self.assertEqual(generate_donors(seed=42), generate_donors(seed=42))


class TestHospitals(unittest.TestCase):
    def test_twelve_hospitals(self):
        hospitals = generate_hospitals()
        self.assertEqual(len(hospitals), 12)
        names = [h['name'] for h in hospitals]
        for expected in (
            'Civil Hospital Sukkur',
            'Ghulam Muhammad Mahar Medical College Hospital Sukkur',
            'Al-Khidmat Hospital Sukkur',
            'Aga Khan University Hospital Karachi',
            'Civil Hospital Karachi',
            'Jinnah Postgraduate Medical Centre Karachi',
            'Liaquat University Hospital Hyderabad',
            'Chandka Medical College Hospital Larkana',
            'Peoples Medical College Hospital Nawabshah',
            'Civil Hospital Quetta',
            'Bolan Medical Complex Quetta',
            'Combined Military Hospital Quetta',
        ):
            self.assertIn(expected, names)
        by_name = {h['name']: h for h in hospitals}
        self.assertEqual(by_name['Civil Hospital Sukkur']['province'], 'Sindh')
        self.assertEqual(by_name['Civil Hospital Sukkur']['city'], 'Sukkur')
        self.assertEqual(by_name['Civil Hospital Quetta']['province'], 'Balochistan')
        self.assertEqual(by_name['Liaquat University Hospital Hyderabad']['province'], 'Sindh')
        self.assertEqual(len([h for h in hospitals if h['city'] == 'Sukkur']), 3)
        self.assertEqual(len([h for h in hospitals if h['province'] == 'Balochistan']), 3)
        self.assertEqual(len([h for h in hospitals if h['province'] == 'Sindh']), 9)
        for h in hospitals:
            self.assertIn(h['province'], ('Sindh', 'Balochistan'))
            self.assertIn(h['type'], ('public', 'private'))
            self.assertGreater(h['beds'], 0)


class TestDemandRecords(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.records = generate_demand_records(seed=42)

    def test_count(self):
        self.assertEqual(len(self.records), 12 * 8 * 730)

    def test_units_non_negative(self):
        for r in self.records:
            self.assertGreaterEqual(r['units_needed'], 0)
            self.assertGreaterEqual(r['units_supplied'], 0)
            self.assertLessEqual(r['units_supplied'], r['units_needed'] + 2)
            self.assertGreaterEqual(r['current_stock'], 0)
            self.assertIn(r['blood_group'], BLOOD_GROUPS)

    def test_group_shares_roughly(self):
        totals = {g: 0 for g in BLOOD_GROUPS}
        for r in self.records:
            totals[r['blood_group']] += r['units_needed']
        total = sum(totals.values())
        shares = {g: totals[g] / total for g in BLOOD_GROUPS}
        self.assertAlmostEqual(shares['O+'], 0.37, delta=0.04)
        self.assertAlmostEqual(shares['A+'], 0.28, delta=0.04)
        self.assertAlmostEqual(shares['B+'], 0.20, delta=0.04)
        self.assertAlmostEqual(shares['O-'], 0.06, delta=0.02)
        self.assertAlmostEqual(shares['AB+'], 0.05, delta=0.02)
        self.assertAlmostEqual(shares['A-'], 0.02, delta=0.015)
        self.assertAlmostEqual(shares['B-'], 0.015, delta=0.012)
        self.assertAlmostEqual(shares['AB-'], 0.005, delta=0.008)

    def test_dengue_season_flag(self):
        for r in self.records:
            if r['month'] in (9, 10, 11):
                self.assertTrue(r['dengue_season'])
            else:
                self.assertFalse(r['dengue_season'])

    def test_fields_consistent(self):
        for r in self.records:
            self.assertEqual(r['day_of_week'], r['date'].weekday())
            self.assertEqual(r['month'], r['date'].month)
            self.assertGreaterEqual(r['demand_7d'], 0)
            self.assertGreaterEqual(r['scheduled_surgeries'], 0)
            self.assertGreaterEqual(r['accidents_7d'], 0)
        self.assertGreater(len([r for r in self.records if r['ramadan']]), 0)


class TestCompatibility(unittest.TestCase):
    def test_o_negative_universal_donor(self):
        self.assertEqual(set(compat.compatible_recipients('O-')), set(BLOOD_GROUPS))

    def test_ab_positive_universal_recipient(self):
        self.assertEqual(set(compat.compatible_donors('AB+')), set(BLOOD_GROUPS))

    def test_o_positive_limits(self):
        self.assertFalse(compat.can_donate('O+', 'O-'))
        self.assertFalse(compat.can_donate('O+', 'A-'))
        self.assertFalse(compat.can_donate('O+', 'B-'))
        self.assertTrue(compat.can_donate('O+', 'O+'))
        self.assertTrue(compat.can_donate('O+', 'AB+'))

    def test_other_rules(self):
        self.assertTrue(compat.can_donate('A-', 'AB+'))
        self.assertFalse(compat.can_donate('A+', 'O+'))
        self.assertFalse(compat.can_donate('AB+', 'O-'))
        self.assertTrue(compat.can_donate('AB-', 'AB+'))
        self.assertFalse(compat.can_donate('B+', 'A+'))
        self.assertEqual(compat.compatible_recipients('AB+'), ['AB+'])


class TestStockLevels(unittest.TestCase):
    def test_count_and_low_groups(self):
        levels = generate_stock_levels(seed=42)
        self.assertEqual(len(levels), 12 * 8)
        for lv in levels:
            self.assertGreaterEqual(lv['units'], 0)
        low = [lv for lv in levels if lv['units'] <= 2]
        self.assertGreaterEqual(len(low), 4)
        sukkur_ab_neg = [lv for lv in levels
                         if lv['hospital_name'] == 'Civil Hospital Sukkur'
                         and lv['blood_group'] == 'AB-'][0]
        self.assertEqual(sukkur_ab_neg['units'], 1)


class TestDonors(unittest.TestCase):
    def test_donors(self):
        donors = generate_donors(seed=42)
        self.assertGreaterEqual(len(donors), 12)
        self.assertLessEqual(len(donors), 16)
        self.assertEqual({d['blood_group'] for d in donors}, set(BLOOD_GROUPS))
        cities = {d['city'] for d in donors}
        self.assertIn('Sukkur', cities)
        self.assertIn('Quetta', cities)
        for d in donors:
            self.assertIn(d['blood_group'], BLOOD_GROUPS)
            self.assertTrue(d['name'])


class TestAppAndSeed(unittest.TestCase):
    def test_create_app_testing(self):
        app = create_app('testing')
        self.assertTrue(app.testing)
        client = app.test_client()
        # Phase 3 added the landing page, so / now loads (200) and an
        # unknown path gets the friendly 404 page.
        self.assertEqual(client.get('/').status_code, 200)
        self.assertEqual(client.get('/no-such-page-here').status_code, 404)

    def test_seed_creates_database(self):
        result = subprocess.run(
            [sys.executable, 'seed_data.py'], cwd=PROJECT_ROOT,
            capture_output=True, text=True, timeout=300)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(os.path.exists(DB_PATH))
        conn = sqlite3.connect(DB_PATH)
        try:
            def count(table):
                return conn.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0]
            self.assertEqual(count('hospitals'), 12)
            self.assertEqual(count('blood_stock'), 96)
            self.assertEqual(count('demand_records'), 12 * 8 * 730)
            self.assertGreaterEqual(count('donors'), 12)
        finally:
            conn.close()


if __name__ == '__main__':
    unittest.main()
