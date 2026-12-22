"""Generate the PDF demo, local HTML replay, and an inspectable synthetic benchmark."""
from pathlib import Path
import json
import csv
import sqlite3
from src.fixtures import make,make_pdf,demo_inputs,SCENARIOS,LAYOUTS
from src.engine import extract,read_pdf,validate,FIELDS,ALIASES
from src.store import install,all_cases
ROOT=Path(__file__).resolve().parent
OUT=ROOT/'artifacts'

def evaluate():
    rows=[]
    for layout in range(len(LAYOUTS)):
        for i in range(50):
            kind=SCENARIOS[i%10]
            gold,order=make(50*layout+i,kind,100)
            raw=read_pdf(make_pdf(gold,layout))
            fields,_,flags=extract(raw)
            base=extract(raw,exact=True)[0]
            fuzzy=extract(raw,fuzzy=True)[0]
            reasons=validate(fields,order if kind!='unknown' else None,flags)
            hit={k:int(fields.get(k)==gold[k]) for k in FIELDS}
            rows.append(dict(layout=layout+1,case=i+1,kind=kind,correct=sum(hit.values()),
                exact=sum(base.get(k)==gold[k] for k in FIELDS),
                fuzzy=sum(fuzzy.get(k)==gold[k] for k in FIELDS),needs_review=int(kind!='clean'),
                flagged=int(bool(reasons)),reasons=' / '.join(reasons),**hit))
    with (OUT/'benchmark.csv').open('w',newline='',encoding='utf8') as f:
        writer=csv.DictWriter(f,list(rows[0]));writer.writeheader();writer.writerows(rows)
    summary={'documents':len(rows),'training_labels':sum(map(len,ALIASES.values())),
             'fields':len(rows)*8,'correct':sum(x['correct'] for x in rows),
             'fuzzy':sum(x['fuzzy'] for x in rows),
             'exact':sum(x['exact'] for x in rows),'all_correct':sum(x['correct']==8 for x in rows),
             'true_hold':sum(x['flagged'] and x['needs_review'] for x in rows),
             'missed':sum(not x['flagged'] and x['needs_review'] for x in rows),
             'false_hold':sum(x['flagged'] and not x['needs_review'] for x in rows),
             'clean_ready':sum(not x['flagged'] and not x['needs_review'] for x in rows)}
    (OUT/'metrics.json').write_text(json.dumps(summary,indent=2))
    return summary


def main():
    for name,blob,_ in demo_inputs():
        (ROOT/'samples'/name).write_bytes(blob)
    for i,kind,layout in [(12,'clean',2),(13,'price',2),(14,'clean',3),(15,'clean',4)]:
        (ROOT/'samples'/f'upload-{i}-{kind}.pdf').write_bytes(make_pdf(make(i,kind)[0],layout))
    with sqlite3.connect(':memory:') as cx:
        cx.row_factory=sqlite3.Row
        install(cx)
        cases=all_cases(cx)
        for row in cases:
            for event in row['events']:
                event['at']='Demo setup'
        orders=[dict(r) for r in cx.execute('SELECT * FROM matching ORDER BY po')]
        with (OUT/'purchasing.csv').open('w',newline='') as f:
            w=csv.DictWriter(f,list(orders[0]));w.writeheader();w.writerows(orders)
    metrics=evaluate()
    print(json.dumps(metrics,indent=2))
    print([(r['id'],r['status'],r['issues']) for r in cases])
    data=dict(cases=cases,metrics=metrics)
    tpl=(ROOT/'src/desk.html').read_text(encoding='utf8')
    (ROOT/'Invoice-Desk.html').write_text(tpl.replace('/*SEED*/',json.dumps(data).replace('<',r'\u003c')),encoding='utf8')


if __name__=='__main__':
    main()
