import sqlite3
import unittest
import tempfile
from pathlib import Path
from fastapi.testclient import TestClient

import app
from src.engine import cents,extract,read_pdf,validate
from src.fixtures import make,make_pdf

class Workflow(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        app.DB=Path(self.tmp.name)/'test.sqlite'
        self.client=TestClient(app.app,headers={'X-Invoice-Desk':'local'})
        self.client.__enter__()

    def tearDown(self):
        self.client.__exit__(None,None,None)
        self.tmp.cleanup()

    def post(self,i,action='Approved',v=1,**kwargs):
        return self.client.post(f'/api/cases/{i}/decision',json=dict(action=action,
            revision=v,note='Compared against original',**kwargs))

    def upload(self,blob):
        return self.client.post('/api/import',files={'file':('demo.pdf',blob,'application/pdf')})

    def test_demo_home(self):
        self.assertIn('const SEED=null',self.client.get('/').text)
        rows=self.client.get('/api/desk').json()['cases']
        self.assertEqual(len(rows),12)
        self.assertEqual(sum(r['status']=='Ready' for r in rows),6)
        self.assertIn('Duplicate',rows[6]['issues'][0])

    def test_unresolved_cannot_approve(self):
        for i in (1,3,5,7,8,10):
            self.assertEqual(self.post(i).status_code,409)
        self.assertEqual(self.post(1,'Rejected').status_code,200)
        self.assertEqual(self.post(1,'Verified').status_code,409)

    def test_duplicate_and_history(self):
        self.assertEqual(self.post(2).json()['status'],'Approved')
        self.assertEqual(self.post(2,'Rejected').status_code,409)
        duplicate=self.upload(make_pdf(make(1,'clean')[0],1)).json()
        self.assertIn('Purchase order already approved',duplicate['issues'])
        self.assertIn('Duplicate vendor and invoice number',duplicate['issues'])
        self.assertEqual(self.post(duplicate['id']).status_code,409)
        with sqlite3.connect(app.DB) as cx:
            with self.assertRaises(sqlite3.IntegrityError):
                cx.execute('DELETE FROM events WHERE case_id=2')

    def test_distinct_invoice_same_po(self):
        fields,_=make(1,'clean')
        fields['invoice']='SECOND-123'
        idx=self.upload(make_pdf(fields,0)).json()['id']
        self.assertEqual(self.post(idx).status_code,200)
        self.assertEqual(self.post(2).status_code,409)

    def test_invalid_file(self):
        self.assertEqual(self.upload(b'bad pdf').status_code,422)
        self.assertEqual(self.upload(b'x'*2000001).status_code,422)
        self.assertEqual(self.post(999).status_code,404)

    def test_upload_and_verification(self):
        fields,_=make(15,'clean')
        item=self.upload(make_pdf(fields,4)).json()
        self.assertEqual(item['status'],'Review')
        idx=item['id']
        result=self.post(idx,'Verified',fields=fields).json()
        self.assertEqual(result['status'],'Ready')
        self.assertEqual(len(result['events']),4)
        self.assertEqual(self.post(idx,v=1).status_code,409)
        self.assertEqual(self.post(idx,v=2).json()['status'],'Approved')

    def test_good_and_bad_price(self):
        for i,kind,result in [(12,'clean','Ready'),(13,'price','Review')]:
            r=self.upload(make_pdf(make(i,kind)[0],2)).json()
            self.assertEqual(r['status'],result)
        self.assertEqual(cents('$1,205.03'),120503)
        for v in ['nan','-1','1.004','000,2','0','1.0e5']:
            with self.assertRaises(ValueError):
                cents(v)

    def test_uncertain_or_ambiguous(self):
        fields,order=make(14,'clean')
        parsed,_,flags=extract(read_pdf(make_pdf(fields,3)))
        self.assertEqual(parsed,fields)
        self.assertTrue(flags)
        self.assertTrue(extract('Vendor: Green\nSupplier: Orange')[2])
        self.assertTrue(validate({**fields,'date':'2026-02-30'},order,[]))

    def test_db_reopen(self):
        self.post(4)
        with TestClient(app.app) as second:
            rows=second.get('/api/desk').json()['cases']
            self.assertEqual(len(rows),12)
            self.assertEqual(rows[3]['status'],'Approved')

if __name__=='__main__':
    unittest.main()
