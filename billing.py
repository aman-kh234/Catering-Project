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
def discount_amount(items, transport, kst, breakage, mode, value):
    value = money(value)
    if mode == 'percent':
        if value > 100:
            raise ValueError('Discount percentage cannot exceed 100')
        gross = sum((money(i['rate'])*i['qty'] for i in list(items)+list(breakage)), Decimal(0)) + money(kst) + money(transport)
        return money(gross * value / 100)
    return value

def totals(items,transport,discount,advance,kst=0,breakage=()):
    subtotal=sum((money(i['rate'])*i['qty'] for i in list(items)+list(breakage)),Decimal(0)); total=subtotal+money(kst)+money(transport)-money(discount)
    if total<0:raise ValueError('Discount exceeds bill amount')
    return dict(subtotal=str(subtotal),total=str(total),balance=str(total-money(advance)))
def save_bill(data):
    with sqlite3.connect(DB) as c:
        cur=c.execute('INSERT INTO bills(party,date,payload) VALUES(?,?,?)',(data['party'],data['date'],json.dumps(data,ensure_ascii=False)));return cur.lastrowid
def history():
    with sqlite3.connect(DB) as c:return c.execute('SELECT id,party,date,payload FROM bills ORDER BY id DESC').fetchall()
BUSINESS='M.K. CROCKERY RENTAL'
BUSINESS_ADDRESS='11, Balola, Bandhwari, Gurugram, Haryana - 122003'
def priority(item):
    n=norm(item['name'])
    if re.search(r'chaf+ing|chaff?ing',n): return 0
    if re.search(r'quarter|quater|qtr',n): return 2
    if re.search(r'plate|thali',n) and 'platter' not in n: return 1
    if re.search(r'katori|curry bowl',n): return 3
    return 4

