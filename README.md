# Finance Parser

Turn printed receipts, payment screenshots and handwritten notes into reviewed Excel sales records using OCR and machine learning.

A single-shop mini project for C-DAC PGCP-BDA. One image represents one transaction. The shopkeeper picks the worksheet and approves every row.

## Try it in two minutes

Use Python 3.12. The built-in example and pasted text work without OCR software.

```bash
git clone https://github.com/tn-cera/Finance_parser.git
cd Finance_parser
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

In Windows PowerShell, activate with ` .\.venv\Scripts\Activate.ps1` instead of the source command.

1. Keep **Practice** selected. Change the destination headers to `O_ID, Date, Buyer, Total, Pay_Type, UTR`.
2. Open **Demo**. Compare each suggested meaning with the original text. Change the destination dropdowns as needed.
3. Try typing `1O00` with the letter O into the total value. Approval stays disabled until you correct it.
4. Confirm the preview and click **Approve and save**. Open **Sales history** for the daily chart, updated Excel workbook and CSV of new rows.
5. Switch to **My sales** to start a separate ledger. Use the same original workbook, filename and worksheet each time. A changed file creates a separate ledger.

| O_ID | Date | Buyer | Total | Pay_Type | UTR |
|---|---|---|---:|---|---|
| 10245 | 2026-12-30 | Rahul Patil | 1000.00 | UPI | 746293801523 |

## From photo to spreadsheet

```mermaid
flowchart TD
    A[Select a worksheet] --> B{Receipt type}
    B -->|Printed or screenshot| C[Tesseract]
    B -->|Handwritten| D[OpenCV line crops and TrOCR]
    B -->|Paste| E[Editable text]
    C --> E
    D --> E
    E --> F[Classify labels and suggest columns]
    F --> G[Check date, amount and duplicates]
    G --> H[Review and approve]
    H --> I[Sales ledger and exports]
    H -->|Opt in| J[Remember corrected labels]
    J --> F
```

- **Printed receipts and payment screenshots** require Tesseract with English language data on PATH. On Ubuntu use `sudo apt install tesseract-ocr tesseract-ocr-eng`. Verify with `tesseract --version`.
- **English handwriting** is experimental. Run `python -m pip install -r handwriting.txt`. The first read downloads [TrOCR Small](https://huggingface.co/microsoft/trocr-small-handwritten). OpenCV separates horizontal lines, then PyTorch decodes each crop locally. Use a clear photo with separated lines on a light background.
- **Mixed forms** support repeated vertical crops. Choose the printed or handwritten reader for each selection. Results append to the text area. Correct or remove repeated lines before mapping.
- **Unlabelled notes** may need manual transcription. Add a missing field as `Date: 30/12/2026` or `Amount: 500`. Bare numbers require review. Mark irrelevant lines as **Other**. Editing source text resets individual field edits.

## What the model learns

[fields.py](fields.py) includes 56 curated aliases for seven classes. Known aliases use direct lookup. For unfamiliar labels the classifier uses character TF-IDF features of length 2–4 and logistic regression. Scores below 0.50 fall back to Other. This provisional cutoff is a review aid. The app never auto-approves a row.

Opting in saves label meanings and column choices for the current ledger and receipt type. The small classifier refits in memory using those examples. Corrected amounts do not retrain the handwriting model.

Run `python evaluate.py` to reproduce four-fold stratified cross-validation with seed 42. The vectorizer fits inside each fold. To log metrics locally, install MLflow and run `python evaluate.py --track`.

| Model | Accuracy | Macro F1 |
|---|---:|---:|
| Logistic regression | 0.804 | 0.786 |
| Linear SVM | 0.804 | 0.809 |
| Random forest | 0.768 | 0.783 |

Linear SVM scored highest on macro F1. Logistic regression supplies the probability estimates used for the review cutoff. These scores cover only the label classifier on a small vocabulary. They exclude OCR, alias lookup, the cutoff and end-to-end receipt accuracy. Real handwriting and unfamiliar shops need separate evaluation.

## Storage and limits

- SQLite stores approved rows locally in `sales.db`. Set `LEDGER_PATH` to change the location. For MySQL, create an empty database and set `MYSQL_DATABASE`, `MYSQL_USER`, `MYSQL_PASSWORD` and optionally `MYSQL_HOST` before startup. The account needs CREATE, INSERT and SELECT on that database.
- Use plain .xlsx worksheets with unique, non-empty headers in row one. Map a date and positive INR amount. Additional columns can remain blank. The workbook download appends approved rows to a copy. The chart and CSV include only app-approved rows. Advanced workbook features may be lost on export.
- Exact repeat uploads and mapped transaction references are checked within a ledger. Rephotographed receipts without a reference can slip through. Verify the actual payment separately. A screenshot cannot establish settlement.
- This is a local single-user tool without login or database encryption. The ledger stores approved values, receipt fingerprints and opted-in mappings. Keep it private. Use synthetic data for demonstrations.

## Tests and container

Run `python -m unittest -v` with MYSQL_DATABASE unset. Tests use temporary SQLite files. The printed-image test skips when Tesseract is missing. The suite does not download TrOCR weights or exercise MySQL.

For a local container with printed OCR, run the following commands. Handwriting dependencies are optional and excluded from this image.

```bash
docker build -t finance-parser .
docker run --rm -p 127.0.0.1:8501:8501 -v finance-data:/data finance-parser
```

Open [localhost:8501](http://localhost:8501).
