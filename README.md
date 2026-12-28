# Catering Billing V3
Python 3.11/3.12. Run `python -m pip install -r requirements.txt` then `python -m streamlit run app.py`, or double-click START.bat on Windows.

AI is the default. Copy .streamlit/secrets.example.toml to .streamlit/secrets.toml and replace the placeholder with your own key, or enter the key in the app. For Streamlit Cloud, paste the TOML in app Settings > Secrets. Never commit real secrets. API usage is billed separately. Model configurable via OPENAI_MODEL.

Paste a WhatsApp conversation and click Understand WhatsApp & match materials. Shared quantities apply to each independent utensil; catalog bundles stay together. Review matches and warnings, select whether to override prices, enter party name, confirm and download PDF. Unknown items require a catalog match; add missing items to the Excel master first. The bundled workbook is illustrative; retain your actual master when upgrading. Existing local bills can be retained by keeping data/bills.db. Offline mode is basic and does not reliably interpret arbitrary chat or corrections.

Deploy app.py from GitHub with requirements.txt and data/Utensil_Master.xlsx. Streamlit Cloud local storage is not durable; do not rely on it for permanent bills or catalog edits. Restrict access to trusted users before entering customer data or using a server API key. PDF supports English text. AI calls and browser UI require live testing.