def pdf(bid,d):
    from reportlab.lib.pagesizes import A3
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.platypus import PageBreak
    final=Decimal(totals(d['items'],d.get('transport',0),d.get('discount',0),d.get('advance',0),d.get('kst',0),d.get('breakage',[]))['balance'])
    entries=[('Rental',i) for i in sorted(d['items'],key=priority)]+[('Breakage charges',i) for i in sorted(d.get('breakage',[]),key=priority)]
    def build(page,fs,chunk):
        w,h=page; margin=30; width=w-2*margin-12
        body=ParagraphStyle('body',fontName='Helvetica',fontSize=fs,leading=fs+2)
        center=ParagraphStyle('center',parent=body,alignment=1)
        title=ParagraphStyle('title',parent=center,fontName='Helvetica-Bold',fontSize=23,leading=28)
        def p(v):return Paragraph(escape(str(v)),body)
        def header():
            from datetime import date

            try:
                display_date = date.fromisoformat(
                    str(d['date'])
                ).strftime('%d/%m/%Y')
            except ValueError:
                display_date = str(d['date'])

            right = ParagraphStyle(
                'right', parent=body, alignment=2
            )

            t = Table([
                [Paragraph(BUSINESS, title), ''],
                [Paragraph(BUSINESS_ADDRESS, center), ''],
                [
                    p(f'Bill No.: {bid:05d}'),
                    Paragraph(
                        escape('Date: ' + display_date),
                        right
                    )
                ],
                [p('M/s: ' + d['party']), '']
            ], colWidths=[width / 2, width / 2])

            t.setStyle(TableStyle([
                ('SPAN', (0, 0), (1, 0)),
                ('SPAN', (0, 1), (1, 1)),
                ('SPAN', (0, 3), (1, 3)),
                ('BOX', (0, 0), (-1, -1), .7, colors.black),
                ('LINEBELOW', (0, 1), (-1, 1), .7, colors.black),
                ('LINEBELOW', (0, 2), (-1, 2), .7, colors.black),
                ('TOPPADDING', (0, 0), (-1, -1), 5),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 5)
            ]))

            return [t]
        widths=[width*x for x in (.08,.48,.10,.16,.18)]
        def table(rows,summary=False):
            t=Table(rows,colWidths=widths if not summary else [width-widths[-1],widths[-1]])
            style=[('BOX',(0,0),(-1,-1),.7,colors.black),('LINEAFTER',(0,0),(-2,-1),.5,colors.black),('FONTSIZE',(0,0),(-1,-1),fs),('LEADING',(0,0),(-1,-1),fs+2),('VALIGN',(0,0),(-1,-1),'TOP'),('TOPPADDING',(0,0),(-1,-1),2),('BOTTOMPADDING',(0,0),(-1,-1),2),('ALIGN',(1 if summary else 2,0),(-1,-1),'RIGHT')]
            if summary:style += [('LINEABOVE',(0,-1),(-1,-1),.8,colors.black),('FONTNAME',(0,-1),(-1,-1),'Helvetica-Bold')]
            else:style += [('BACKGROUND',(0,0),(-1,0),colors.HexColor('#EEDB89')),('LINEBELOW',(0,0),(-1,0),.7,colors.black),('FONTNAME',(0,0),(-1,0),'Helvetica-Bold')]
            t.setStyle(TableStyle(style));return t
        def content(part,last):
            story=header()
            for section in ('Rental','Breakage charges'):
                group=[i for label,i in part if label==section]
                if not group:continue
                if section != 'Rental':
                    band = Table(
                        [[Paragraph('<b>BREAKAGE CHARGES</b>', center)]],
                        colWidths=[width]
                    )

                    band.setStyle(TableStyle([
                        ('BOX', (0, 0), (-1, -1), .7, colors.black),
                        ('BACKGROUND', (0, 0), (-1, -1),
                        colors.HexColor('#EEDB89'))
                    ]))

                    story.append(band)
                story.append(table([['No.','Description of goods','Qty','Rate (Rs.)','Amount (Rs.)']]+[[str(n),p(i['name']),str(i['qty']),f'{money(i["rate"]):,.2f}',f'{money(i["rate"])*i["qty"]:,.2f}'] for n,i in enumerate(group,1)]))
            if last:
                sums=[]
                for label,key,sign in [('KST','kst',1),('To & fro','transport',1),('Discount','discount',-1),('Advance Paid','advance',-1)]:
                    v=money(d.get(key,0))
                    if key == 'discount' and d.get('discount_mode') == 'percent':
                        label = f"Discount ({money(d.get('discount_value',0)):g}%)"
                    if v:sums.append([label,f'{sign*v:,.2f}'])
                sums.append(['Total',f'Rs. {final:,.2f}']);story.extend([table(sums,True),Spacer(1,9),Paragraph('<i>Thank you for your business!</i>',center)])
            return story
        def fits(story):return sum(x.wrap(width,h)[1] for x in story)<=h-2*margin-14
        if len(entries)<=70 and fits(content(entries,True)):return content(entries,True)
        if not chunk:return None
        rest=list(entries); story=[]
        while rest:
            n=min(70,len(rest))
            while n and not fits(content(rest[:n],n==len(rest))):n-=1
            if not n:raise ValueError('A material description is too long to fit on a page.')
            if story:story.append(PageBreak())
            story.extend(content(rest[:n],n==len(rest)));rest=rest[n:]
        return story or content([],True)
    for page,fs in [(A4,11),(A4,10),(A3,11),(A3,10)]:
        story=build(page,fs,False)
        if story is not None:break
    else:page=A4;story=build(page,11,True)
    def frame(c,doc):
        w,h=page;c.setFillColor(colors.HexColor('#FFF3B5'));c.rect(0,0,w,h,fill=1,stroke=0);c.setStrokeColor(colors.black);c.setLineWidth(1.2);c.roundRect(18,18,w-36,h-36,6,stroke=1,fill=0)
    buf=io.BytesIO();SimpleDocTemplate(buf,pagesize=page,rightMargin=30,leftMargin=30,topMargin=30,bottomMargin=30).build(story,onFirstPage=frame,onLaterPages=frame);return buf.getvalue()

def update_bill(bid, data, expected_payload):
    """Update the original invoice, rejecting concurrent changes."""
    with sqlite3.connect(DB) as c:
        cur=c.execute('UPDATE bills SET party=?, date=?, payload=? WHERE id=? AND payload=?', (data['party'],data['date'],json.dumps(data,ensure_ascii=False),bid,expected_payload))
        if cur.rowcount != 1: raise ValueError('Bill changed elsewhere. Reopen it before saving.')


def delete_bills(records):
    """Atomically delete selected bills, rejecting stale records."""
    with sqlite3.connect(DB) as c:
        for bid,payload in records:
            cur=c.execute('DELETE FROM bills WHERE id=? AND payload=?',(bid,payload))
            if cur.rowcount!=1: raise ValueError('A selected bill changed. Refresh and select again.')
