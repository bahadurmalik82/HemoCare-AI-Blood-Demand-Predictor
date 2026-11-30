"""K-Means grouping of HemoCare hospitals (Phase 2).

Hospitals are grouped by how their demand behaves, so the dashboard
and the alerts can treat a busy trauma hospital differently from a
small steady clinic. This is unsupervised: no labels, the groups come
from the data.

Per-hospital features (from the demand records):
- mean_daily_demand: average units needed per day (all groups).
- weekend_weekday_ratio: weekend mean demand / weekday mean demand.
- dengue_ratio: mean demand in dengue season / mean demand outside it.
- mean_stock: average stock on hand.

K-Means k=3, random_state=42. K-Means cluster numbers are arbitrary,
so the clusters are re-labelled by mean demand into 'High-demand',
'Steady' and 'Low-demand'. If there are fewer than 3 hospitals or no
distinct points, the same labels fall back to fixed rule thresholds
and the caller is told so.

All demand numbers are realistic SYNTHETIC data (see
app/services/dataset_generator.py).
"""
import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.preprocessing import StandardScaler

CLUSTER_LABELS = ['High-demand', 'Steady', 'Low-demand']

# Fallback rule thresholds on mean daily demand (units per day, all
# groups), used only when K-Means cannot run. They match the spread of
# the seeded data: small hospitals sit near 0.3-1, big ones near 4-5.
FALLBACK_HIGH = 3.0
FALLBACK_STEADY = 1.5

FEATURE_COLUMNS = ['mean_daily_demand', 'weekend_weekday_ratio',
                   'dengue_ratio', 'mean_stock']


def _ratio(numerator_mean, denominator_mean):
    """Safe ratio: 1.0 when the denominator is zero (no difference)."""
    if denominator_mean == 0:
        return 1.0
    return float(numerator_mean) / float(denominator_mean)


def hospital_features(records):
    """Compute one feature row per hospital from demand records.

    records is a DataFrame with hospital_id, units_needed, day_of_week,
    dengue_season and current_stock (as produced by records_to_frame).
    Returns a DataFrame indexed by hospital_id.
    """
    frame = records if isinstance(records, pd.DataFrame) else pd.DataFrame(records)
    rows = []
    for hospital_id, group in frame.groupby('hospital_id'):
        weekend = group[group['day_of_week'] >= 5]['units_needed']
        weekday = group[group['day_of_week'] < 5]['units_needed']
        in_dengue = group[group['dengue_season'] == 1]['units_needed']
        out_dengue = group[group['dengue_season'] == 0]['units_needed']
        rows.append({
            'hospital_id': int(hospital_id),
            'mean_daily_demand': float(group['units_needed'].mean()),
            'weekend_weekday_ratio': _ratio(weekend.mean(), weekday.mean()),
            'dengue_ratio': _ratio(in_dengue.mean(), out_dengue.mean()),
            'mean_stock': float(group['current_stock'].mean()),
        })
    return pd.DataFrame(rows).set_index('hospital_id')


def _fallback_labels(stats):
    """Rule-based labels, used when K-Means cannot run."""
    labels = {}
    for hospital_id, row in stats.iterrows():
        demand = row['mean_daily_demand']
        if demand >= FALLBACK_HIGH:
            labels[int(hospital_id)] = 'High-demand'
        elif demand >= FALLBACK_STEADY:
            labels[int(hospital_id)] = 'Steady'
        else:
            labels[int(hospital_id)] = 'Low-demand'
    return labels


def cluster_hospitals(stats, n_clusters=3, random_state=42, return_info=False):
    """Group hospitals into demand clusters.

    stats is the DataFrame from hospital_features(). Returns a dict
    {hospital_id: label}. With return_info=True, returns
    (labels, info) where info says which method ran ('kmeans' or
    'rule_fallback') and why.
    """
    stats = stats[FEATURE_COLUMNS]
    distinct = stats.drop_duplicates()
    if len(stats) < n_clusters or len(distinct) < n_clusters:
        labels = _fallback_labels(stats)
        info = {'method': 'rule_fallback',
                'reason': f'Only {len(stats)} hospitals / {len(distinct)} distinct '
                          f'points; K-Means needs {n_clusters}.'}
        return (labels, info) if return_info else labels

    scaled = StandardScaler().fit_transform(stats)
    model = KMeans(n_clusters=n_clusters, random_state=random_state, n_init=10)
    assignments = model.fit_predict(scaled)
    # Re-label by mean demand: the busiest cluster is 'High-demand'.
    order = sorted(range(n_clusters),
                   key=lambda c: stats.iloc[assignments == c]['mean_daily_demand'].mean(),
                   reverse=True)
    label_by_cluster = {cluster: label for cluster, label in zip(order, CLUSTER_LABELS)}
    labels = {int(hospital_id): label_by_cluster[cluster]
              for hospital_id, cluster in zip(stats.index, assignments)}
    info = {'method': 'kmeans', 'n_clusters': n_clusters,
            'cluster_sizes': {label: int(list(labels.values()).count(label))
                              for label in CLUSTER_LABELS}}
    return (labels, info) if return_info else labels
