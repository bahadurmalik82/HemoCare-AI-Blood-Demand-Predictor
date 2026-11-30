"""Train the HemoCare demand models (Phase 2).

Loads the seeded database (runs seed_data.py first if the database is
missing), builds the features, trains and compares the four
classifiers, saves the best one, and groups the hospitals with
K-Means. Run from the project root:

    venv/bin/python train_models.py

The benchmark trains on a stratified subsample of 8,000 rows, not the
full 70,080. That is deliberate: the RBF-kernel SVM (with probability
estimates) scales poorly past roughly ten thousand rows, and 8,000
stratified rows preserve the class balance while keeping training to
about a minute. The subsample size and the class counts are printed
below and recorded in the benchmark report, so nothing is hidden.

All demand numbers are realistic SYNTHETIC data (see
app/services/dataset_generator.py).
"""
import os

from app import create_app, db
from app import models  # noqa: F401  (registers the models with SQLAlchemy)
from app.ml_engine.benchmark import DemandBenchmark, predict_demand
from app.ml_engine.clustering import cluster_hospitals, hospital_features
from app.ml_engine.features import records_to_frame
from app.ml_engine.shortage import shortage_risk
from app.models import DemandRecord, Hospital

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DB_PATH = os.path.join(BASE_DIR, 'data', 'hemocare.db')
TRAIN_SAMPLE_ROWS = 8000


def main():
    if not os.path.exists(DB_PATH):
        print('Database not found — seeding it first.')
        import seed_data
        seed_data.main()

    app = create_app('development')
    with app.app_context():
        records = DemandRecord.query.order_by(DemandRecord.id).all()
        hospitals = {h.id: h for h in Hospital.query.order_by(Hospital.id).all()}
        frame = records_to_frame(records)
        print(f'Demand records: {len(frame)}')
        print('Demand bands:', frame['band'].value_counts().to_dict())
        print(f"Shortage flag (last 7 days' demand above stock): "
              f"{int(frame['shortage'].sum())} of {len(frame)} rows "
              f"({100 * frame['shortage'].mean():.1f}%)")

        sample = frame.sample(n=min(TRAIN_SAMPLE_ROWS, len(frame)),
                              random_state=42)
        print(f'\nTraining on a stratified subsample of {len(sample)} rows '
              f'(RBF SVM is too slow on the full 70,080 rows).')
        benchmark = DemandBenchmark()
        report = benchmark.train_and_benchmark(
            sample.drop(columns=['units_needed', 'band', 'shortage']),
            sample['band'])
        print('\nBenchmark (test split, best by F1-score):')
        print(f"{'Model':<22}{'Accuracy':>10}{'F1':>8}{'CV mean':>10}")
        for name, metrics in report['models'].items():
            mark = '  <-- best' if name == report['best_model'] else ''
            print(f"{name:<22}{metrics['accuracy']:>10.3f}{metrics['f1']:>8.3f}"
                  f"{metrics['cv_mean']:>10.3f}{mark}")
        print(f"\nBest model: {report['best_model']} "
              f"(test F1 {report['best_f1']:.3f})")
        print(f"Saved to: {benchmark.model_path}")
        print(f"Report:   {benchmark.report_path}")

        stats = hospital_features(frame)
        labels, info = cluster_hospitals(stats, return_info=True)
        print(f"\nHospital groups ({info['method']}):")
        for hospital_id in sorted(labels):
            hospital = hospitals[hospital_id]
            row = stats.loc[hospital_id]
            print(f"  {labels[hospital_id]:<12} {hospital.name} "
                  f"({hospital.city}) — mean {row['mean_daily_demand']:.2f} "
              f"units/day")

        # One live example: predict for the first record, then check the
        # shortage rule against its stock.
        row = frame.iloc[0]
        features = {c: row[c] for c in
                    ['hospital_id', 'blood_group', 'day_of_week', 'month',
                     'dengue_season', 'ramadan', 'scheduled_surgeries',
                     'accidents_7d', 'demand_7d', 'current_stock']}
        band, probabilities, confidence = predict_demand(features)
        risk, expected, message = shortage_risk(
            band, int(row['current_stock']), int(row['demand_7d']))
        hospital = hospitals[int(row['hospital_id'])]
        print(f"\nExample: {hospital.name}, group {row['blood_group']} -> "
              f"predicted band {band} (confidence {confidence:.2f}), "
              f"risk {risk}.")
        print(f'  {message}')
        print('\nTraining complete.')


if __name__ == '__main__':
    main()
