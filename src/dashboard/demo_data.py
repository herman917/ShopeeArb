import json
from pathlib import Path
import time
from typing import Any, Dict, Tuple

from src.db.session import db_session, get_database_url
from src.shopee.parser import extract_items_from_payload, upsert_shopee_items


def get_demo_shopee_payload() -> Dict[str, Any]:
  """產生真實台灣電商熱銷品範例資料，用於雲端測試 PChome 24h / momo 即時比對"""
  now_ts = int(time.time())
  return {
    'items': [
      {
        'item_basic': {
          'itemid': 900001001,
          'shopid': 880001,
          'name': '【台灣現貨免運】Logitech 羅技 MX Master 3S 無線藍牙滑鼠 原廠公司貨',
          'brand': 'Logitech',
          'sold': 320,
          'historical_sold': 1850,
          'ctime': now_ts - 86400 * 180,
          'item_rating': {'rating_star': 4.9, 'rating_count': [640]},
          'models': [
            {
              'modelid': 9000010011,
              'name': '石墨黑 (公司貨)',
              'price': 429000000,
              'stock': 25,
              'sold': 210,
            }
          ],
        }
      },
      {
        'item_basic': {
          'itemid': 900001002,
          'shopid': 880002,
          'name': '【免運】Sony WH-1000XM5 無線降噪耳罩式耳機 台灣公司貨',
          'brand': 'Sony',
          'sold': 185,
          'historical_sold': 920,
          'ctime': now_ts - 86400 * 210,
          'item_rating': {'rating_star': 4.9, 'rating_count': [410]},
          'models': [
            {
              'modelid': 9000010021,
              'name': '靜謐黑',
              'price': 1190000000,
              'stock': 14,
              'sold': 120,
            }
          ],
        }
      },
      {
        'item_basic': {
          'itemid': 900001003,
          'shopid': 880003,
          'name': 'Anker Soundcore Liberty 4 NC 真無線藍牙耳機 降噪',
          'brand': 'Anker',
          'sold': 410,
          'historical_sold': 2100,
          'ctime': now_ts - 86400 * 150,
          'item_rating': {'rating_star': 4.8, 'rating_count': [530]},
          'models': [
            {
              'modelid': 9000010031,
              'name': '星際黑',
              'price': 369000000,
              'stock': 30,
              'sold': 260,
            }
          ],
        }
      },
    ]
  }


def import_uploaded_json(raw_bytes: bytes, db_url: str | None = None) -> Tuple[int, int]:
  """解析上傳的蝦皮 JSON (支援 search_items / pdp / Extension 包裝格式) 並寫入資料庫"""
  data = json.loads(raw_bytes.decode('utf-8'))
  if isinstance(data, list):
    payload: Dict[str, Any] = {'items': data}
  elif isinstance(data, dict) and 'payload' in data and isinstance(data['payload'], dict):
    payload = data['payload']
  elif isinstance(data, dict):
    payload = data
  else:
    raise ValueError('JSON 格式不正確，需為物件或商品陣列')

  items = extract_items_from_payload(payload)
  if not items:
    raise ValueError('無法從上傳的 JSON 解析出蝦皮商品資料')

  with db_session(db_url) as session:
    saved = upsert_shopee_items(session, items)
  return len(items), saved


def import_uploaded_sqlite(raw_bytes: bytes, db_url: str | None = None) -> Path:
  """將上傳的本機 arbitrage.db 寫入目前 SQLite 檔案路徑"""
  if not raw_bytes.startswith(b'SQLite format 3\x00'):
    raise ValueError('檔案不是有效的 SQLite 資料庫 (.db)')

  url = db_url or get_database_url()
  if not url.startswith('sqlite:///'):
    raise ValueError('僅支援 SQLite 資料庫匯入')

  target_path = Path(url.replace('sqlite:///', '', 1))
  target_path.parent.mkdir(parents=True, exist_ok=True)
  target_path.write_bytes(raw_bytes)
  return target_path


def load_demo_shopee_items(db_url: str | None = None) -> int:
  payload = get_demo_shopee_payload()
  items = extract_items_from_payload(payload)
  with db_session(db_url) as session:
    return upsert_shopee_items(session, items)
