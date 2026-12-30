"""Single-shop ledger. SQLite for the zero-setup demo, MySQL when configured."""
import json
import os
import sqlite3
from io import BytesIO
from contextlib import closing
from openpyxl import Workbook, load_workbook

MYSQL = bool(os.getenv('MYSQL_DATABASE'))


def connect():
    if MYSQL:
        import mysql.connector
        return mysql.connector.connect(host=os.getenv('MYSQL_HOST', 'localhost'),
                                       database=os.environ['MYSQL_DATABASE'],
                                       user=os.environ['MYSQL_USER'], password=os.environ['MYSQL_PASSWORD'])
    return sqlite3.connect(os.getenv('LEDGER_PATH', 'sales.db'))


def ledger(scope, entry=None):
    placeholder = '%s' if MYSQL else '?'
    with closing(connect()) as db, closing(db.cursor()) as cur:
        cur.execute("""CREATE TABLE IF NOT EXISTS sales (
            scope_id CHAR(64), receipt_id CHAR(64), txn VARCHAR(180), payload TEXT,
            PRIMARY KEY(scope_id, receipt_id), UNIQUE(scope_id, txn))""")
        if entry:
            txn = entry['values'].get('Transaction_ID', '').strip().upper() or None
            cur.execute('INSERT INTO sales VALUES (' + ','.join([placeholder]*4) + ')',
                        (scope, entry['id'], txn, json.dumps(entry)))
            db.commit()
        cur.execute('SELECT payload FROM sales WHERE scope_id=' + placeholder, (scope,))
        return [json.loads(row[0]) for row in cur.fetchall()]


def safe(value):
    if isinstance(value, str) and value.lstrip().startswith(('=', '+', '-', '@')):
        return "'" + value
    return value


def export(source, sheet, headers, records):
    if source:
        book = load_workbook(BytesIO(source))
        page = book[sheet]
    else:
        book = Workbook()
        page = book.active
        page.title = sheet
        page.append([safe(h) for h in headers])
    for record in records:
        row = dict(record['row'])
        amount = record['mapping']['Amount']
        row[amount] = float(row[amount])
        page.append([safe(row.get(h, '')) for h in headers])
    stream = BytesIO()
    book.save(stream)
    return stream.getvalue()
