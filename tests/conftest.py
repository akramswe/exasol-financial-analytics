import os
import re
import sqlite3
import uuid

import pytest

from finance.db import connect, migrate
from finance.sample import generate


class LocalStatement:
    def __init__(self, cursor):
        self.cursor = cursor

    def fetchall(self):
        return self.cursor.fetchall()

    def fetchval(self):
        return self.cursor.fetchone()[0]

    def columns(self):
        return {column[0]: {} for column in self.cursor.description}


class LocalDatabase:
    """Test adapter for portable SQL only; not an Exasol emulator."""

    def __init__(self):
        self.connection = sqlite3.connect(':memory:')

    def open_schema(self, schema):
        pass

    def execute(self, query, params=None):
        if query.startswith('CREATE SCHEMA'):
            return None
        if query.startswith('CREATE OR REPLACE VIEW'):
            name = query.split()[4]
            self.connection.execute(f'DROP VIEW IF EXISTS {name}')
            query = query.replace('CREATE OR REPLACE VIEW', 'CREATE VIEW', 1)
        query = re.sub(r'\{(\w+)(?:!d)?\}', r':\1', query)
        return LocalStatement(self.connection.execute(query, params or {}))

    def import_from_iterable(self, rows, table):
        marks = ','.join('?' for _ in rows[0])
        self.connection.executemany(f'INSERT INTO {table} VALUES ({marks})', rows)

    def commit(self):
        self.connection.commit()

    def rollback(self):
        self.connection.rollback()

    def close(self):
        self.connection.close()


@pytest.fixture
def sample(tmp_path):
    generate(tmp_path)
    return tmp_path


@pytest.fixture(params=['local', pytest.param('exasol', marks=pytest.mark.exasol)])
def database(request):
    if request.param == 'local':
        db = LocalDatabase()
        migrate(db, 'FIN_TEST')
        try:
            yield db
        finally:
            db.close()
        return
    if os.getenv('RUN_EXASOL_TESTS') != '1':
        pytest.skip('set RUN_EXASOL_TESTS=1 and database credentials')
    schema = 'FIN_TEST_' + uuid.uuid4().hex[:12].upper()
    db = connect()
    try:
        migrate(db, schema)
        yield db
    finally:
        try:
            db.rollback()
            db.execute(f'DROP SCHEMA IF EXISTS {schema} CASCADE')
            db.commit()
        finally:
            db.close()
