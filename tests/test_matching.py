from PIL import Image
import imagehash

from src.matching.image_hash import phash_distance
from src.matching.llm_verifier import rule_based_fallback_verify
from src.matching.sanitizer import check_blacklist, clean_shopee_title


def test_clean_shopee_title():
  res = clean_shopee_title('🔥【台灣現貨免運】Anker Soundcore Liberty 4 NC 藍牙耳機 原廠公司貨')
  assert '免運' not in res.search_query
  assert '台灣現貨' not in res.search_query
  assert 'Anker' in res.search_query
  assert 'Liberty' in res.search_query


def test_blacklist_detection():
  blacklist = ['平替', '原單', '散裝', '高仿']
  assert check_blacklist('Dyson 吹風機 平替款', blacklist) == '平替'
  assert check_blacklist('Dyson HD15 吹風機 公司貨', blacklist) is None


def test_rule_based_quantity_mismatch():
  mismatch = rule_based_fallback_verify(
    shopee_title='舒潔 抽取式衛生紙 100抽',
    shopee_sku='12包/袋',
    source_title='舒潔 抽取式衛生紙 100抽 1包',
  )
  assert mismatch.is_same_quantity is False

  ok = rule_based_fallback_verify(
    shopee_title='Sony WH-1000XM5 耳機',
    shopee_sku='黑色 1入',
    source_title='Sony WH-1000XM5 無線降噪耳機 黑色',
  )
  assert ok.is_same_product is True
  assert ok.is_same_quantity is True


def test_phash_distance():
  img1 = Image.new('RGB', (64, 64), color='white')
  img2 = Image.new('RGB', (64, 64), color='white')
  h1 = str(imagehash.phash(img1))
  h2 = str(imagehash.phash(img2))
  assert phash_distance(h1, h2) == 0
