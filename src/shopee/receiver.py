from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from src.db.models import SourceProduct
from src.db.session import db_session, init_db
from src.shopee.parser import extract_items_from_payload, upsert_shopee_items
from src.sources.base import StoreType
from src.sources.registry import PLATFORM_CATALOG

app = FastAPI(title='Shopee Arbitrage Local Receiver', version='0.2.0')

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


class SourceItemInput(BaseModel):
  source_item_id: str
  title: str
  price: float
  currency: str = 'CNY'
  url: str
  image_url: Optional[str] = None
  store_name: Optional[str] = None
  is_official_or_direct: bool = False


class SourceIngestRequest(BaseModel):
  platform: str  # 1688 | taobao | tmall
  items: List[SourceItemInput]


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


@app.post('/api/source/ingest')
def ingest_source_items(req: SourceIngestRequest) -> Dict[str, Any]:
  """接收 Chrome Extension 從 1688 / 淘寶 / 天貓攔截到的貨源商品"""
  if not req.items:
    raise HTTPException(status_code=422, detail='items 不可為空')

  meta = PLATFORM_CATALOG.get(req.platform)
  fx_rate = meta.default_fx_rate if meta else 4.5
  saved = 0

  with db_session() as session:
    for item in req.items:
      if item.price <= 0 or not item.title.strip():
        continue
      price_twd = round(item.price * fx_rate, 2) if item.currency != 'TWD' else item.price
      store_type = (
        StoreType.OFFICIAL_FLAGSHIP.value
        if (req.platform == 'tmall' or item.is_official_or_direct)
        else StoreType.THIRD_PARTY.value
      )
      existing = (
        session.query(SourceProduct)
        .filter_by(platform=req.platform, source_item_id=item.source_item_id)
        .one_or_none()
      )
      if existing is None:
        session.add(
          SourceProduct(
            platform=req.platform,
            source_item_id=item.source_item_id,
            title=item.title.strip(),
            store_name=item.store_name,
            store_type=store_type,
            is_official_or_direct=item.is_official_or_direct or req.platform == 'tmall',
            price_twd=price_twd,
            original_price=item.price,
            currency=item.currency,
            in_stock=True,
            url=item.url,
            image_url=item.image_url,
          )
        )
      else:
        existing.title = item.title.strip()
        existing.price_twd = price_twd
        existing.original_price = item.price
        existing.image_url = item.image_url or existing.image_url
      saved += 1

  return {'status': 'ok', 'platform': req.platform, 'saved_count': saved}
