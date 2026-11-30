"""Feature building for HemoCare demand prediction (Phase 2).

Turns DemandRecord rows into the feature matrix the four classifiers
learn from, and defines the two targets:

- demand band: Low / Medium / High daily units needed.
- shortage flag: 1 when the last 7 days' demand already exceeds the
  stock on hand (a derived label, used for reporting — NOT a second
  trained model).

All demand numbers are realistic SYNTHETIC data (see
app/services/dataset_generator.py).

Band cutoffs — chosen AFTER inspecting the seeded data, not guessed:
daily units_needed is small and zero-heavy (median 1, 42% of days need
zero units for a given hospital and group), so the old 0-5 / 6-15 / 16+
bands would leave the High class almost empty. The cutoffs below give
three reasonably balanced classes on the seeded data (70,080 rows):
    Low    = 0 units      29,498 rows (42.1%)
    Medium = 1-2 units    18,688 rows (26.7%)
    High   = 3+ units     21,894 rows (31.2%)

Leakage note: nothing in this module fits anything on data it should
not see. build_features() fits the preprocessor ONLY on the records it
is given — the benchmark splits the data first and calls build_features
on the training records only, then transforms the test records with
transform_features(). The benchmark itself fits the preprocessor inside
a sklearn Pipeline on the training split, so cross-validation refits it
per fold.
"""
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import OneHotEncoder, StandardScaler

BLOOD_GROUPS = ['A+', 'A-', 'B+', 'B-', 'AB+', 'AB-', 'O+', 'O-']

BAND_LABELS = ['Low', 'Medium', 'High']

# Cutoffs for the demand band, from units_needed in one day.
# Low is exactly 0 units; Medium is 1-2; High is 3 or more.
BAND_CUTOFFS = {'Low': (0, 0), 'Medium': (1, 2), 'High': (3, None)}

# Expected weekly units per band, from the band midpoints.
# Low: 0. Medium: 7 days x 1.5 = 10.5. High: 7 days x 6.855 = 48.0,
# where 6.855 is the mean daily units among High-band rows in the
# seeded data (measured, not guessed).
BAND_WEEKLY_EXPECTED = {'Low': 0.0, 'Medium': 10.5, 'High': 48.0}

CATEGORICAL_FEATURES = ['blood_group', 'hospital_id']
NUMERIC_FEATURES = ['day_of_week', 'month', 'dengue_season', 'ramadan',
                    'scheduled_surgeries', 'accidents_7d', 'demand_7d',
                    'current_stock']
FEATURE_COLUMNS = CATEGORICAL_FEATURES + NUMERIC_FEATURES


def demand_band(units_needed):
    """Map one day's units needed to a demand band."""
    if units_needed <= 0:
        return 'Low'
    if units_needed <= 2:
        return 'Medium'
    return 'High'


def records_to_frame(records):
    """Turn DemandRecord objects (or dicts with the same fields) into a
    DataFrame with the raw feature columns and both targets.

    Nothing is fitted here, so this is safe to call on the full data
    before splitting.
    """
    rows = []
    for record in records:
        if isinstance(record, dict):
            get = record.get
        else:
            get = lambda name, r=record: getattr(r, name)
        demand_7d = int(get('demand_7d'))
        stock = int(get('current_stock'))
        rows.append({
            'hospital_id': int(get('hospital_id')),
            'blood_group': str(get('blood_group')),
            'day_of_week': int(get('day_of_week')),
            'month': int(get('month')),
            'dengue_season': int(bool(get('dengue_season'))),
            'ramadan': int(bool(get('ramadan'))),
            'scheduled_surgeries': int(get('scheduled_surgeries')),
            'accidents_7d': int(get('accidents_7d')),
            'demand_7d': demand_7d,
            'current_stock': stock,
            'units_needed': int(get('units_needed')),
        })
    frame = pd.DataFrame(rows, columns=FEATURE_COLUMNS + ['units_needed'])
    frame['band'] = frame['units_needed'].map(demand_band)
    # Derived shortage flag: the last 7 days already needed more blood
    # than the stock on hand. Used for reporting only.
    frame['shortage'] = (frame['demand_7d'] > frame['current_stock']).astype(int)
    return frame


def make_preprocessor():
    """Return the (unfitted) preprocessing step shared by training and
    prediction: one-hot for blood group and hospital, standard scaling
    for the numeric features. One step, so train and predict can never
    drift apart."""
    return ColumnTransformer([
        ('cat', OneHotEncoder(handle_unknown='ignore'), CATEGORICAL_FEATURES),
        ('num', StandardScaler(), NUMERIC_FEATURES),
    ])


def build_features(records):
    """Fit the preprocessor on the given records and return
    (preprocessor, X, y_band, y_shortage).

    IMPORTANT: only pass TRAINING records here. Fit on the training
    split, then use transform_features() for the test split — never fit
    on data the model will be tested on.
    """
    frame = records if isinstance(records, pd.DataFrame) else records_to_frame(records)
    preprocessor = make_preprocessor()
    X = preprocessor.fit_transform(frame[FEATURE_COLUMNS])
    return preprocessor, X, frame['band'], frame['shortage']


def transform_features(preprocessor, records):
    """Transform new records with an already-fitted preprocessor."""
    frame = records if isinstance(records, pd.DataFrame) else records_to_frame(records)
    return preprocessor.transform(frame[FEATURE_COLUMNS])
