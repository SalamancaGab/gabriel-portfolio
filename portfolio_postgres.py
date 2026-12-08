"""PostgreSQL access for the portfolio's parameterized queries."""
import os
from contextlib import contextmanager
import psycopg
from psycopg.rows import dict_row


class PortfolioConnection:
    def __init__(self, connection):
        self.connection = connection

    def execute(self, query, params=()):
        # The existing queries use SQLite's ? parameter markers.
        # All values remain bound parameters, never interpolated into SQL.
        return self.connection.execute(query.replace('?', '%s'), params)


@contextmanager
def cloud_database():
    with psycopg.connect(os.environ['DATABASE_URL'], sslmode='require',
                         connect_timeout=10, row_factory=dict_row) as connection:
        connection.execute('SET LOCAL search_path TO public')
        yield PortfolioConnection(connection)


def verify_cloud():
    with cloud_database() as db:
        for table in ('portfolio_items', 'portfolio_meta', 'portfolio_settings',
                      'portfolio_skills', 'messages', 'admin_attempts'):
            db.execute('SELECT 1 FROM ' + table + ' LIMIT 1').fetchone()
        if not db.execute('SELECT 1 FROM portfolio_settings WHERE id=1').fetchone():
            raise RuntimeError('Cloud profile settings are missing. Migrate SQLite first.')
        if not db.execute("SELECT 1 FROM portfolio_meta WHERE key='seeded'").fetchone():
            raise RuntimeError('Cloud portfolio metadata is missing. Migrate SQLite first.')
