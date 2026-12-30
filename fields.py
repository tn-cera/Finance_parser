"""Learn label meanings separately from OCR and from user-specific mappings."""
import re
from datetime import datetime
from decimal import Decimal
from sklearn.pipeline import make_pipeline
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression

LABELS = {
    "Order_ID": "order id|o id|order no|order number|ord no|ord id|order ref|order code",
    "Date": "date|transaction date|payment date|sale date|bill date|dated|txn date|invoice date",
    "Customer": "name|customer name|buyer|buyer name|customer|cust name|client|payer",
    "Amount": "amount|grand total|total|net payable|paid amount|total sales|amount paid|total amount",
    "Payment_Mode": "mode|paid|payment mode|payment method|pay type|paid via|mode of payment|pay mode",
    "Transaction_ID": "utr|utr number|transaction id|txn id|transaction ref|upi ref|reference no|txn ref",
    "Other": "subtotal|discount|tax|gst|balance|change|phone|address",
}


def norm(label):
    return re.sub(r'[\W_]+', ' ', label.lower()).strip()


SEED = {name: field for field, names in LABELS.items() for name in names.split('|')}


def pipeline(model=None):
    return make_pipeline(TfidfVectorizer(analyzer='char_wb', ngram_range=(2, 4)),
                         model if model is not None else LogisticRegression(C=8, max_iter=500))


def train(examples=None):
    labels = {**SEED, **(examples or {})}
    return pipeline().fit(list(labels), list(labels.values()))


def classify(label, model):
    key = norm(label)
    if key in SEED:
        return SEED[key]
    probabilities = model.predict_proba([key])[0]
    return model.classes_[probabilities.argmax()] if probabilities.max() >= .50 else 'Other'


def extract(text):
    rows = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        if re.fullmatch(r'\d{1,4}[-/]\d{1,2}[-/]\d{2,4}', line):
            rows.append(('Date', line))
            continue
        if re.fullmatch(r'(?:₹|INR|Rs\.?)\s*[\d,.]+', line, re.I):
            rows.append(('Amount', line))
            continue
        if line.lower() in ('cash', 'upi', 'card'):
            rows.append(('Mode', line))
            continue
        parts = re.split(r'\s*[:=]\s*', line, maxsplit=1)
        if len(parts) == 1:
            words = line.split()
            for i in range(len(words)-1, 0, -1):
                label = ' '.join(words[:i])
                if norm(label) in SEED:
                    parts = [label, ' '.join(words[i:])]
                    break
            else:
                parts = line.rsplit(None, 1) if re.search(r'\d', line) else [line]
        rows.append(tuple(parts) if len(parts) == 2 else ('Unlabelled', line))
    return rows


def validate(field, value):
    value = value.strip()
    if field == 'Amount':
        number = re.sub(r'^(?:₹|INR|Rs\.?)\s*', '', value, flags=re.I)
        if not re.fullmatch(r'(?:\d+|\d{1,3}(?:,\d{3})+|\d{1,2}(?:,\d{2})+,\d{3})(?:\.\d{1,2})?', number):
            raise ValueError('Check the INR amount and decimal places.')
        amount = Decimal(number.replace(',', ''))
        if not 0 < amount < 10**12:
            raise ValueError('Enter a positive sale below one trillion rupees.')
        return format(amount, '.2f')
    if field == 'Date':
        for fmt in ('%d/%m/%Y', '%d-%m-%Y', '%Y-%m-%d'):
            try:
                return datetime.strptime(value, fmt).date().isoformat()
            except ValueError:
                pass
        raise ValueError('Check the sale date. Use DD/MM/YYYY or YYYY-MM-DD.')
    return value
