"""Local document store. Run all mutations inside a serialized write transaction."""
from contextlib import contextmanager
import json
from pathlib import Path
import sqlite3
from .engine import extract, read_pdf, norm, validate, FIELDS
from .fixtures import make,demo_inputs

@contextmanager
def session(path,write=False):
    cx=sqlite3.connect(path,timeout=10)
    cx.row_factory=sqlite3.Row
    try:
        cx.execute('PRAGMA foreign_keys=ON')
        cx.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
        yield cx
        cx.commit()
    except Exception:
        cx.rollback()
        raise
    finally:
        cx.close()


def install(cx):
    cx.executescript(Path(__file__).with_name('schema.sql').read_text())
    cx.execute('BEGIN IMMEDIATE')
    if cx.execute('SELECT count(*) FROM purchase_orders').fetchone()[0]:
        return
    for i in range(16):
        order=make(i,'receipt' if i==2 else 'clean')[1]
        cx.execute('INSERT INTO purchase_orders VALUES(:po,:vendor,:sku,:ordered,:price_cents)',order)
        cx.execute('INSERT INTO receipts(po,qty) VALUES(:po,:received)',order)
    for name,blob,_ in demo_inputs():
        ingest(cx,name,blob)


def keys(f):
    return norm(f.get('vendor','')),norm(f.get('invoice','')),f.get('po','').strip().upper()


def log(cx,idx,action,note):
    fields=cx.execute('SELECT fields FROM cases WHERE id=?',(idx,)).fetchone()[0]
    cx.execute('INSERT INTO events(case_id,action,note,snapshot) VALUES (?,?,?,?)',(idx,action,note,fields))


def ingest(cx,name,blob):
    raw=read_pdf(blob)
    f,scores,flags=extract(raw)
    v,i,p=keys(f)
    result=cx.execute("""INSERT INTO cases(name,raw_text,fields,scores,flags,vendor_key,inv_key,po_key,state)
                         VALUES (?,?,?,?,?,?,?,?,'Open')""",
                      (name[:100],raw,json.dumps(f),json.dumps(scores),json.dumps(flags),v,i,p))
    idx=result.lastrowid
    log(cx,idx,'Imported','Extracted '+str(len(f))+' of 8 fields')
    route=describe(cx,idx)
    log(cx,idx,route['status'],' · '.join(route['issues']) or 'All matching controls passed')
    return idx


def describe(cx,idx):
    row=cx.execute('SELECT * FROM cases WHERE id=?',(idx,)).fetchone()
    if not row:
        raise KeyError(idx)
    f=json.loads(row['fields'])
    v,i,p=keys(f)
    order=cx.execute('SELECT * FROM matching WHERE po=?',(p,)).fetchone()
    # First submission has precedence. An approved record always blocks a later correction.
    dup=bool(v and i and cx.execute("""SELECT 1 FROM cases WHERE id<>? AND vendor_key=? AND inv_key=?
             AND (state='Approved' OR (id<? AND state='Open'))""",(idx,v,i,idx)).fetchone())
    used=cx.execute("SELECT 1 FROM cases WHERE state='Approved' AND po_key=? AND id<>?",(p,idx)).fetchone()
    issues=validate(f,order,json.loads(row['flags']),dup,bool(used))
    status=('Review' if issues else 'Ready') if row['state']=='Open' else row['state']
    events=[dict(r) for r in cx.execute('SELECT action,note,at,snapshot FROM events WHERE case_id=? ORDER BY id',(idx,))]
    return dict(id=idx,name=row['name'],text=row['raw_text'],fields=f,scores=json.loads(row['scores']),
                order=dict(order) if order else None,issues=issues,status=status,revision=row['revision'],events=events)


def all_cases(cx):
    return [describe(cx,r[0]) for r in cx.execute('SELECT id FROM cases ORDER BY id')]


def act(cx,idx,action,note,revision,fields=None):
    item=describe(cx,idx)
    if item['revision']!=revision or item['status'] in ('Approved','Rejected'):
        raise ValueError('Record changed or closed. Refresh to see its current state.')
    if action not in ('Approved','Rejected','Verified') or not (3<=len(note.strip())<=240):
        raise ValueError('Provide a valid decision and a short reason (3 to 240 characters).')
    if action=='Verified':
        if not fields or set(fields)!=set(FIELDS) or any(not s.strip() or len(s)>100 for s in fields.values()):
            raise ValueError('Verify all eight fields against the PDF before saving.')
        v,i,p=keys(fields)
        cx.execute("""UPDATE cases SET fields=?,flags='[]',scores='{}',vendor_key=?,inv_key=?,
                      po_key=?,revision=revision+1 WHERE id=?""",(json.dumps(fields),v,i,p,idx))
    else:
        if action=='Approved' and item['issues']:
            raise ValueError('Resolve all exceptions before approval.')
        cx.execute('UPDATE cases SET state=?,revision=revision+1 WHERE id=?',(action,idx))
    log(cx,idx,action,note.strip())
    if action=='Verified':
        result=describe(cx,idx)
        log(cx,idx,result['status'],' · '.join(result['issues']) or 'Rechecked against purchasing records')
    return describe(cx,idx)
