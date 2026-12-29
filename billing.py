from pathlib import Path
from decimal import Decimal, ROUND_HALF_UP
import re, sqlite3, json, io
from difflib import get_close_matches
from openpyxl import Workbook, load_workbook
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from xml.sax.saxutils import escape
ROOT=Path(__file__).resolve().parent
MASTER=ROOT/'data/Utensil_Master.xlsx'
DB=ROOT/'data/bills.db'
SAMPLE=[('Steel plate',5,'plate,plates,steel plates,thali,थाली,प्लेट'),('Quarter plate',3,'quarter plates'),('Ceramic plate',10,'ceramic plates'),('Steel spoon',2,'spoon,spoons,चम्मच'),('Serving spoon',5,'serving spoons'),('Water glass',3,'glass,glasses,water glasses,गिलास'),('Tea cup',4,'cups,tea cups'),('Large patila',150,'large patila,large patilas'),('Small patila',80,'small patilas'),('Chafing dish',250,'chafing dishes'),('Water jug',20,'jugs'),('Gas bhatti',300,'gas bhattis')]
def money(v):
    d=Decimal(str(v))
    if not d.is_finite() or d<0: raise ValueError('Amounts must be finite and non-negative')
    return d.quantize(Decimal('.01'),rounding=ROUND_HALF_UP)
def norm(s): return ' '.join(str(s).casefold().strip().split())
def init():
    MASTER.parent.mkdir(exist_ok=True)
    if not MASTER.exists():
        w=Workbook(); s=w.active; s.title='Prices'; s.append(['Item','Rate (INR)','Aliases (comma separated)'])
        for row in SAMPLE:s.append(row)
        from openpyxl.styles import Font, PatternFill
        for c in s[1]:c.font=Font(bold=True,color='FFFFFF');c.fill=PatternFill('solid',fgColor='174C50')
        for col,width in [('A',26),('B',18),('C',65)]:s.column_dimensions[col].width=width
        s.freeze_panes='A2';s.auto_filter.ref=s.dimensions
        w.save(MASTER)
    with sqlite3.connect(DB) as c:c.execute('CREATE TABLE IF NOT EXISTS bills(id INTEGER PRIMARY KEY AUTOINCREMENT, party TEXT, date TEXT, payload TEXT)')
def load_master(source=MASTER):
    w=load_workbook(source,read_only=True,data_only=True); rates={}; aliases={}
    try:
        rows=w.active.values; header=next(rows)
        if tuple(header[:2])!=('Item','Rate (INR)'):raise ValueError('Expected Item and Rate (INR) headers')
        for row in rows:
            if not any(v is not None for v in row):continue
            name,rate=row[:2]; name=str(name or '').strip()
            if not name or name in rates:raise ValueError('Missing or duplicate item: '+name)
            rates[name]=money(rate)
            for a in [name]+str(row[2] or '').split(',') if len(row)>2 else [name]:
                if norm(a):aliases.setdefault(norm(a),set()).add(name)
        if not rates:raise ValueError('Master is empty')
        return rates,aliases
    finally:w.close()
def parse(text,aliases):
    out=[]
    for line in text.splitlines():
        line=line.strip()
        if not line:continue
        m=re.fullmatch(r'(\d+)\s*[xX×]?\s+(.+)',line)
        if m: qty,name=int(m[1]),m[2]
        else:
            m=re.fullmatch(r'(.+?)\s*[:=x×-]?\s+(\d+)',line)
            if not m:raise ValueError('Use quantity and item on each line: '+line)
            name,qty=m[1],int(m[2])
        if qty<=0:raise ValueError('Quantity must be positive: '+line)
        key=norm(name); exact=sorted(aliases.get(key,[])); suggestions=sorted({n for k in get_close_matches(key,list(aliases),n=4,cutoff=.45) for n in aliases[k]})
        out.append((qty,name,exact,suggestions))
    if not out:raise ValueError('Enter at least one item')
    return out
def totals(items,transport,discount,advance):
    subtotal=sum((money(i['rate'])*i['qty'] for i in items),Decimal(0)); total=subtotal+money(transport)-money(discount)
    if total<0:raise ValueError('Discount exceeds bill amount')
    return dict(subtotal=str(subtotal),total=str(total),balance=str(total-money(advance)))
def save_bill(data):
    with sqlite3.connect(DB) as c:
        cur=c.execute('INSERT INTO bills(party,date,payload) VALUES(?,?,?)',(data['party'],data['date'],json.dumps(data,ensure_ascii=False)));return cur.lastrowid
def history():
    with sqlite3.connect(DB) as c:return c.execute('SELECT id,party,date,payload FROM bills ORDER BY id DESC').fetchall()
def pdf(bid,d):
    buf=io.BytesIO(); styles=getSampleStyleSheet(); p=lambda x:Paragraph(escape(str(x)),styles['BodyText']); story=[Paragraph(escape(d['business']),styles['Title']),Paragraph('UTENSIL RENTAL BILL',styles['Heading2']),p(f'Bill #{bid:05d} | Date: {d["date"]}'),p('Party: '+d['party']),p('Phone: '+d['phone']),p('Address: '+d['address']),Spacer(1,16)]
    rows=[['Item','Qty','Rate (INR)','Amount (INR)']]+[[p(i['name']),str(i['qty']),f'{money(i["rate"]):,.2f}',f'{money(i["rate"])*i["qty"]:,.2f}'] for i in d['items']]
    t=Table(rows,colWidths=[235,55,90,100],repeatRows=1);t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#174C50')),('TEXTCOLOR',(0,0),(-1,0),colors.white),('FONTNAME',(0,0),(-1,0),'Helvetica-Bold'),('ALIGN',(1,1),(-1,-1),'RIGHT'),('VALIGN',(0,0),(-1,-1),'TOP'),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.whitesmoke,colors.white]),('BOTTOMPADDING',(0,0),(-1,-1),8),('TOPPADDING',(0,0),(-1,-1),8)]));story.extend([t,Spacer(1,16)])
    labels=[('Subtotal','subtotal'),('Transport','transport'),('Discount','discount'),('Grand total','total'),('Advance paid','advance'),('Balance due' if Decimal(d['balance'])>=0 else 'Excess advance','balance')]
    for label,key in labels:story.append(p(f'{label}: INR {abs(Decimal(d[key])):,.2f}'))
    story.extend([Spacer(1,20),p('Thank you for your business.')]);SimpleDocTemplate(buf,pagesize=A4,rightMargin=45,leftMargin=45).build(story);return buf.getvalue()

def update_bill(bid, data, expected_payload):
    """Update the original invoice, rejecting concurrent changes."""
    with sqlite3.connect(DB) as c:
        cur=c.execute('UPDATE bills SET party=?, date=?, payload=? WHERE id=? AND payload=?', (data['party'],data['date'],json.dumps(data,ensure_ascii=False),bid,expected_payload))
        if cur.rowcount != 1: raise ValueError('Bill changed elsewhere. Reopen it before saving.')
