import streamlit as st
from billing import *
from datetime import date
st.set_page_config(page_title='Catering Billing',page_icon='🍽️',layout='wide')
init()
st.title('Catering rental billing')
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
    raw=st.text_area('Rented materials — one item per line', '200 steel plates\n100 quarter plates\n250 spoons\n200 water glasses\n5 large patila',height=180)
    if st.button('Match materials'):
        try:
            st.session_state.parsed=parse(raw,aliases);st.session_state.source=raw;st.session_state.rev=st.session_state.get('rev',0)+1;st.session_state.pop('saved',None)
        except ValueError as e:st.session_state.pop('parsed',None);st.error(str(e))
    if 'parsed' in st.session_state and st.session_state.source==raw:
        rev=st.session_state.rev; items=[]; unresolved=False
        override=st.radio('Do you want to change any rental prices for this party?', ['No — use Excel prices','Yes — customize prices'])
        for idx,(qty,name,exact,suggestions) in enumerate(st.session_state.parsed):
            a,b,c,d=st.columns([3,1,2,2]);options=['Select item']+list(rates);default=options.index(exact[0]) if len(exact)==1 and exact[0] in rates else 0
            chosen=a.selectbox(f'{name} (match)',options,index=default,key=f'm{rev}_{idx}')
            if chosen=='Select item':
                a.caption('Suggestions: '+(', '.join(suggestions) or 'None'));unresolved=True;continue
            q=b.number_input('Qty',min_value=1,value=qty,step=1,key=f'q{rev}_{idx}'); rate=rates[chosen]
            if override.startswith('Yes'):rate=money(c.number_input('Rate INR',min_value=0.0,value=float(rate),step=.5,key=f'r{rev}_{idx}_{chosen}'))
            else:c.metric('Standard rate',f'₹{rate}')
            d.metric('Amount',f'₹{rate*q:,.2f}');items.append(dict(name=chosen,qty=q,rate=str(rate)))
        a,b,c=st.columns(3);transport=a.number_input('Transport INR',min_value=0.0);discount=b.number_input('Discount INR',min_value=0.0);advance=c.number_input('Advance INR',min_value=0.0)
        try:
            sums=totals(items,transport,discount,advance);st.metric('Grand total',f'₹{Decimal(sums["total"]):,.2f}');st.metric('Balance due / excess if negative',f'₹{Decimal(sums["balance"]):,.2f}')
            data=dict(business=business,party=party,phone=phone,address=address,date=day.isoformat(),items=items,transport=str(money(transport)),discount=str(money(discount)),advance=str(money(advance)),**sums)
            if st.button('Confirm and save bill',type='primary',disabled=unresolved or not party.strip() or not business.strip() or not items or st.session_state.get('saved_data')==data):
                preview=pdf(0,data);bid=save_bill(data);st.session_state.saved=(bid,pdf(bid,data));st.session_state.saved_data=data
            if 'saved' in st.session_state and st.session_state.get('saved_data')==data:
                bid,content=st.session_state.saved;st.success(f'Bill #{bid:05d} saved');st.download_button('Download PDF bill',content,f'BILL-{bid:05d}.pdf','application/pdf')
        except ValueError as e:st.error(str(e))
    elif 'parsed' in st.session_state:st.info('Material list changed. Match materials again.')
with old:
    query=st.text_input('Search party or bill number')
    for bid,party,day,payload in history():
        if query.casefold() not in f'{bid:05d} {party}'.casefold():continue
        data=json.loads(payload)
        with st.expander(f'#{bid:05d} | {party} | {day} | INR {data["total"]}'):
            st.write('Balance:',data['balance']);st.dataframe(data['items']);st.download_button('Download PDF',pdf(bid,data),f'BILL-{bid:05d}.pdf','application/pdf',key=f'h{bid}')
