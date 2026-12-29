"""Editable catalog with optional persistent Google Sheets storage."""
import io
from billing import MASTER, money, norm, load_master
from openpyxl import Workbook, load_workbook
HEAD=['Item','Rate (INR)','Aliases (comma separated)']
def validate(rows, allow_empty=False):
    out=[]; seen=set()
    for row in rows:
        name=str(row.get(HEAD[0]) or '').strip(); rate=row.get(HEAD[1]); alias=str(row.get(HEAD[2]) or '').strip()
        if not name and rate is None and not alias: continue
        if not name or norm(name) in seen: raise ValueError('Missing or duplicate material: '+name)
        if rate is None: raise ValueError('Enter a rate for '+name)
        out.append({HEAD[0]:name,HEAD[1]:float(money(rate)),HEAD[2]:alias});seen.add(norm(name))
    if not out and not allow_empty: raise ValueError('Add at least one material.')
    return out

def excel(rows, allow_empty=False):
    w=Workbook(); s=w.active;s.title='Prices';s.append(HEAD)
    for r in validate(rows, allow_empty):s.append([r[k] for k in HEAD])
    s.freeze_panes='A2';s.auto_filter.ref=s.dimensions
    for c,width in zip('ABC',[40,18,65]):s.column_dimensions[c].width=width
    b=io.BytesIO();w.save(b);return b.getvalue()

def read_excel(source, allow_empty=False):
    w=load_workbook(source,read_only=True,data_only=True)
    try:
        values=list(w.active.values)
        if not values or list(values[0][:2])!=HEAD[:2]: raise ValueError("Expected Item and Rate (INR) headers")
        return validate([dict(zip(HEAD,r)) for r in values[1:] if any(v is not None for v in r)], allow_empty)
    finally:w.close()

class Store:
    def __init__(self,secrets,breakage=False):
        self.breakage=breakage
        self.path=MASTER.with_name("Breakage_Master.xlsx") if breakage else MASTER
        self.sheet=None
        if secrets.get('GOOGLE_SHEET_ID'):
            import gspread
            client=gspread.service_account_from_dict(dict(secrets['gcp_service_account']))
            book=client.open_by_key(secrets['GOOGLE_SHEET_ID'])
            name=secrets.get('GOOGLE_BREAKAGE_WORKSHEET','Breakage') if breakage else secrets.get('GOOGLE_WORKSHEET','Prices')
            try: self.sheet=book.worksheet(name)
            except gspread.WorksheetNotFound:
                if not breakage: raise
                self.sheet=book.add_worksheet(title=name,rows=1000,cols=3)
    def read(self):
        if self.sheet is None:return read_excel(self.path,self.breakage) if self.path.exists() else []
        values=self.sheet.get_all_values()
        if not values or (len(values)==1 and values[0][:2]==HEAD[:2]):
            rows=read_excel(self.path,self.breakage) if self.path.exists() else []
            self.save(rows)
            return rows
        if values[0][:2]!=HEAD[:2]:raise ValueError('Google sheet must have Item and Rate (INR) headers')
        return validate([dict(zip(HEAD,[r[0],r[1] if len(r)>1 and r[1] else None,r[2] if len(r)>2 else ''])) for r in values[1:] if any(r)],self.breakage)
    def save(self,rows):
        rows=validate(rows,self.breakage)
        if self.sheet is None:
            tmp=self.path.with_suffix('.tmp');tmp.write_bytes(excel(rows,self.breakage));tmp.replace(self.path)
        else:
            values=[HEAD]+[[r[k] for k in HEAD] for r in rows]
            old=len(self.sheet.get_all_values());values += [['','',''] for _ in range(max(0,old-len(values)))]
            if len(values)>self.sheet.row_count:self.sheet.add_rows(len(values)-self.sheet.row_count)
            self.sheet.update(values=values,range_name='A1',value_input_option='RAW')
