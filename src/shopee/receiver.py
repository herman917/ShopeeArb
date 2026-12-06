from typing import Any, Dict

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from src.db.session import db_session, init_db
from src.shopee.parser import extract_items_from_payload, upsert_shopee_items

app = FastAPI(title='Shopee Arbitrage Local Receiver', version='0.1.0')

app.add_middleware(
  CORSMiddleware,
  allow_origins=['*'],
  allow_credentials=True,
  allow_methods=['*'],
  allow_headers=['*'],
)


class IngestRequest(BaseModel):
  source_url: str = ''
  endpoint: str = ''
  payload: Dict[str, Any]


@app.on_event('startup')
def on_startup() -> None:
  init_db()


@app.get('/health')
def health() -> Dict[str, str]:
  return {'status': 'ok'}


@app.post('/api/shopee/ingest')
def ingest_shopee_json(req: IngestRequest) -> Dict[str, Any]:
  items = extract_items_from_payload(req.payload)
  if not items:
    raise HTTPException(status_code=422, detail='無法從 payload 解析出蝦皮商品資料')

  with db_session() as session:
    saved = upsert_shopee_items(session, items)

  return {
    'status': 'ok',
    'parsed_count': len(items),
    'saved_count': saved,
    'sample_titles': [i.title[:40] for i in items[:3]],
  }
