"""Run with python -m streamlit run app.py."""
from hashlib import sha256
from io import BytesIO
from decimal import Decimal
import re
import pandas as pd
import streamlit as st
from PIL import Image, ImageOps
from openpyxl import load_workbook

import fields
from ledger import ledger, export, safe
from ocr import read

st.set_page_config(page_title='Finance Parser', layout='wide')
st.title('Finance Parser')
st.caption('One receipt per sale · INR · English · Approval required')
sample = """O_ID: 10245
Date: 30/12/2026
Customer: Rahul Patil
Total: 1,000
Paid UPI
UTR: 746293801523"""

side = st.sidebar
side.header('Destination')
file = side.file_uploader('Original workbook', type=['xlsx'])
source = file.getvalue() if file else None
existing = []
if source:
    try:
        book = load_workbook(BytesIO(source), read_only=True)
        sheet = side.selectbox('Worksheet', book.sheetnames)
        rows = book[sheet].values
        headers = [str(h).strip() if h is not None else '' for h in next(rows)]
        existing = list(rows)
    except Exception:
        st.error('Choose a readable .xlsx file with headers in row one.')
        st.stop()
else:
    sheet = side.text_input('Sheet name', 'Daily Sales').strip()
    headers = [h.strip() for h in side.text_area(
        'Columns, separated by commas', 'Order_ID, Date, Customer, Amount, Payment_Mode, Transaction_ID').split(',')]
if not sheet or len(sheet) > 31 or re.search(r'[\\/*?:\[\]]', sheet):
    st.error('Choose a valid Excel worksheet name.')
    st.stop()
if not all(headers) or len(set(h.lower() for h in headers)) != len(headers) or 'Skip' in headers:
    st.error('Use unique, non-empty headers. Skip is reserved.')
    st.stop()


def digest(data):
    return sha256(data).hexdigest()


scope = digest(repr((file.name if file else '', sheet, headers)).encode() + (source or b''))
dataset = side.radio('Ledger', ['Practice', 'My sales'])
if dataset == 'Practice':
    scope = digest(('practice' + scope).encode())
    st.info('Practice ledger · Switch to My sales for real transactions.')
records = ledger(scope)
side.caption('Reuse the same original workbook or sheet settings to reopen this ledger.')
page = side.radio('Workspace', ['Review receipt', 'Sales history'])
if page == 'Sales history':
    st.subheader(sheet)
    if not records:
        st.info('Approve a sale to see it here.')
        st.stop()
    totals = {}
    for record in records:
        sale = record['values']
        date = sale['Date']
        totals[date] = totals.get(date, Decimal(0)) + Decimal(sale['Amount'])
    a, b = st.columns(2)
    a.metric('Approved sales', len(records))
    b.metric('Total', f'₹{sum(totals.values()):,.2f}')
    st.bar_chart(pd.Series({d: float(totals[d]) for d in sorted(totals)}, name='INR'))
    frame = pd.DataFrame([r['row'] for r in records], columns=headers).fillna('')
    st.dataframe(frame, hide_index=True)
    st.download_button('Download updated workbook', export(source, sheet, headers, records), 'sales.xlsx')
    frame.columns = [safe(h) for h in headers]
    st.download_button('Download new rows', frame.map(safe).to_csv(index=False).encode('utf-8-sig'), 'sales.csv')
    st.stop()

