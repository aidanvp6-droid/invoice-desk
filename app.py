"""Run locally with python app.py. Only trusted test PDFs belong in this demo."""
from contextlib import asynccontextmanager
import json
import os
from pathlib import Path
from typing import Literal
from fastapi import FastAPI,HTTPException,UploadFile,Request
from fastapi.responses import HTMLResponse,JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware
from pydantic import BaseModel,Field
from src import store
from src.engine import MAX_BYTES

ROOT=Path(__file__).resolve().parent
DB=Path(os.environ.get('INVOICE_DB',ROOT/'local.sqlite'))

@asynccontextmanager
async def lifespan(app):
    with store.session(DB) as cx:
        store.install(cx)
    yield

app=FastAPI(title='Invoice Desk',version='1.0',lifespan=lifespan)
app.add_middleware(TrustedHostMiddleware,allowed_hosts=['localhost','127.0.0.1','testserver'])


@app.middleware('http')
async def local_writes(request: Request,call_next):
    if request.method=='POST' and request.headers.get('X-Invoice-Desk')!='local':
        return JSONResponse({'detail':'Use the local dashboard.'},status_code=403)
    response=await call_next(request)
    response.headers['Cache-Control']='no-store'
    return response


@app.get('/',response_class=HTMLResponse)
def dashboard():
    return (ROOT/'src/desk.html').read_text(encoding='utf8').replace('/*SEED*/','null')


@app.get('/api/desk')
def queue():
    with store.session(DB) as cx:
        return dict(cases=store.all_cases(cx),metrics=json.loads((ROOT/'artifacts/metrics.json').read_text()))


@app.post('/api/import',status_code=201)
def upload(file:UploadFile):
    try:
        data=file.file.read(MAX_BYTES+1)
        with store.session(DB,write=True) as cx:
            idx=store.ingest(cx,file.filename or 'upload.pdf',data)
            return store.describe(cx,idx)
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from exc


class Decision(BaseModel):
    action:Literal['Approved','Rejected','Verified']
    note:str=Field(min_length=3,max_length=240)
    revision:int=Field(ge=1)
    fields:dict[str,str]|None=None


@app.post('/api/cases/{idx}/decision')
def decision(idx:int,decision:Decision):
    try:
        with store.session(DB,write=True) as cx:
            return store.act(cx,idx,**decision.model_dump())
    except KeyError as exc:
        raise HTTPException(404,'Unknown case') from exc
    except ValueError as exc:
        raise HTTPException(409,str(exc)) from exc


if __name__=='__main__':
    import uvicorn
    uvicorn.run(app,host='127.0.0.1',port=8765)
