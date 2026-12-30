import streamlit as st
from billing import *
from datetime import date
import os
from smart import extract, match
from voice import transcribe_english
import hashlib
import pandas as pd
from price_store import Store, HEAD, excel, read_excel, validate
from datetime import datetime
import re
st.set_page_config(page_title='Catering Billing',page_icon='🍽️',layout='centered')
init()
st.markdown("""<style>
.block-container {max-width: 850px; padding-top: 2.5rem; padding-bottom: 6rem;}
.stButton button, .stDownloadButton button, .stFormSubmitButton button {min-height: 46px; width: 100%; border-radius: 12px;}
textarea, input {font-size: 16px !important;}
@media(max-width: 600px) {.block-container {padding-left: 1rem; padding-right: 1rem;} [data-testid="stHorizontalBlock"] {flex-wrap: wrap;} [data-testid="stColumn"] {min-width: 100% !important; flex: 1 1 100% !important;} }
</style>""", unsafe_allow_html=True)
st.title('M.K. Crockery Rental')
st.caption('Rental billing · V15')
def generate_bill_filename(party_name, bill_date, bill_no):
    party_name = re.sub(
        r'[<>:"/\\|?*]', '', str(party_name)
    ).strip()

    party_name = re.sub(r'\s+', '_', party_name)

    formatted_date = datetime.strptime(
        str(bill_date), "%Y-%m-%d"
    ).strftime("%d%b%Y").lower()

    return (
        f"{party_name}_{formatted_date}"
        f"_billno{int(bill_no):05d}.pdf"
    )
def discount_editor(prefix, mode='amount', value=0):
    if not st.checkbox(
        'Add discount',
        value=bool(float(value)),
        key=prefix + '_enabled'
    ):
        return 'amount', 0.0

    col1, col2 = st.columns([4, 1])

    with col2:
        selected = st.selectbox(
            'Type',
            ['amount', 'percent'],
            index=int(mode == 'percent'),
            format_func=lambda x: '%' if x == 'percent' else '₹',
            key=prefix + '_mode'
        )

    options = dict(
        min_value=0.0,
        value=float(value) if selected == mode else 0.0,
        step=0.5,
        key=prefix + '_' + selected
    )

    if selected == 'percent':
        options['max_value'] = 100.0

    with col1:
        entered = st.number_input(
            'Discount',
            **options
        )

    return selected, float(entered)

