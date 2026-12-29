import io, pathlib, subprocess, tempfile, shutil

def read_document(upload):
    data=upload.getvalue(); ext=pathlib.Path(upload.name).suffix.lower()
    if len(data)>15*1024*1024: raise ValueError('Document exceeds 15 MB: '+upload.name)
    if ext=='.pdf':
        from pypdf import PdfReader
        reader=PdfReader(io.BytesIO(data)); pages=[p.extract_text() or '' for p in reader.pages]
        if any(not p.strip() for p in pages): raise ValueError('PDF contains pages without selectable text. Please upload a text PDF or paste the missing content.')
        text='\n'.join(pages)
    elif ext=='.docx':
        from docx import Document
        from docx.table import Table
        from docx.text.paragraph import Paragraph
        doc=Document(io.BytesIO(data)); parts=[]
        for el in doc.element.body:
            if el.tag.endswith('}p'): parts.append(Paragraph(el,doc).text)
            elif el.tag.endswith('}tbl'): parts.extend(' | '.join(c.text for c in r.cells) for r in Table(el,doc).rows)
        text='\n'.join(parts)
    elif ext=='.doc':
        if not shutil.which('antiword'): raise ValueError('Legacy DOC requires antiword; save as DOCX or PDF instead.')
        with tempfile.TemporaryDirectory() as tmp:
            path=pathlib.Path(tmp)/'input.doc';path.write_bytes(data);text=subprocess.check_output(['antiword',str(path)],timeout=20).decode('utf-8',errors='replace')
    elif ext=='.txt': text=data.decode('utf-8-sig')
    else: raise ValueError('Unsupported document type')
    if not text.strip(): raise ValueError('No readable text in '+upload.name)
    if len(text)>100000: raise ValueError('Document too long; split into smaller files.')
    return text
