"""Realistic SYNTHETIC hospital blood-demand data generator (Phase 1).

IMPORTANT: no real hospital gave us data. Every number here is generated
with a seeded random generator (seed=42), so the output is identical on
every run. The patterns below are based on well-known real behaviour, and
the data is marked synthetic everywhere it is shown. When real blood bank
data becomes available, it replaces this generator with no code change
in the models or the web app.

Patterns built into the generator:
- Base demand scales with hospital size (beds) and type.
- Blood-group shares roughly: O+ 37%, A+ 28%, B+ 20%, AB+ 5%,
  O- 6%, A- 2%, B- 1.5%, AB- 0.5% (population-typical shares).
- Weekend accident bump: Saturday and Sunday demand is about 20% higher,
  Friday about 5% higher (road accidents rise at weekends).
- Dengue season (September-November) raises total demand by about 25%,
  because dengue care needs a lot of platelets and blood support.
- Ramadan lowers donations (units_supplied falls short more often),
  while units_needed stays steady — a real pattern in Pakistan.
- Steady thalassemia demand at the four big hospitals (AKUH, Civil
  Karachi, JPMC and Liaquat Hyderabad): thalassemia patients need
  regular transfusions, so O+, A+ and B+ get a small steady extra.
- Daily counts are Poisson draws around the expected value, so the
  data has realistic day-to-day noise.
"""
from datetime import date, timedelta

import numpy as np

BLOOD_GROUPS = ['A+', 'A-', 'B+', 'B-', 'AB+', 'AB-', 'O+', 'O-']

# Population-typical blood-group shares (used as the demand mix).
GROUP_SHARES = {
    'O+': 0.37, 'A+': 0.28, 'B+': 0.20, 'AB+': 0.05,
    'O-': 0.06, 'A-': 0.02, 'B-': 0.015, 'AB-': 0.005,
}

# The 12 real hospitals in the dataset. Names are real; every demand
# number is synthetic. Bed counts are approximate and only used to
# scale the synthetic demand. Contact emails are placeholders.
HOSPITALS = [
    {'name': 'Civil Hospital Sukkur', 'city': 'Sukkur', 'province': 'Sindh',
     'type': 'public', 'beds': 550, 'contact_email': 'info@civilhospitalsukkur.example.pk'},
    {'name': 'Ghulam Muhammad Mahar Medical College Hospital Sukkur', 'city': 'Sukkur',
     'province': 'Sindh', 'type': 'public', 'beds': 500,
     'contact_email': 'info@gmmmc-sukkur.example.pk'},
    {'name': 'Al-Khidmat Hospital Sukkur', 'city': 'Sukkur', 'province': 'Sindh',
     'type': 'private', 'beds': 120, 'contact_email': 'info@alkhidmat-sukkur.example.pk'},
    {'name': 'Aga Khan University Hospital Karachi', 'city': 'Karachi',
     'province': 'Sindh', 'type': 'private', 'beds': 750,
     'contact_email': 'info@aku-karachi.example.pk'},
    {'name': 'Civil Hospital Karachi', 'city': 'Karachi', 'province': 'Sindh',
     'type': 'public', 'beds': 1900, 'contact_email': 'info@civilhospitalkarachi.example.pk'},
    {'name': 'Jinnah Postgraduate Medical Centre Karachi', 'city': 'Karachi',
     'province': 'Sindh', 'type': 'public', 'beds': 1200,
     'contact_email': 'info@jpmc-karachi.example.pk'},
    {'name': 'Liaquat University Hospital Hyderabad', 'city': 'Hyderabad',
     'province': 'Sindh', 'type': 'public', 'beds': 1300,
     'contact_email': 'info@luh-hyderabad.example.pk'},
    {'name': 'Chandka Medical College Hospital Larkana', 'city': 'Larkana',
     'province': 'Sindh', 'type': 'public', 'beds': 1100,
     'contact_email': 'info@cmc-larkana.example.pk'},
    {'name': 'Peoples Medical College Hospital Nawabshah', 'city': 'Nawabshah',
     'province': 'Sindh', 'type': 'public', 'beds': 900,
     'contact_email': 'info@pmc-nawabshah.example.pk'},
    {'name': 'Civil Hospital Quetta', 'city': 'Quetta', 'province': 'Balochistan',
     'type': 'public', 'beds': 800, 'contact_email': 'info@civilhospitalquetta.example.pk'},
    {'name': 'Bolan Medical Complex Quetta', 'city': 'Quetta', 'province': 'Balochistan',
     'type': 'public', 'beds': 650, 'contact_email': 'info@bolan-quetta.example.pk'},
    {'name': 'Combined Military Hospital Quetta', 'city': 'Quetta',
     'province': 'Balochistan', 'type': 'public', 'beds': 400,
     'contact_email': 'info@cmh-quetta.example.pk'},
]

