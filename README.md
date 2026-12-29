# V7 mobile-first update

Mobile cards are the default in Prices; expand a material to edit or delete it. Add new materials using the Add form. Excel table mode remains available. Existing workbook rows are loaded automatically. An empty configured Google worksheet is seeded from the workbook once; nonempty sheets remain authoritative. Preserve your real workbook when upgrading; the bundled workbook is sample data. Navigation uses top tabs, not a fixed bottom bar.

# Catering Billing V5 — single-box voice typing

Install: `pip install -r requirements.txt` then `python -m streamlit run app.py`.
Configure OPENAI_API_KEY, OPENAI_MODEL and OPENAI_TRANSCRIBE_MODEL in Streamlit secrets as in the example. Never commit actual secrets.
Paste WhatsApp text in the single conversation box. Start and stop the microphone below it. Speech is transcribed and translated to English automatically, appended to the same editable box, and the recorder resets. Repeat as needed. Click Understand WhatsApp chat & match materials, review all items and prices, then save and download the bill.
Voice requires internet, API credits and microphone permission. Audio and transcript are sent to OpenAI. Translation and extraction can make mistakes. Ambiguous references require review. Keep your actual Excel master and existing database when upgrading. Cloud local storage is not durable. Sample rates are illustrative.

## V6 editable price master
Open Price master, edit cells or use the + row control, then Save price master. Only name and nonnegative price are required. Aliases are optional. Download Excel whenever desired. Local mode writes the existing Excel file; Streamlit Cloud local files are not durable.

### Permanent Google Sheets storage (recommended for Streamlit Cloud)
1. Create a private Google Sheet with a worksheet named Prices. Leave it empty to seed automatically from the existing Excel on first access, or import your existing Excel into it.
2. In Google Cloud Console create a project, enable Google Sheets API and Google Drive API, create a service account and download its JSON key.
3. Share the spreadsheet with the service account client_email as Editor.
4. In Streamlit Secrets, add GOOGLE_SHEET_ID (the ID between /d/ and /edit in the sheet URL) and GOOGLE_WORKSHEET = "Prices" at the top level. Add a [gcp_service_account] TOML section containing the service account JSON fields (private_key must preserve newlines). Keep existing OpenAI settings at the top level. Never commit credentials.
5. Restart the app and verify the connected message. Verify the imported catalog. Subsequent bills use the latest sheet values. Avoid simultaneous edits by multiple users; saving replaces the catalog rows. Bill history still uses the original local SQLite database, which is not durable on Streamlit Cloud.

## V8: Edit saved bills
Open History, expand a bill, tap Edit bill. Edit rows, add catalog items, remove rows, or change customer details, transport, discount and advance. Save changes to original bill, then download saved PDF. Bill number is retained. Back up data/bills.db before upgrading. Local SQLite is not durable on Streamlit Cloud. Existing downloaded PDFs are not changed automatically.

## V9: Inline history editing
Edit bill replaces the read-only table with an editable grid. Search bill materials for quick quantity/rate edits, or search Price Master to add a forgotten item. Save the original bill before downloading the revised PDF.

## V11: Visible deletion checkboxes
Open History, choose Edit bill, tick the Delete column or Select all rows for deletion, then press Delete selected rows. Changes remain a draft until Save changes to original bill. Cancel editing discards them. Download the saved PDF after saving. At least one valid material must remain to save.

## V11
Removed the mandatory extracted-items review checkbox. Warnings and unresolved-item validation remain; history row deletion checkboxes are unchanged.
