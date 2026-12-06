from dataclasses import dataclass, field
from datetime import datetime, timezone
import time
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from src.db.models import PriceSnapshot, ShopeeProduct, ShopeeSKU

SHOPEE_PRICE_SCALE = 100000.0
SHOPEE_IMAGE_CDN = 'https://down-tw.img.susercontent.com/file/'


@dataclass
class ParsedSKU:
  model_id: str
  sku_name: str
  price_twd: float
  stock: int
  sold: int
  is_available: bool


@dataclass
class ParsedShopeeItem:
  item_id: str
  shop_id: str
  title: str
  brand: Optional[str]
  url: str
  image_url: Optional[str]
  rating: float
  rating_count: int
  historical_sold: int
  monthly_sold_est: int
  sales_estimation_method: str
  ctime: Optional[int]
  min_price_twd: float
  max_price_twd: float
  skus: List[ParsedSKU] = field(default_factory=list)


def normalize_shopee_price(raw_price: Any) -> float:
  """
  蝦皮 v4 API 價格單位為 1/100,000 台幣 (例如 150000000 = 1500 TWD)。
  若傳入值小於 100,000 且不為 0，視為已正規化之台幣價格。
  """
  if raw_price is None:
    return 0.0
  val = float(raw_price)
  if val <= 0:
    return 0.0
  if val >= 100000:
    return round(val / SHOPEE_PRICE_SCALE, 2)
  return round(val, 2)


def build_shopee_image_url(image_hash: Optional[str]) -> Optional[str]:
  if not image_hash:
    return None
  if image_hash.startswith('http'):
    return image_hash
  return f'{SHOPEE_IMAGE_CDN}{image_hash}'


def estimate_monthly_sales(
  api_monthly_sold: Optional[int],
  historical_sold: Optional[int],
  ctime: Optional[int],
  now_ts: Optional[int] = None,
) -> Tuple[int, str]:
  """
  估算蝦皮商品月銷量：
  1. 優先採用 API `sold` 欄位 (蝦皮台灣 search_items / pdp 中 `sold` 通常代表近 30 天銷量)。
  2. 若 `sold` 缺失或為 0，但有 `historical_sold` 與上架時間 `ctime`，
     以 `historical_sold / max(1, 上架月數)` 估算月均銷量。
  3. 定期排程亦可透過 `PriceSnapshot` 歷史快照計算兩次採集間的銷量增量。
  """
  if api_monthly_sold and int(api_monthly_sold) > 0:
    return int(api_monthly_sold), 'api_sold_field'

  hist = int(historical_sold or 0)
  if hist > 0 and ctime and int(ctime) > 0:
    current_ts = now_ts or int(time.time())
    age_days = max(1.0, (current_ts - int(ctime)) / 86400.0)
    months_online = max(1.0, age_days / 30.0)
    return int(round(hist / months_online)), 'historical_over_ctime'

  if hist > 0:
    return hist, 'historical_fallback'

  return 0, 'unknown'


def _extract_item_dict(raw: Dict[str, Any]) -> Dict[str, Any]:
  if 'item_basic' in raw and isinstance(raw['item_basic'], dict):
    return raw['item_basic']
  if 'item' in raw and isinstance(raw['item'], dict):
    return raw['item']
  return raw


def parse_shopee_item(raw: Dict[str, Any], now_ts: Optional[int] = None) -> Optional[ParsedShopeeItem]:
  """解析單筆蝦皮 search_items 或 pdp/get_pc 商品資料"""
  data = _extract_item_dict(raw)
  item_id = str(data.get('itemid') or data.get('item_id') or '')
  shop_id = str(data.get('shopid') or data.get('shop_id') or '')
  title = (data.get('name') or data.get('title') or '').strip()

  if not item_id or not shop_id or not title:
    return None

  # 評價星等
  item_rating = data.get('item_rating') or {}
  rating = float(item_rating.get('rating_star') or data.get('rating_star') or 0.0)
  rating_counts = item_rating.get('rating_count') or []
  rating_count = int(rating_counts[0]) if isinstance(rating_counts, list) and rating_counts else 0

  # 銷量估算
  api_sold = data.get('sold')
  historical_sold = int(data.get('historical_sold') or api_sold or 0)
  ctime = data.get('ctime')
  monthly_est, est_method = estimate_monthly_sales(api_sold, historical_sold, ctime, now_ts=now_ts)

  # 主圖
  images = data.get('images') or []
  first_img = data.get('image') or (images[0] if images else None)
  image_url = build_shopee_image_url(first_img)

  # 拆解多規格 models
  raw_models = data.get('models') or raw.get('models') or []
  skus: List[ParsedSKU] = []
  for m in raw_models:
    model_id = str(m.get('modelid') or m.get('model_id') or '')
    sku_name = (m.get('name') or '預設規格').strip()
    price_twd = normalize_shopee_price(m.get('price'))
    stock = int(m.get('stock') or m.get('normal_stock') or 0)
    sold = int(m.get('sold') or 0)
    if model_id and price_twd > 0:
      skus.append(
        ParsedSKU(
          model_id=model_id,
          sku_name=sku_name,
          price_twd=price_twd,
          stock=stock,
          sold=sold,
          is_available=stock > 0,
        )
      )

  # 若無 models (常見於 search_items 列表頁)，建立預設 SKU
  price_min = normalize_shopee_price(data.get('price_min') or data.get('price'))
  price_max = normalize_shopee_price(data.get('price_max') or data.get('price') or price_min)
  if not skus and price_min > 0:
    skus.append(
      ParsedSKU(
        model_id='default',
        sku_name='預設規格',
        price_twd=price_min,
        stock=int(data.get('stock') or 0),
        sold=historical_sold,
        is_available=int(data.get('stock') or 1) > 0,
      )
    )

  if skus:
    prices = [s.price_twd for s in skus]
    price_min = min(prices)
    price_max = max(prices)

  url = f'https://shopee.tw/product/{shop_id}/{item_id}'
  brand = (data.get('brand') or '').strip() or None

  return ParsedShopeeItem(
    item_id=item_id,
    shop_id=shop_id,
    title=title,
    brand=brand,
    url=url,
    image_url=image_url,
    rating=round(rating, 2),
    rating_count=rating_count,
    historical_sold=historical_sold,
    monthly_sold_est=monthly_est,
    sales_estimation_method=est_method,
    ctime=int(ctime) if ctime else None,
    min_price_twd=price_min,
    max_price_twd=price_max,
    skus=skus,
  )