# Hospitals with steady thalassemia transfusion demand.
THALASSEMIA_HOSPITALS = {
    'Aga Khan University Hospital Karachi',
    'Civil Hospital Karachi',
    'Jinnah Postgraduate Medical Centre Karachi',
    'Liaquat University Hospital Hyderabad',
}

# Dengue season months (September, October, November).
DENGUE_MONTHS = {9, 10, 11}

# Approximate Ramadan windows inside the dataset period.
RAMADAN_WINDOWS = [
    (date(2024, 3, 11), date(2024, 4, 9)),
    (date(2025, 3, 1), date(2025, 3, 30)),
]

START_DATE = date(2024, 1, 1)
DAYS = 730  # two years of daily records

# Stock groups deliberately set low, so Phase 4 shortage alerts have
# something real to show on the dashboard.
LOW_STOCK_OVERRIDES = [
    ('Civil Hospital Sukkur', 'AB-', 1),
    ('Civil Hospital Sukkur', 'B-', 2),
    ('Chandka Medical College Hospital Larkana', 'O-', 1),
    ('Bolan Medical Complex Quetta', 'A-', 1),
    ('Combined Military Hospital Quetta', 'AB+', 2),
    ('Liaquat University Hospital Hyderabad', 'O-', 2),
]


def generate_hospitals():
    """Return a fresh list of the 12 hospital dicts."""
    return [dict(h) for h in HOSPITALS]


def _is_ramadan(day):
    return any(start <= day <= end for start, end in RAMADAN_WINDOWS)


def generate_demand_records(hospitals=None, days=DAYS, seed=42):
    """Generate daily demand records for every hospital and blood group.

    Returns a list of dicts, one per hospital x blood group x day
    (12 x 8 x 730 = 70,080 records). Deterministic for a given seed.
    """
    rng = np.random.default_rng(seed)
    hospitals = hospitals or generate_hospitals()
    dates = [START_DATE + timedelta(days=i) for i in range(days)]
    weekday = np.array([d.weekday() for d in dates])
    month = np.array([d.month for d in dates])
    ramadan = np.array([_is_ramadan(d) for d in dates])
    dengue = np.array([m in DENGUE_MONTHS for m in month])

    records = []
    for hospital in hospitals:
        base_daily = hospital['beds'] * 0.02  # total units per day, all groups
        for group, share in GROUP_SHARES.items():
            lam_base = base_daily * share
            if hospital['name'] in THALASSEMIA_HOSPITALS and group in ('O+', 'A+', 'B+'):
                lam_base += 0.7  # steady thalassemia transfusion demand
            lam = np.full(days, lam_base, dtype=float)
            lam[weekday == 4] *= 1.05   # Friday: slight bump
            lam[weekday >= 5] *= 1.20   # Saturday/Sunday: accident bump
            lam[dengue] *= 1.25         # dengue season
            needed = rng.poisson(np.maximum(lam, 0.01))
            # Supply: usually meets the need, sometimes falls short.
            # Shortfalls are more common in Ramadan (fewer donations).
            shortfall_prob = np.where(ramadan, 0.18, 0.08)
            shortfall = rng.random(days) < shortfall_prob
            supplied = np.where(
                shortfall,
                np.maximum(0, needed - rng.integers(1, 4, size=days)),
                needed + rng.integers(0, 3, size=days),
            )
            surgeries = rng.poisson(4 + hospital['beds'] / 250.0, size=days)
            surgeries = (surgeries * np.where(weekday >= 5, 0.4, 1.0)).astype(int)
            accidents = rng.poisson(2.0 + hospital['beds'] / 400.0, size=days)
            stock = rng.poisson(max(lam_base * 4, 1.0), size=days)
            cumsum = np.concatenate([[0], np.cumsum(needed)])
            for i in range(days):
                start = max(0, i - 7)
                records.append({
                    'hospital_name': hospital['name'],
                    'blood_group': group,
                    'date': dates[i],
                    'units_needed': int(needed[i]),
                    'units_supplied': int(supplied[i]),
                    'day_of_week': int(weekday[i]),
                    'month': int(month[i]),
                    'dengue_season': bool(dengue[i]),
                    'ramadan': bool(ramadan[i]),
                    'scheduled_surgeries': int(surgeries[i]),
                    'accidents_7d': int(accidents[i]),
                    'demand_7d': int(cumsum[i] - cumsum[start]),
                    'current_stock': int(stock[i]),
                })
    return records


