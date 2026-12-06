import time

from src.db.models import ShopeeProduct, ShopeeSKU
from src.db.session import db_session, init_db
from src.shopee.parser import (
  estimate_monthly_sales,
  extract_items_from_payload,
  normalize_shopee_price,
  upsert_shopee_items,
)


def test_normalize_shopee_price():
  assert normalize_shopee_price(150000000) == 1500.0
  assert normalize_shopee_price(1290) == 1290.0
  assert normalize_shopee_price(0) == 0.0


def test_estimate_monthly_sales():
  now = 1_700_000_000
  # 優先使用 api sold
  est, method = estimate_monthly_sales(250, 1200, now - 86400 * 90, now_ts=now)
  assert est == 250
  assert method == 'api_sold_field'

  # 無 api sold，用 historical_sold / 上架月數 (90天 = 3個月 -> 1200/3 = 400)
  est2, method2 = estimate_monthly_sales(0, 1200, now - 86400 * 90, now_ts=now)
  assert est2 == 400
  assert method2 == 'historical_over_ctime'


def test_extract_and_upsert_multi_sku(tmp_path):
  db_url = f'sqlite:///{tmp_path}/test_shopee.db'
  init_db(db_url)

  payload = {
    'items': [
      {
        'item_basic': {
          'itemid': 111222,
          'shopid': 333444,
          'name': '【免運現貨】Sony WH-1000XM5 無線降噪耳機',
          'brand': 'Sony',
          'sold': 180,
          'historical_sold': 950,
          'ctime': int(time.time()) - 86400 * 150,
          'item_rating': {'rating_star': 4.9, 'rating_count': [320]},
          'models': [
            {'modelid': 1, 'name': '黑色 (公司貨)', 'price': 990000000, 'stock': 12, 'sold': 100},
            {'modelid': 2, 'name': '銀色 (福利品)', 'price': 790000000, 'stock': 0, 'sold': 10},
          ],
        }
      }
    ]
  }

  items = extract_items_from_payload(payload)
  assert len(items) == 1
  assert len(items[0].skus) == 2
  assert items[0].skus[0].price_twd == 9900.0
  assert items[0].skus[1].is_available is False

  with db_session(db_url) as session:
    saved = upsert_shopee_items(session, items)
    assert saved == 1

  with db_session(db_url) as session:
    prod = session.query(ShopeeProduct).filter_by(item_id='111222').one()
    skus = session.query(ShopeeSKU).filter_by(product_id=prod.id).all()
    assert prod.monthly_sold_est == 180
    assert len(skus) == 2
