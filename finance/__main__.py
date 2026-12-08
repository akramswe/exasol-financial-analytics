import argparse
import csv
import json
import os
import sys

from .db import connect, migrate, schema_name
from .load import load_accounts, load_transactions
from .reports import REPORTS, export_reports, profile, report
from .sample import generate


def main():
    parser = argparse.ArgumentParser(description='Exasol financial analytics demo')
    parser.add_argument('--schema', default=os.getenv('EXASOL_SCHEMA', 'FIN_DEMO'))
    commands = parser.add_subparsers(dest='command', required=True)
    sample = commands.add_parser('generate', help='create synthetic CSV files')
    sample.add_argument('directory')
    sample.add_argument('--extra', type=int, default=0)
    commands.add_parser('init', help='apply SQL migrations')
    accounts = commands.add_parser('load-accounts')
    accounts.add_argument('file')
    load = commands.add_parser('load')
    load.add_argument('file')
    load.add_argument('--batch', required=True)
    query = commands.add_parser('report')
    query.add_argument('name', choices=REPORTS)
    export = commands.add_parser('export')
    export.add_argument('directory')
    bench = commands.add_parser('profile')
    bench.add_argument('--output', default='output/profile.json')
    bench.add_argument('--repeats', default=3, type=int)
    args = parser.parse_args()

    if args.command == 'generate':
        generate(args.directory, args.extra)
        return
    schema = schema_name(args.schema)
    db = connect()
    try:
        if args.command == 'init':
            migrate(db, schema)
            print(f'Migrations applied in {schema}')
            return
        db.open_schema(schema)
        if args.command == 'load-accounts':
            print(f'Account records processed: {load_accounts(db, args.file)}')
        elif args.command == 'load':
            print(json.dumps(load_transactions(db, args.file, args.batch), indent=2))
        elif args.command == 'report':
            columns, rows = report(db, args.name)
            writer = csv.writer(sys.stdout)
            writer.writerow(columns)
            writer.writerows(rows)
        elif args.command == 'export':
            export_reports(db, args.directory)
            print(f'Reports written to {args.directory}')
        elif args.command == 'profile':
            print(json.dumps(profile(db, args.output, args.repeats), indent=2))
        db.commit()
    finally:
        db.close()


if __name__ == '__main__':
    main()
