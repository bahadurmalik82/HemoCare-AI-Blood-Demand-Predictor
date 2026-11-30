"""Seed script for HemoCare.

Builds data/hemocare.db from scratch using the realistic SYNTHETIC
dataset generator. Deletes the old database first, so re-running always
gives a clean database.

Run from the project root:

    python seed_data.py
"""
import os
from datetime import datetime, timezone

from app import create_app, db
from app import models  # noqa: F401  (registers the models with SQLAlchemy)
from app.models import BloodStock, DemandRecord, Donor, Hospital
from app.services.dataset_generator import (
    generate_demand_records,
    generate_donors,
    generate_hospitals,
    generate_stock_levels,
)

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DB_PATH = os.path.join(BASE_DIR, 'data', 'hemocare.db')


def main():
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)
    app = create_app('development')
    with app.app_context():
        db.create_all()

        hospitals = generate_hospitals()
        db.session.bulk_insert_mappings(Hospital, hospitals)
        db.session.flush()
        by_name = {h.name: h.id for h in Hospital.query.all()}

        stocks = generate_stock_levels(hospitals)
        db.session.bulk_insert_mappings(BloodStock, [
            {'hospital_id': by_name[s['hospital_name']],
             'blood_group': s['blood_group'],
             'units': s['units'],
             'updated_at': datetime.now(timezone.utc)}
            for s in stocks
        ])

        demand = generate_demand_records(hospitals)
        db.session.bulk_insert_mappings(DemandRecord, [
            {'hospital_id': by_name[r['hospital_name']],
             **{k: v for k, v in r.items() if k != 'hospital_name'}}
            for r in demand
        ])

        db.session.bulk_insert_mappings(Donor, generate_donors())
        db.session.commit()

        print(f'Hospitals:      {Hospital.query.count()}')
        print(f'Blood stock:    {BloodStock.query.count()}')
        print(f'Demand records: {DemandRecord.query.count()}')
        print(f'Donors:         {Donor.query.count()}')
        print(f'Database ready: {DB_PATH}')


if __name__ == '__main__':
    main()