def extract_items_from_payload(payload: Dict[str, Any]) -> List[ParsedShopeeItem]:
  """同時支援 search_items (items 陣列) 與 pdp/get_pc (data.item / item)"""
  results: List[ParsedShopeeItem] = []

  # 1. search_items 格式
  items_list = payload.get('items')
  if not items_list and isinstance(payload.get('data'), dict):
    items_list = payload['data'].get('items') or payload['data'].get('sections', [{}])[0].get(
      'data', {}
    ).get('item')

  if isinstance(items_list, list):
    for raw_item in items_list:
      parsed = parse_shopee_item(raw_item)
      if parsed:
        results.append(parsed)
    return results

  # 2. pdp/get_pc 或單品格式
  candidate = payload.get('data') if isinstance(payload.get('data'), dict) else payload
  if isinstance(candidate, dict):
    parsed = parse_shopee_item(candidate)
    if parsed:
      results.append(parsed)

  return results


def upsert_shopee_items(session: Session, items: List[ParsedShopeeItem]) -> int:
  """將解析後的蝦皮商品與多規格 SKU 寫入或更新至 SQLite"""
  count = 0
  for item in items:
    existing = session.query(ShopeeProduct).filter_by(item_id=item.item_id).one_or_none()
    if existing is None:
      product = ShopeeProduct(
        item_id=item.item_id,
        shop_id=item.shop_id,
        title=item.title,
        brand=item.brand,
        url=item.url,
        image_url=item.image_url,
        rating=item.rating,
        rating_count=item.rating_count,
        historical_sold=item.historical_sold,
        monthly_sold_est=item.monthly_sold_est,
        sales_estimation_method=item.sales_estimation_method,
        ctime=item.ctime,
        min_price_twd=item.min_price_twd,
        max_price_twd=item.max_price_twd,
      )
      session.add(product)
      session.flush()
    else:
      product = existing
      product.title = item.title
      product.brand = item.brand or product.brand
      product.image_url = item.image_url or product.image_url
      product.rating = item.rating
      product.rating_count = item.rating_count
      product.historical_sold = item.historical_sold
      product.monthly_sold_est = item.monthly_sold_est
      product.sales_estimation_method = item.sales_estimation_method
      product.min_price_twd = item.min_price_twd
      product.max_price_twd = item.max_price_twd
      product.updated_at = datetime.now(timezone.utc)

    # 更新 SKU (若收到真實 models，移除舊的 default 佔位 SKU)
    has_real_models = any(s.model_id != 'default' for s in item.skus)
    if has_real_models:
      session.query(ShopeeSKU).filter_by(product_id=product.id, model_id='default').delete()

    for s in item.skus:
      sku = (
        session.query(ShopeeSKU).filter_by(product_id=product.id, model_id=s.model_id).one_or_none()
      )
      if sku is None:
        session.add(
          ShopeeSKU(
            product_id=product.id,
            model_id=s.model_id,
            sku_name=s.sku_name,
            price_twd=s.price_twd,
            stock=s.stock,
            sold=s.sold,
            is_available=s.is_available,
          )
        )
      else:
        sku.sku_name = s.sku_name
        sku.price_twd = s.price_twd
        sku.stock = s.stock
        sku.sold = s.sold
        sku.is_available = s.is_available

    session.add(
      PriceSnapshot(
        entity_type='shopee',
        shopee_product_id=product.id,
        price_twd=item.min_price_twd,
        stock_or_sold=item.historical_sold,
        in_stock=True,
      )
    )
    count += 1

  return count
