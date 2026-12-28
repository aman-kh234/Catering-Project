# Catering Billing V5 — single-box voice typing

Install: `pip install -r requirements.txt` then `python -m streamlit run app.py`.
Configure OPENAI_API_KEY, OPENAI_MODEL and OPENAI_TRANSCRIBE_MODEL in Streamlit secrets as in the example. Never commit actual secrets.
Paste WhatsApp text in the single conversation box. Start and stop the microphone below it. Speech is transcribed and translated to English automatically, appended to the same editable box, and the recorder resets. Repeat as needed. Click Understand WhatsApp chat & match materials, review all items and prices, then save and download the bill.
Voice requires internet, API credits and microphone permission. Audio and transcript are sent to OpenAI. Translation and extraction can make mistakes. Ambiguous references require review. Keep your actual Excel master and existing database when upgrading. Cloud local storage is not durable. Sample rates are illustrative.
