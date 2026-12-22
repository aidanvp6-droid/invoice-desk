"""Supervised key classification and explicit matching controls for single-line invoices."""
from datetime import date
from difflib import SequenceMatcher
from decimal import Decimal
from functools import lru_cache
from io import BytesIO
import re
import os
for key in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS'):
    os.environ[key]='1'
from pypdf import PdfReader
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline

ALIASES={
    'vendor':['Supplier','Vendor','Sold by','Supplier name','Bill from','Vendor company'],
    'invoice':['Invoice number','Invoice ID','Inv no','Invoice ref','Invoice #','Inv number'],
    'po':['PO number','Purchase order','PO ref','PO #','Purchase order ID','Order reference'],
    'date':['Invoice date','Issue date','Issued on','Billed on','Date issued','Date'],
    'sku':['Product SKU','SKU','Item code','Product ID','Stock code','Item SKU'],
    'qty':['Quantity','Units','Qty','Units billed','Qty billed','Quantity invoiced'],
    'price':['Unit price','Unit cost','Rate per unit','Unit rate','Price each','Cost each'],
    'total':['Amount due','Total due','Grand total','Invoice total','Balance due','Total amount'],
    'ignore':['Customer','Terms','Bill to','Contact','Reference only','Due date','Phone','Payment terms',
              'Buyer','Currency','Tax ID','Notes','Delivery date','Account number','Ship to','Internal note']}
FIELDS=list(ALIASES)[:-1]
MIN_SCORE=.52
MAX_BYTES=2_000_000

@lru_cache(maxsize=1)
def classifier():
    # Learn the field type from the label alone. Supplier values never enter training.
    examples=[(label,key) for key,labels in ALIASES.items() for label in labels]
    model=make_pipeline(TfidfVectorizer(analyzer='char_wb',ngram_range=(2,5),sublinear_tf=True),
                        LogisticRegression(C=22,max_iter=500,random_state=5,class_weight='balanced'))
    return model.fit([s for s,_ in examples],[k for _,k in examples])


def read_pdf(blob):
    if len(blob)>MAX_BYTES or not blob.startswith(b'%PDF-'):
        raise ValueError('Select a text PDF under 2 MB.')
    try:
        pdf=PdfReader(BytesIO(blob),strict=True)
        if pdf.is_encrypted or len(pdf.pages)!=1:
            raise ValueError()
        text=pdf.pages[0].extract_text()
        if not text.strip() or len(text)>10000:
            raise ValueError()
        return text
    except Exception as exc:
        raise ValueError('Use one unencrypted page with selectable text. Scans are unsupported.') from exc


@lru_cache(maxsize=512)
def closest(label):
    # Stronger baseline than exact lookup. Break score ties by training order.
    choices=[(SequenceMatcher(None,label.lower(),s.lower()).ratio(),k)
             for k,labels in ALIASES.items() for s in labels]
    return max(choices,key=lambda pair:pair[0])[1]


def extract(text, exact=False, fuzzy=False):
    rows=[]
    for line in text.splitlines():
        pair=re.split(r'\s*[:=|]\s*',line.strip(),maxsplit=1)
        if len(pair)==2 and pair[0] and pair[1]:
            rows.append(pair)
    if not rows:
        return {},{},['No labeled values found']
    if fuzzy:
        tagged=[(closest(label),1.0) for label,_ in rows]
    elif exact:
        lookup={s.lower():k for k,m in ALIASES.items() for s in m}
        tagged=[(lookup.get(label.lower(),'ignore'),1.0) for label,_ in rows]
    else:
        model=classifier()
        scores=model.predict_proba([label for label,_ in rows])
        tagged=[(str(model.classes_[v.argmax()]),float(v.max())) for v in scores]
    fields,confidence,flags={},{},[]
    for (label,value),(field,score) in zip(rows,tagged):
        if field=='ignore':
            continue
        if field in fields:
            flags.append('Repeated field • '+field)
            if score<=confidence[field]:
                continue
        fields[field]=value[:100]
        confidence[field]=round(score,4)
        if score<MIN_SCORE or len(value)>100:
            flags.append('Verify label • '+label[:45])
    return fields,confidence,flags


def cents(value):
    if not re.fullmatch(r'\$?(?:\d{1,3}(?:,\d{3})+|\d{1,8})(?:\.\d{1,2})?',value.strip()):
        raise ValueError('Invalid USD amount')
    n=int(100*Decimal(value.strip().lstrip('$').replace(',','')))
    if n<=0 or n>9_999_999_999:
        raise ValueError('Amount out of range')
    return n


def norm(value):
    return re.sub('[^A-Z0-9]','',value.upper())


def validate(fields,order,flags,duplicate=False,consumed=False):
    """Return reasons to hold. A clean result still requires a human decision."""
    f={k:str(fields.get(k,'')).strip() for k in FIELDS}
    issues=list(flags)
    missing=[k for k in FIELDS if not f[k]]
    if missing:
        issues.append('Missing fields • '+', '.join(missing))
    if duplicate:
        issues.append('Duplicate vendor and invoice number')
    if consumed:
        issues.append('Purchase order already approved')
    if not re.fullmatch('[A-Za-z0-9][A-Za-z0-9/-]{1,39}',f['invoice']):
        issues.append('Check invoice number')
    try:
        if date.fromisoformat(f['date']).isoformat()!=f['date']:
            raise ValueError()
    except ValueError:
        issues.append('Use a valid YYYY-MM-DD date')
    if not order:
        issues.append('Purchase order not found')
    else:
        if norm(f['vendor'])!=norm(order['vendor']):
            issues.append('Supplier mismatch')
        if f['sku'].upper()!=order['sku']:
            issues.append('Product mismatch')
    try:
        if not re.fullmatch(r'[1-9][0-9]{0,5}',f['qty']):
            raise ValueError()
        qty=int(f['qty'])
        price,total=cents(f['price']),cents(f['total'])
        if qty*price!=total:
            issues.append('Line arithmetic mismatch')
        if order:
            if qty!=order['ordered']:
                issues.append('Ordered quantity mismatch')
            if qty>order['received']:
                issues.append('Insufficient goods received')
            if price!=order['price_cents']:
                issues.append('Unit price mismatch')
    except ValueError:
        issues.append('Check units or USD amounts')
    return list(dict.fromkeys(issues))
