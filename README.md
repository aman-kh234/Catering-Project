# Catering rental billing
Install Python 3.11 or 3.12 from python.org (enable PATH). Extract the ZIP, then double-click START.bat. First startup requires internet for dependencies. Later the app runs locally. Alternatively: `python -m pip install -r requirements.txt` then `python -m streamlit run app.py --server.address 127.0.0.1`.

1. Open Price master, download the Excel workbook, replace sample prices and add items/aliases, save and upload it. Keep the headers unchanged. Use numeric rates, not formulas. Aliases are comma-separated; avoid overlapping aliases.
2. Open New bill, enter business/customer details and one material per line, e.g. `200 steel plates` or `steel plates 200`. Click Match materials. Confirm unknown/ambiguous names manually.
3. Select whether to customize rates. Overrides apply only to this bill. Rates are assumed per item per rental, not per day. Add transport, discount and advance if needed.
4. Confirm and save, then download PDF. Bill history allows re-download of saved bills with original prices. PDF is an ordinary rental bill, not a GST tax invoice. Use English/Latin text in PDF fields; Hindi aliases are supported for input matching but PDF font does not support Hindi.
5. Back up the data folder (Excel and SQLite database) regularly. Do not expose the local server to the internet; no authentication is included. Inventory/returns and WhatsApp integration are not included in this version; share downloaded PDFs manually.
