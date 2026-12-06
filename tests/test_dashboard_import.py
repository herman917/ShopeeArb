import json

import pytest

from src.dashboard.demo_data import (
  get_demo_shopee_payload,
  import_uploaded_json,
  import_uploaded_sqlite,
  load_demo_shopee_items,
)
from src.db.models import ShopeeProduct
from src.db.session import db_session, init_db


def test_load_demo_shopee_items(tmp_path):
  db_url = f'sqlite:///{tmp_path}/demo.db'
  init_db(db_url)
  count = load_demo_shopee_items(db_url)
  assert count == 3
  with db_session(db_url) as session:
    assert session.query(ShopeeProduct).count() == 3


def test_import_uploaded_json_extension_wrapper(tmp_path):
  db_url = f'sqlite:///{tmp_path}/upload.db'
  init_db(db_url)
  wrapped = {'source_url': 'https://shopee.tw/search', 'payload': get_demo_shopee_payload()}
  parsed_cnt, saved_cnt = import_uploaded_json(json.dumps(wrapped).encode('utf-8'), db_url)
  assert parsed_cnt == 3
  assert saved_cnt == 3


def test_import_uploaded_sqlite_validation(tmp_path):
  db_url = f'sqlite:///{tmp_path}/target.db'
  with pytest.raises(ValueError):
    import_uploaded_sqlite(b'not a sqlite file', db_url)
