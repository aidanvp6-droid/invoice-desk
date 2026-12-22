"""Create synthetic PDF inputs with known ground truth and document variants."""
from io import BytesIO
from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.colors import HexColor
from .engine import FIELDS, ALIASES

VENDORS=['Northbank Athletics','Cedar Hill Supply','Oakline Apparel','Pine Ridge Tech',
         'Southway Equipment','Marlin Office','Stonegate Trading','Larkfield Studio']
# Layouts 1–2 use familiar labels. Layouts 3–5 reuse held-out spellings.
LAYOUTS=[
    [ALIASES[k][0] for k in FIELDS],
    [ALIASES[k][1] for k in FIELDS],
    ['Supplier company','Invoice no','PO reference','Date of issue','Item stock code',
     'Qty invoiced','Unit price USD','Total due USD'],
    ['Vendor name','Invoice reference','Purchase order no','Date billed','Product code',
     'Quantity billed','Price per unit','Total balance due'],
    ['Seller name','Document ID','Order ref','Bill date','Product number','Units charged',
     'Rate each','Payable now']]
SCENARIOS=['clean','clean','price','receipt','total','supplier','unknown','clean','quantity','clean']
DEMO=['price','clean','receipt','clean','total','clean','duplicate','supplier','clean','unknown','clean','clean']
def money(n):
    return f"${n/100:,.2f}"


def make(i,kind,offset=0):
    j=offset+i
    ordered=10+(j*7)%48
    vendor=VENDORS[j%len(VENDORS)]
    price=1700+(j*893)%14200
    order=dict(po=f'PO-{8200+j}',vendor=vendor,ordered=ordered,received=ordered-(4 if kind=='receipt' else 0),
               price_cents=price,sku=f'IT-{407+j%38}')
    qty=ordered+(3 if kind=='quantity' else 0)
    amount=price+(350 if kind=='price' else 0)
    fields=dict(vendor=vendor if kind!='supplier' else VENDORS[(j+1)%len(VENDORS)],
                invoice=f'INV-{5031+j}',po=order['po'] if kind!='unknown' else f'PO-X{j}',
                date=f'2026-12-{1+j%20:02}',sku=order['sku'],qty=str(qty),price=money(amount),
                total=money(qty*amount+(500 if kind=='total' else 0)))
    return fields,order


def make_pdf(fields,layout):
    buf=BytesIO()
    c=Canvas(buf,pagesize=(520,620),invariant=1)
    c.setTitle('Fictional sample invoice')
    color=['#203b66','#13544e','#393867','#243a4b','#87482e'][layout]
    c.setFillColor(HexColor(color))
    c.rect(0,510,520,110,fill=1,stroke=0)
    c.setFillColorRGB(1,1,1)
    c.setFont('Helvetica-Bold',25)
    c.drawString(36,562,'INVOICE')
    c.setFont('Helvetica',11)
    c.drawString(36,537,'Sample document    /    Single shipment    /    USD')
    c.setFillColor(HexColor('#394961'))
    c.setFont('Helvetica',12)
    c.drawString(36,476,'Bill to: Fieldhouse Retail')
    c.drawString(36,453,'Terms: Net 30')
    order=([0,1,2,3,4,5,6,7],[1,3,0,2,4,6,5,7],[0,2,1,3,5,4,6,7],
           [2,1,3,0,6,4,5,7],[1,2,0,3,4,5,6,7])[layout]
    for i,a in enumerate(order):
        y=404-i*42
        c.setStrokeColor(HexColor('#dfe4ed'))
        c.line(36,y+23,484,y+23)
        c.setFillColor(HexColor(color))
        c.setFont('Helvetica-Bold' if i==7 else 'Helvetica',16 if i==7 else 13)
        sep=[': ', '  |  ', ' = ', ': ', '  |  '][layout]
        c.drawString(36,y,LAYOUTS[layout][a]+sep+fields[FIELDS[a]])
    c.setFont('Helvetica',10)
    c.drawString(36,42,'FICTIONAL RECORD     /     FOR SOFTWARE TESTING ONLY     /     NO PAYMENT')
    c.save()
    return buf.getvalue()


def demo_inputs():
    for i,kind in enumerate(DEMO):
        j=1 if kind=='duplicate' else i
        fields,order=make(j,kind)
        yield f'{i+1:02d}-{kind}.pdf',make_pdf(fields,i%2),order
