import streamlit as st
from billing import *
from datetime import date
import os
from smart import extract, match
from voice import transcribe_english
import hashlib
st.set_page_config(page_title='Catering Billing',page_icon='🍽️',layout='wide')
init()
st.title('Catering rental billing V5')
new,master,old=st.tabs(['New bill','Price master','Bill history'])
with master:
    st.caption('Download, edit in Excel, then upload. Existing bills retain their original rates.')
    st.download_button('Download price master',MASTER.read_bytes(),MASTER.name)
    upload=st.file_uploader('Replace price master',type=['xlsx'])
    if st.button('Save uploaded master',disabled=upload is None):
        try:
            raw=upload.getvalue();load_master(io.BytesIO(raw));tmp=MASTER.with_suffix('.tmp');tmp.write_bytes(raw);tmp.replace(MASTER);st.session_state.pop('parsed',None);st.success('Master updated')
        except Exception as e:st.error(str(e))
    try:
        rates,aliases=load_master();st.dataframe([{'Item':k,'Rate (INR)':float(v)} for k,v in rates.items()],hide_index=True)
    except Exception as e:st.error(str(e));st.stop()
with new:
    business=st.text_input('Business name','My Catering & Utensil Rentals')
    a,b=st.columns(2)
    party=a.text_input('Party / customer name');phone=b.text_input('Phone');address=a.text_input('Address');day=b.date_input('Bill date',date.today())
    def config(key, default=''):
        try: return os.getenv(key) or st.secrets.get(key,default)
        except FileNotFoundError: return os.getenv(key) or default
    configured=config('OPENAI_API_KEY')
    ai=st.radio('Processing mode',['AI — intelligent WhatsApp processing','Offline — basic parsing'],horizontal=True).startswith('AI')
    api_key=configured or (st.text_input('OpenAI API key',type='password') if ai else '')
    if ai: st.caption('AI sends the pasted conversation and catalog to OpenAI. Remove unnecessary personal information. API charges may apply.')
    if ai and not api_key: st.info('Configure OPENAI_API_KEY in Streamlit Secrets or enter it above.')
    if 'whatsapp_chat' not in st.session_state:
        st.session_state.whatsapp_chat = ''
    if 'mic_version' not in st.session_state:
        st.session_state.mic_version = 0
    st.caption('Paste or type your WhatsApp chat. Record a voice command below; stopping the recording automatically translates and appends it to this same box. Audio is sent to OpenAI.')
    raw=st.text_area('WhatsApp conversation',key='whatsapp_chat',height=260)
    def append_voice():
        audio=st.session_state.get(f'mic_{st.session_state.mic_version}')
        if not audio or not api_key or not ai: return
        try:
            text=transcribe_english(audio,api_key,config('OPENAI_TRANSCRIBE_MODEL','gpt-4o-mini-transcribe'),config('OPENAI_MODEL','gpt-4.1-mini'),rates)
            previous=st.session_state.whatsapp_chat.rstrip()
            st.session_state.whatsapp_chat=(previous+'\n'+text).strip()
            st.session_state.pop('parsed',None)
            st.session_state.pop('saved',None)
            st.session_state.mic_version+=1
            st.session_state.voice_notice='Voice instruction added to WhatsApp conversation.'
        except Exception as e:
            st.session_state.voice_notice='Voice failed. Record again or use Retry: '+str(e)
    st.audio_input('🎙️ Speak to add text',key=f'mic_{st.session_state.mic_version}',on_change=append_voice,disabled=not ai or not api_key)
    if st.session_state.get('voice_notice'):
        st.info(st.session_state.voice_notice)
        if st.session_state.voice_notice.startswith('Voice failed'):
            st.button('Retry voice',on_click=append_voice)
    combined=raw
    if st.button('Understand WhatsApp chat & match materials',disabled=(ai and not api_key) or not raw.strip()):
        try:
            result=extract(combined,rates,aliases,api_key if ai else None,model=config('OPENAI_MODEL','gpt-4.1-mini'));
            if ai and not (api_key or os.getenv('OPENAI_API_KEY')):raise ValueError('Enter an API key or disable AI mode')
            if not result['items']:raise ValueError('No items found. Check the input.')
            st.session_state.result=result;st.session_state.parsed=[(r['qty'],r['name'],*match(r['name'],aliases)) for r in result['items']];st.session_state.source=combined;st.session_state.rev=st.session_state.get('rev',0)+1;st.session_state.pop('saved',None)
        except Exception as e:st.session_state.pop('parsed',None);st.error(str(e))
    if 'parsed' in st.session_state and st.session_state.source==combined:
        rev=st.session_state.rev; items=[]; unresolved=False; result=st.session_state.result
        for warning in result['warnings']:st.warning(warning)
        st.caption('Extracted order — one row per independent material')
        st.code('\n'.join(f"{r['qty']} {r['name']}" for r in result['items']),language=None)
        reviewed=st.checkbox('I reviewed all extracted items, quantities and warnings',key=f'review{rev}')
        override=st.radio('Do you want to change any rental prices for this party?', ['No — use Excel prices','Yes — customize prices'],index=int(any(r.get('rate') is not None for r in result['items'])),key=f'override{rev}')
        for idx,(qty,name,exact,suggestions) in enumerate(st.session_state.parsed):
            a,b,c,d=st.columns([3,1,2,2]);options=['Select item']+list(dict.fromkeys(suggestions+list(rates)));default=options.index(exact[0]) if len(exact)==1 and exact[0] in rates else 0
            chosen=a.selectbox(f'{name} (match)',options,index=default,key=f'm{rev}_{idx}')
            if chosen=='Select item':
                a.caption('Suggestions: '+(', '.join(suggestions) or 'None'));unresolved=True;continue
            q=b.number_input('Qty',min_value=1,value=qty,step=1,key=f'q{rev}_{idx}'); rate=rates[chosen]
            if override.startswith('Yes'):rate=money(c.number_input('Rate INR',min_value=0.0,value=float(result['items'][idx]['rate'] if result['items'][idx].get('rate') is not None else rate),step=.5,key=f'r{rev}_{idx}_{chosen}'))
            else:c.metric('Standard rate',f'₹{rate}')
            d.metric('Amount',f'₹{rate*q:,.2f}');items.append(dict(name=chosen,qty=q,rate=str(rate)))
        a,b,c=st.columns(3);transport=a.number_input('Transport INR',min_value=0.0,value=float(result['transport']),key=f't{rev}');discount=b.number_input('Discount INR',min_value=0.0,value=float(result['discount']),key=f'd{rev}');advance=c.number_input('Advance INR',min_value=0.0,value=float(result['advance']),key=f'a{rev}')
        try:
            sums=totals(items,transport,discount,advance);st.metric('Grand total',f'₹{Decimal(sums["total"]):,.2f}');st.metric('Balance due / excess if negative',f'₹{Decimal(sums["balance"]):,.2f}')
            data=dict(business=business,party=party,phone=phone,address=address,date=day.isoformat(),items=items,transport=str(money(transport)),discount=str(money(discount)),advance=str(money(advance)),**sums)
            if st.button('Confirm and save bill',type='primary',disabled=not reviewed or unresolved or not party.strip() or not business.strip() or not items or st.session_state.get('saved_data')==data):
                preview=pdf(0,data);bid=save_bill(data);st.session_state.saved=(bid,pdf(bid,data));st.session_state.saved_data=data
            if 'saved' in st.session_state and st.session_state.get('saved_data')==data:
                bid,content=st.session_state.saved;st.success(f'Bill #{bid:05d} saved');st.download_button('Download PDF bill',content,f'BILL-{bid:05d}.pdf','application/pdf')
        except ValueError as e:st.error(str(e))
    elif 'parsed' in st.session_state:st.info('Text or voice instructions changed. Match materials again before saving.')
with old:
    query=st.text_input('Search party or bill number')
    for bid,party,day,payload in history():
        if query.casefold() not in f'{bid:05d} {party}'.casefold():continue
        data=json.loads(payload)
        with st.expander(f'#{bid:05d} | {party} | {day} | INR {data["total"]}'):
            st.write('Balance:',data['balance']);st.dataframe(data['items']);st.download_button('Download PDF',pdf(bid,data),f'BILL-{bid:05d}.pdf','application/pdf',key=f'h{bid}')