def generate_stock_levels(hospitals=None, seed=42):
    """Current stock per hospital and blood group (12 x 8 = 96 rows).

    Stock is sized to roughly four days of expected demand for the group,
    clamped to 2-40 units, with a few groups deliberately low.
    """
    hospitals = hospitals or generate_hospitals()
    levels = []
    for hospital in hospitals:
        for group, share in GROUP_SHARES.items():
            units = int(round(share * hospital['beds'] * 0.02 * 4))
            units = max(2, min(40, units))
            levels.append({
                'hospital_name': hospital['name'],
                'blood_group': group,
                'units': units,
            })
    for name, group, units in LOW_STOCK_OVERRIDES:
        for level in levels:
            if level['hospital_name'] == name and level['blood_group'] == group:
                level['units'] = units
    return levels


def generate_donors(seed=42):
    """A small sample donor list (14 donors).

    Names, cities and blood groups are spread across Sukkur, Karachi,
    Hyderabad, Larkana, Nawabshah and Quetta. Phone numbers are clearly
    fake placeholders, not real people. The seed argument is accepted
    for a consistent interface; the list itself is fixed.
    """
    donors = [
        {'name': 'Ahmed Raza', 'blood_group': 'O+', 'city': 'Sukkur',
         'phone': '+92 300 1110001', 'last_donation_date': date(2025, 8, 12),
         'is_available': True},
        {'name': 'Fatima Zahra', 'blood_group': 'A+', 'city': 'Sukkur',
         'phone': '+92 300 1110002', 'last_donation_date': date(2025, 6, 3),
         'is_available': True},
        {'name': 'Bilal Ahmed', 'blood_group': 'B+', 'city': 'Sukkur',
         'phone': '+92 300 1110003', 'last_donation_date': date(2025, 10, 20),
         'is_available': True},
        {'name': 'Zainab Ali', 'blood_group': 'O-', 'city': 'Sukkur',
         'phone': '+92 300 1110004', 'last_donation_date': date(2025, 9, 15),
         'is_available': True},
        {'name': 'Hassan Ali', 'blood_group': 'AB+', 'city': 'Karachi',
         'phone': '+92 300 1110005', 'last_donation_date': date(2025, 7, 8),
         'is_available': True},
        {'name': 'Maryam Nawaz', 'blood_group': 'A-', 'city': 'Karachi',
         'phone': '+92 300 1110006', 'last_donation_date': date(2025, 11, 2),
         'is_available': True},
        {'name': 'Usman Ghani', 'blood_group': 'B-', 'city': 'Karachi',
         'phone': '+92 300 1110007', 'last_donation_date': date(2025, 5, 19),
         'is_available': False},
        {'name': 'Sana Malik', 'blood_group': 'O+', 'city': 'Karachi',
         'phone': '+92 300 1110008', 'last_donation_date': date(2025, 10, 5),
         'is_available': True},
        {'name': 'Ali Raza', 'blood_group': 'A+', 'city': 'Hyderabad',
         'phone': '+92 300 1110009', 'last_donation_date': date(2025, 8, 30),
         'is_available': True},
        {'name': 'Hira Ahmed', 'blood_group': 'AB-', 'city': 'Hyderabad',
         'phone': '+92 300 1110010', 'last_donation_date': date(2025, 4, 14),
         'is_available': True},
        {'name': 'Fahad Khan', 'blood_group': 'B+', 'city': 'Larkana',
         'phone': '+92 300 1110011', 'last_donation_date': date(2025, 9, 27),
         'is_available': True},
        {'name': 'Iqra Hussain', 'blood_group': 'O-', 'city': 'Nawabshah',
         'phone': '+92 300 1110012', 'last_donation_date': date(2025, 7, 22),
         'is_available': True},
        {'name': 'Zain Malik', 'blood_group': 'AB+', 'city': 'Quetta',
         'phone': '+92 300 1110013', 'last_donation_date': date(2025, 10, 11),
         'is_available': True},
        {'name': 'Noor Fatima', 'blood_group': 'AB-', 'city': 'Quetta',
         'phone': '+92 300 1110014', 'last_donation_date': date(2025, 6, 25),
         'is_available': True},
    ]
    return [dict(d) for d in donors]