new,master,old=st.tabs(['New bill','Price master','History'])
with master:
    try:
        try: settings=dict(st.secrets)
        except FileNotFoundError: settings={}
        rental_store=Store(settings)
        break_store=Store(settings,breakage=True)
        rental_rows=rental_store.read(); break_rows=break_store.read()
        mode=st.radio("Price list",["Rental prices","Breakage prices"],horizontal=True)
        is_break=mode=="Breakage prices"
        store=break_store if is_break else rental_store
        rows=break_rows if is_break else rental_rows
        st.caption(f'{len(rows)} existing materials loaded. Aliases are optional.')
        if store.sheet is None: st.warning('Local Excel: cloud restarts may erase changes. Configure Google Sheets for durable storage.')
        else: st.success('Google Sheets connected')
        revision=st.session_state.get('master_revision',0)
        def commit_catalog(updated):
            store.save(updated)
            st.session_state.pop('parsed',None)
            st.session_state.master_revision=revision+1
            st.session_state.master_notice='Price master saved.'
            st.rerun()
        with st.expander('＋ Add new material', expanded=False):
            with st.form('add_material',clear_on_submit=True):
                name=st.text_input('Material name')
                price=st.number_input('Price (₹)',min_value=0.0,step=0.5)
                alias=st.text_input('Aliases (optional)')
                if st.form_submit_button('Add and save',type='primary'):
                    try: commit_catalog(rows+[dict(zip(HEAD,[name,price,alias]))])
                    except Exception as e: st.error(str(e))
        view=st.radio('Catalog view',['Mobile cards','Excel table'],horizontal=True)
        if view=='Mobile cards':
            search=st.text_input('Search existing materials')
            filtered=[(i,r) for i,r in enumerate(rows) if search.casefold() in (r[HEAD[0]]+' '+r[HEAD[2]]).casefold()]
            pages=max(1,(len(filtered)+19)//20)
            page=st.selectbox('Page',range(1,pages+1),key=f'page_{revision}_{search}') if pages>1 else 1
            for i,r in filtered[(page-1)*20:page*20]:
                with st.expander(f'{r[HEAD[0]]}  ·  ₹{r[HEAD[1]]:,.2f}'):
                    with st.form(f'edit_{mode}_{revision}_{i}'):
                        name=st.text_input('Material name',r[HEAD[0]])
                        price=st.number_input('Price (₹)',min_value=0.0,value=float(r[HEAD[1]]),step=0.5)
                        alias=st.text_input('Aliases (optional)',r[HEAD[2]])
                        delete=st.checkbox('Confirm removal of this material')
                        save=st.form_submit_button('Save material',type='primary')
                        remove=st.form_submit_button('Delete material')
                        if save or remove:
                            try:
                                updated=list(rows)
                                if remove:
                                    if not delete: raise ValueError('Tick confirm removal first.')
                                    updated.pop(i)
                                else: updated[i]=dict(zip(HEAD,[name,price,alias]))
                                commit_catalog(updated)
                            except Exception as e: st.error(str(e))
        else:
            with st.form('master_form'):
                edited=st.data_editor(pd.DataFrame(rows,columns=HEAD),num_rows='dynamic',hide_index=True,key=f'master_editor_{mode}_{revision}',column_config={HEAD[0]:st.column_config.TextColumn('Material name',required=True),HEAD[1]:st.column_config.NumberColumn('Price (INR)',min_value=0.0,step=0.5,required=True),HEAD[2]:st.column_config.TextColumn('Aliases (optional)')},use_container_width=True)
                if st.form_submit_button('Save all changes',type='primary'):
                    try: commit_catalog(edited.astype(object).where(pd.notna(edited),None).to_dict('records'))
                    except Exception as e: st.error(str(e))
        if st.session_state.pop('master_notice',None):st.success('Price master saved.')
        st.download_button('Download current Excel',excel(rows,is_break),store.path.name)
        with st.expander('Optional bulk Excel import'):
            upload=st.file_uploader('Replace price master',type=['xlsx'])
            if st.button('Save uploaded master',disabled=upload is None):
                try:
                    store.save(read_excel(io.BytesIO(upload.getvalue()),is_break));st.session_state.pop('parsed',None);st.session_state.master_revision=revision+1;st.rerun()
                except Exception as e:st.error(str(e))
        rates,aliases=load_master(io.BytesIO(excel(rental_rows)))
        break_rates,break_aliases=load_master(io.BytesIO(excel(break_rows))) if break_rows else ({},{})
    except Exception as e:st.error('Price master unavailable: '+str(e));st.stop()
def breakage_editor(initial,prefix):
    enabled=st.checkbox('Add breakage charges',value=bool(initial),key=prefix+'_enabled')
    if not enabled:return [],True
    with st.expander('Broken materials',expanded=True):
        if not break_rates:st.info('Add or import replacement prices in Price master → Breakage prices.')
        base=prefix+'_base'; revkey=prefix+'_rev'
        if base not in st.session_state:st.session_state[base]=list(initial)
        if revkey not in st.session_state:st.session_state[revkey]=0
        rev=st.session_state[revkey]
        grid=pd.DataFrame(st.session_state[base],columns=['name','qty','rate']).astype({'name':'string','qty':'Int64','rate':'float64'})
        grid.insert(0,'remove',False)
        edited=st.data_editor(grid,key=prefix+str(rev),hide_index=True,num_rows='fixed',column_config={'remove':st.column_config.CheckboxColumn('Delete'),'name':st.column_config.TextColumn('Material',disabled=True),'qty':st.column_config.NumberColumn('Broken qty',min_value=1,step=1),'rate':st.column_config.NumberColumn('Breakage rate',min_value=0.0)})
        out=[];valid=True
        for row in edited.to_dict('records'):
            try:
                if not row['name'] or int(row['qty'])!=row['qty'] or row['qty']<1:raise ValueError()
                out.append(dict(name=str(row['name']),qty=int(row['qty']),rate=str(money(row['rate']))))
            except Exception:valid=False
        if st.button('Delete selected broken items',key=prefix+'_del',disabled=not edited['remove'].fillna(False).any() or not valid):
            st.session_state[base]=[r for r,marked in zip(out,edited['remove']) if not marked];st.session_state[revkey]+=1;st.rerun()
        chosen=st.selectbox('Search broken material',[None]+list(break_rates),key=prefix+'_pick')
        qty=st.number_input('Broken quantity',min_value=1,step=1,key=prefix+'_qty')
        if st.button('Add broken item',key=prefix+'_add',disabled=chosen is None or not valid):
            st.session_state[base]=out+[dict(name=chosen,qty=int(qty),rate=str(break_rates[chosen]))];st.session_state[revkey]+=1;st.rerun()
        return out,valid

with new:
    business=BUSINESS
    a,b=st.columns(2)
    party=a.text_input('Party / customer name');phone='';address='';day=b.date_input('Bill date',date.today())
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
    attachments=st.file_uploader('📎 Attach utensil documents',type=['pdf','docx','doc','txt'],accept_multiple_files=True)
    combined=raw
    attachment_ok=True
    if attachments:
        try:
            from documents import read_document
            combined='\n'.join('Document: '+f.name+'\n'+read_document(f) for f in attachments)+'\nWhatsApp text and corrections:\n'+raw
        except Exception as e:
            attachment_ok=False;st.error(str(e))
    if st.button('Understand WhatsApp chat & match materials',disabled=(ai and not api_key) or not combined.strip() or not attachment_ok):
        try:
            result=extract(combined,rates,aliases,api_key if ai else None,model=config('OPENAI_MODEL','gpt-4.1-mini'),breakage_rates=break_rates);
            if ai and not (api_key or os.getenv('OPENAI_API_KEY')):raise ValueError('Enter an API key or disable AI mode')
            if not result['items'] and not result['breakage']:raise ValueError('No items found. Check the input.')
            st.session_state.result=result;st.session_state.parsed=[(r['qty'],r['name'],*match(r['name'],aliases)) for r in result['items']];st.session_state.source=combined;st.session_state.rev=st.session_state.get('rev',0)+1;st.session_state.pop('saved',None)
        except Exception as e:st.session_state.pop('parsed',None);st.error(str(e))
    if 'parsed' in st.session_state and st.session_state.source==combined:
        rev=st.session_state.rev; items=[]; unresolved=False; result=st.session_state.result
        for warning in result['warnings']:st.warning(warning)
        st.caption('Extracted order — one row per independent material')
        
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
        broken=[]
        for idx,row in enumerate(result.get('breakage',[])):
            exact,suggestions=match(row['name'],break_aliases)
            options=[None]+list(dict.fromkeys(suggestions+list(break_rates)))
            selected=st.selectbox('Match broken item: '+row['name'],options,index=options.index(exact[0]) if len(exact)==1 else 0,key=f'broken_match{rev}_{idx}')
            if selected is None:unresolved=True
            else:broken.append(dict(name=selected,qty=row['qty'],rate=str(break_rates[selected])))
        # Reinitialize the draft when AI match selections change.
        bkey=hashlib.sha256(repr(broken).encode()).hexdigest()[:12]
        broken,broken_valid=breakage_editor(broken,f'newbreak{rev}_{bkey}')
        kst=st.number_input('KST (INR)',min_value=0.0,value=float(result.get('kst',0)),key=f'kst{rev}') if st.checkbox('Add KST',value=bool(result.get('kst',0)),key=f'kc{rev}') else 0
        transport=st.number_input('To & fro (INR)',min_value=0.0,value=float(result['transport']),key=f't{rev}')
        discount_mode,discount_value=discount_editor(f'discount{rev}',value=result['discount'])
        advance=st.number_input('Advance paid (INR)',min_value=0.0,value=float(result['advance']),key=f'a{rev}') if st.checkbox('Add advance paid',value=bool(result['advance']),key=f'ac{rev}') else 0
        try:
            discount=discount_amount(items,transport,kst,broken,discount_mode,discount_value)
            sums=totals(items,transport,discount,advance,kst,broken);st.metric('Total',f'₹{Decimal(sums["balance"]):,.2f}')
            data=dict(business=business,party=party,phone=phone,address=address,date=day.isoformat(),items=items,breakage=broken,kst=str(money(kst)),transport=str(money(transport)),discount=str(money(discount)),discount_mode=discount_mode,discount_value=str(money(discount_value)),advance=str(money(advance)),**sums)
            if st.button('Confirm and save bill',type='primary',disabled=unresolved or not broken_valid or not party.strip() or not business.strip() or not (items or broken) or st.session_state.get('saved_data')==data):
                preview=pdf(0,data);bid=save_bill(data);st.session_state.saved=(bid,pdf(bid,data));st.session_state.saved_data=data
            if 'saved' in st.session_state and st.session_state.get('saved_data')==data:
                bid,content=st.session_state.saved;st.success(f'Bill #{bid:05d} saved');st.download_button('Download PDF bill',content,generate_bill_filename(data['party'], data['date'], bid),'application/pdf')
        except ValueError as e:st.error(str(e))
    elif 'parsed' in st.session_state:st.info('Text or voice instructions changed. Match materials again before saving.')
with old:
    query=st.text_input('Search party or bill number')
    if st.session_state.pop('history_notice',None): st.success('Bill updated. Download the revised PDF below.')
    import calendar
    records=history()
    years=sorted({r[2][:4] for r in records},reverse=True)
    year=st.selectbox('Year',['All years']+years)
    month=st.selectbox('Month',list(range(13)),format_func=lambda m: calendar.month_name[m] if m else 'All months')
    exact=st.date_input('Specific date',value=None)
    filtered=[r for r in records if query.casefold() in f'{r[0]:05d} {r[1]}'.casefold() and (year=='All years' or r[2][:4]==year) and (not month or r[2][5:7]==f'{month:02d}') and (exact is None or r[2]==exact.isoformat())]
    st.caption(f'{len(filtered)} matching bills')
    labels={r[0]:f'#{r[0]:05d} | {r[1]} | {r[2]}' for r in filtered}
    import hashlib
    scope=hashlib.sha256(repr(list(labels)).encode()).hexdigest()[:16]
    with st.expander('Delete bills',expanded=False):
        all_selected=st.checkbox('Select all matching bills',key='all_'+scope)
        selected=list(labels) if all_selected else st.multiselect('Select bills to delete',list(labels),format_func=lambda i:labels[i],key='delete_'+scope)
        if selected:
            st.warning(f'Permanently delete {len(selected)} selected bills?')
            selection_key=hashlib.sha256(repr(selected).encode()).hexdigest()[:16]
            confirmed=st.checkbox('Confirm permanent deletion',key='confirm_'+scope+selection_key)
            if st.button('Delete selected bills',disabled=not confirmed,key='execute_'+scope):
                try:
                    delete_bills([(r[0],r[3]) for r in filtered if r[0] in selected])
                    if st.session_state.get('history_open') in selected:
                        for k in ('history_open','history_draft','history_original'): st.session_state.pop(k,None)
                    if st.session_state.get('saved',(None,))[0] in selected:
                        for k in ('saved','saved_data'): st.session_state.pop(k,None)
                    st.session_state['deleted_notice']=len(selected)
                    st.rerun()
                except ValueError as e: st.error(str(e))
    if st.session_state.get('deleted_notice'): st.success(f"Deleted {st.session_state.pop('deleted_notice')} bills.")
    for bid,party,day,payload in filtered:
        data=json.loads(payload)
        with st.expander(f'#{bid:05d} | {party} | {day} | INR {data["balance"]}', expanded=st.session_state.get('history_open')==bid):
            editing=st.session_state.get('history_open')==bid and 'history_draft' in st.session_state
            if not editing:
                st.write('Total:',data['balance'])
                st.dataframe(data['items'],hide_index=True)
                if data.get('breakage'):
                    st.write('Breakage charges');st.dataframe(data['breakage'],hide_index=True)
                st.download_button('Download saved PDF',pdf(bid,data),generate_bill_filename(data['party'], data['date'], bid),'application/pdf',key=f'h{bid}')
                if st.button('Edit bill',key=f'editbill{bid}'):
                    st.session_state.history_open=bid
                    st.session_state.history_draft=json.loads(payload)
                    st.session_state.history_original=payload
                    st.session_state.history_rev=st.session_state.get('history_rev',0)+1
                    st.rerun()
                continue
            draft=st.session_state.history_draft
            prefix=f'hist_{bid}_{st.session_state.history_rev}'
            st.caption('Tap any cell to edit. Use the + control to add a blank row, or select a material below. Tick the visible Delete checkboxes, then press Delete selected rows.')
            # Keep the editor input stable across reruns; its returned value is the draft.
            base_key=prefix+'_base'
            if base_key not in st.session_state:
                st.session_state[base_key]=pd.DataFrame(draft['items'],columns=['name','qty','rate']).astype({'name':'string','qty':'Int64','rate':'float64'})
            select_all=st.checkbox('Select all rows for deletion',key=prefix+'_all')
            grid=st.session_state[base_key].copy()
            grid.insert(0,'remove',False)
            edited=st.data_editor(grid,key=prefix+'_grid',hide_index=True,num_rows='dynamic',use_container_width=True,column_config={
                'remove':st.column_config.CheckboxColumn('Delete',default=False,width='small'),
                'name':st.column_config.TextColumn('Material',required=True,width='large'),
                'qty':st.column_config.NumberColumn('Qty',min_value=1,step=1,required=True,format='%d'),
                'rate':st.column_config.NumberColumn('Rate (INR)',min_value=0.0,required=True,format='%.2f')})
            marked=edited['remove'].fillna(False).astype(bool)
            if select_all: marked[:]=True
            count=int(marked.sum())
            st.caption(f'{count} rows selected for deletion')
            if st.button(f'Delete selected rows ({count})',key=prefix+'_delete',disabled=count==0):
                remaining=edited.loc[~marked,['name','qty','rate']].reset_index(drop=True)
                st.session_state.history_rev+=1
                next_prefix=f'hist_{bid}_{st.session_state.history_rev}'
                st.session_state[next_prefix+'_base']=remaining
                st.rerun()
            from math import isfinite
            valid_rows=True
            new_items=[]
            for row in edited.to_dict('records'):
                try:
                    name=str(row['name']).strip() if pd.notna(row['name']) else ''
                    qty=float(row['qty']); rate=float(row['rate'])
                    if not name or not isfinite(qty) or not qty.is_integer() or qty<1 or not isfinite(rate) or rate<0: raise ValueError()
                    new_items.append(dict(name=name,qty=int(qty),rate=str(money(rate))))
                except (ValueError,TypeError,OverflowError): valid_rows=False
            if valid_rows: draft['items']=new_items
            else: st.warning('Complete all material names, quantities and rates before saving or adding catalog items.')
            st.markdown('**Find an existing bill item**')
            term=st.text_input('Search bill materials',key=prefix+'_find')
            if term.strip():
                matches=[(i,r) for i,r in enumerate(new_items) if term.casefold() in r['name'].casefold()]
                if not matches: st.info('No matching bill items.')
                else:
                    idx=st.selectbox('Choose item to edit',[i for i,r in matches],format_func=lambda i:f"Row {i+1}: {new_items[i]['name']}",key=prefix+'_pick')
                    item=new_items[idx]
                    with st.form(prefix+'_quick_'+str(idx)):
                        q=st.number_input('Quantity',min_value=1,value=item['qty'],step=1)
                        r=st.number_input('Rate (INR)',min_value=0.0,value=float(item['rate']))
                        if st.form_submit_button('Apply item changes',disabled=not valid_rows):
                            draft['items'][idx].update(qty=int(q),rate=str(money(r)))
                            st.session_state.history_rev+=1;st.rerun()
            st.markdown('**Add forgotten material**')
            selected=st.selectbox('Search Price Master and select material',[None]+list(rates),format_func=lambda x:x if x is not None else 'Type to search materials',key=prefix+'_select')
            add_qty=st.number_input('Quantity to add',min_value=1,value=1,step=1,key=prefix+'_addqty')
            if st.button('Add row',key=prefix+'_add',disabled=selected is None or not valid_rows):
                draft['items'].append(dict(name=selected,qty=int(add_qty),rate=str(rates[selected])))
                st.session_state.history_rev+=1;st.rerun()
            for field,label in [('party','Customer name')]:
                draft[field]=st.text_input(label,draft[field],key=f'{prefix}_{field}')
            draft['date']=st.date_input('Bill date',date.fromisoformat(draft['date']),key=prefix+'_date').isoformat()
            for field,label in [('kst','KST INR'),('transport','To & fro INR'),('advance','Advance paid INR')]:
                enabled=field not in ('kst','discount','advance') or st.checkbox('Add '+label.replace(' INR','').lower(),value=bool(float(draft.get(field,0))),key=f'{prefix}_{field}_enabled')
                draft[field]=str(money(st.number_input(label,min_value=0.0,value=float(draft.get(field,0)),key=f'{prefix}_{field}'))) if enabled else '0.00'
            draft['breakage'],broken_valid=breakage_editor(draft.get('breakage',[]),f'histbreak_{bid}_{st.session_state.history_rev}')
            discount_mode,discount_value=discount_editor(prefix+'_discount',draft.get('discount_mode','amount'),draft.get('discount_value',draft.get('discount',0)))
            try:
                draft['discount_mode']=discount_mode
                draft['discount_value']=str(money(discount_value))
                draft['discount']=str(discount_amount(draft['items'],draft['transport'],draft.get('kst',0),draft['breakage'],discount_mode,discount_value))
                draft.update(totals(draft['items'],draft['transport'],draft['discount'],draft['advance'],draft.get('kst',0),draft['breakage']))
                st.metric('Updated total (last valid rows)' if not valid_rows else 'Updated total',f'₹{Decimal(draft["balance"]):,.2f}')

                valid=valid_rows and broken_valid and bool(draft['items'] and draft['party'].strip()  and all(i['name'].strip() for i in draft['items']))
                if st.button('Save changes to original bill',type='primary',key=prefix+'_save',disabled=not valid):
                    pdf(bid,draft)
                    update_bill(bid,draft,st.session_state.history_original)
                    st.session_state.pop('history_draft',None)
                    st.session_state.pop('saved',None);st.session_state.pop('saved_data',None)
                    st.session_state.history_notice=True;st.rerun()
            except Exception as e:st.error(str(e))
            if st.button('Cancel editing',key=prefix+'_cancel'):
                st.session_state.pop('history_draft',None);st.rerun()
