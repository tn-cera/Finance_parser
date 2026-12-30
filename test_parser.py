import os
import shutil
import sqlite3
import unittest
from io import BytesIO
from tempfile import TemporaryDirectory
from unittest.mock import patch

import cv2
import numpy as np
from PIL import Image
from openpyxl import Workbook, load_workbook
from streamlit.testing.v1 import AppTest

import fields
import ledger
import ocr


class ParserTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        env = patch.dict(os.environ, LEDGER_PATH=folder.name + '/sales.db', MYSQL_DATABASE='')
        env.start()
        self.addCleanup(env.stop)
        self.assertFalse(ledger.MYSQL, 'Unset MYSQL_DATABASE before running local tests.')

    def test_aliases(self):
        model = fields.train()
        self.assertEqual(fields.classify('O_ID', model), 'Order_ID')
        self.assertEqual(fields.classify('UTR', model), 'Transaction_ID')
        self.assertEqual(fields.classify('Subtotal', model), 'Other')
        self.assertEqual(fields.classify('xyz', model), 'Other')

    def test_free_text(self):
        self.assertEqual(fields.extract('Rahul Patil\n30/12/2026\nTotal 500\nPaid UPI'),
                         [('Unlabelled', 'Rahul Patil'), ('Date', '30/12/2026'),
                          ('Total', '500'), ('Paid', 'UPI')])

    def test_screenshot_amount(self):
        self.assertEqual(fields.extract('₹500.00'), [('Amount', '₹500.00')])
        self.assertEqual(fields.extract('500'), [('Unlabelled', '500')])

    def test_money(self):
        self.assertEqual(fields.validate('Amount', '₹1,23,456.7'), '123456.70')
        for value in ('1O00', '12,34', '0', '-100', '2.123'):
            with self.assertRaises(ValueError):
                fields.validate('Amount', value)

    def test_date(self):
        with self.assertRaises(ValueError):
            fields.validate('Date', '31/02/2026')

    def test_reference_is_unique_per_sheet(self):
        item = dict(id='abc', values={'Transaction_ID': 'UTR42'})
        ledger.ledger('sales', item)
        with self.assertRaises(sqlite3.IntegrityError):
            ledger.ledger('sales', dict(item, id='xyz'))
        self.assertEqual(ledger.ledger('other', item), [item])

    def test_excel(self):
        book = Workbook()
        book.active['A1'] = 'Kept'
        book.create_sheet('Sales').append(['Buyer', 'Total'])
        stream = BytesIO()
        book.save(stream)
        record = dict(row={'Buyer': '=1+1', 'Total': '321.50'}, mapping={'Amount': 'Total'})
        out = ledger.export(stream.getvalue(), 'Sales', ['Buyer', 'Total'], [record])
        result = load_workbook(BytesIO(out))
        self.assertEqual(result.active['A1'].value, 'Kept')
        self.assertEqual(result['Sales']['A2'].data_type, 's')
        self.assertEqual(result['Sales']['B2'].value, 321.5)

    @unittest.skipUnless(shutil.which('tesseract'), 'Requires Tesseract')
    def test_printed_ocr(self):
        pixels = np.full((220, 620), 255, 'uint8')
        for i, text in enumerate(['Order ID: 10245', 'Total: 1000']):
            cv2.putText(pixels, text, (30, 70+i*90), 0, 1.4, 0, 3)
        image = Image.fromarray(pixels)
        self.assertEqual(len(list(ocr.lines(image))), 2)
        self.assertIn('1000', ocr.read(image))

    def test_approval(self):
        app = AppTest.from_file('app.py', default_timeout=30).run()
        self.assertTrue(app.button[-1].disabled)
        app.checkbox[-1].check().run()
        app.button[-1].click().run()
        self.assertTrue(app.success)
        app.run()
        self.assertIn('Already recorded', app.warning[0].value)
        app.radio[1].set_value('Sales history').run()
        self.assertFalse(app.exception)
        self.assertEqual(app.metric[1].value, '₹1,000.00')