left, right = st.columns([2, 3], gap='large')
with left:
    types = ['Printed / UPI', 'Handwritten', 'Mixed', 'Paste text']
    kind = st.selectbox('Receipt type', ['Demo'] + types if dataset == 'Practice' else types)
    raw = b''
    if kind in ('Demo', 'Paste text'):
        text = st.text_area('Receipt text', sample if kind == 'Demo' else '', height=210, key=kind)
    else:
        upload = st.file_uploader('One receipt', type=['jpg', 'jpeg', 'png'])
        if not upload:
            st.stop()
        raw = upload.getvalue()
        try:
            image = ImageOps.exif_transpose(Image.open(BytesIO(raw))).convert('RGB')
            image.thumbnail((2000, 2400))
        except Exception:
            st.error('Unable to read this image.')
            st.stop()
        st.image(image)
        key = 'ocr' + digest(raw) + kind
        hand = kind == 'Handwritten'
        if kind == 'Mixed':
            hand = st.radio('Read selection as', ['Printed', 'Handwritten']) == 'Handwritten'
        top, bottom = st.slider('Vertical crop (%)', 0, 100, (0, 100))
        if st.button('Read selection') and top < bottom:
            region = image.crop((0, top*image.height//100, image.width, bottom*image.height//100))
            try:
                with st.spinner('Reading receipt…'):
                    result = read(region, hand)
                st.session_state[key] = (st.session_state.get(key, '') + '\n' + result).strip()
            except Exception:
                st.warning('OCR unavailable. Check the installation in README or type the lines below.')
        text = st.text_area('Receipt text · each read appends lines', key=key, height=180)
    st.caption('Use one Label: value per line. Editing this text resets the suggested row.')
if not text.strip():
    st.stop()

receipt_id = digest(raw or text.strip().encode())
prefix = scope + kind + receipt_id + digest(text.encode())
aliases, mapping = {}, {}
for record in records:
    if record['kind'] == kind and record['remember']:
        aliases.update(record['aliases'])
        mapping.update(record['mapping'])
model = fields.train(aliases)
candidates = fields.extract(text)
options = ['Skip', *headers]
values, row, chosen, learned = {}, {}, {}, {}
errors = []
with right:
    st.subheader('Review → ' + sheet)
    if any(r['id'] == receipt_id for r in records):
        st.warning('Already recorded in this sheet.')
        st.stop()
    if re.search(r'\b(failed|pending|declined|reversed|cancelled|unsuccessful)\b', text, re.I):
        st.error('Check payment status. Only completed sales can be approved.')
        st.stop()
    st.caption('Choose the meaning of each line. Leave items and subtotals as Other.')
    for i, (label, val) in enumerate(candidates):
        guess = aliases.get(fields.norm(label), fields.classify(label, model))
        col1, col2 = st.columns(2)
        field = col1.selectbox(f'{i+1} · {label}', list(fields.LABELS),
                               list(fields.LABELS).index(guess), key=prefix+'f'+str(i))
        value = col2.text_input(f'Value {i+1}', val, key=prefix+'v'+str(i))
        if field == 'Other':
            continue
        if field in values:
            errors.append(f'Choose just one {field}. Set the other line to Other.')
        values[field] = value
        if label != 'Unlabelled' and re.search('[A-Za-z]', label) and not re.search(r'\d', label):
            learned[fields.norm(label)] = field
    st.markdown('**Destination columns**')
    for field, value in values.items():
        matches = [h for h in headers if fields.classify(h, model) == field]
        default = mapping.get(field, matches[0] if len(matches) == 1 else 'Skip')
        dest = st.selectbox(field, options, options.index(default), key=prefix+'d'+field)
        if dest == 'Skip':
            continue
        if dest in row:
            errors.append(f'{dest} has two values.')
        try:
            row[dest] = values[field] = fields.validate(field, value)
            chosen[field] = dest
        except ValueError as exc:
            errors.append(str(exc))
    if not {'Date', 'Amount'} <= chosen.keys():
        errors.append('Add and map a Date and Amount before approval.')
    values = {field: values[field] for field in chosen}
    learned = {label: field for label, field in learned.items() if field in chosen}
    txn = values.get('Transaction_ID', '').strip().upper()
    if txn and any(r['values'].get('Transaction_ID', '').upper() == txn for r in records):
        errors.append('Transaction reference already approved in this ledger.')
    if txn and 'Transaction_ID' in chosen:
        idx = headers.index(chosen['Transaction_ID'])
        if any(str(r[idx]).strip().upper() == txn for r in existing):
            errors.append('Transaction reference already exists in the workbook.')
    for message in errors:
        st.warning(message)
    st.dataframe(pd.DataFrame([row], columns=headers).fillna(''), hide_index=True)
    remember = st.checkbox('Remember labels and columns for this sheet and receipt type', key=prefix+'learn')
    confirmed = st.checkbox('I checked the row and confirmed the sale.',
                            key=prefix+digest(repr((row, values, learned)).encode()))
    if st.button('Approve and save', type='primary', disabled=bool(errors) or not confirmed):
        entry = dict(id=receipt_id, kind=kind, row=row, values=values, mapping=chosen,
                     aliases=learned if remember else {}, remember=remember)
        try:
            ledger(scope, entry)
        except Exception:
            st.error('Could not save. Check for a duplicate transaction reference or database error.')
        else:
            st.success('Saved. Open Sales history to download the updated workbook.')
