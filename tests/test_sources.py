import pytest

from src.sources.base import StoreType
from src.sources.iherb import parse_iherb_search_html
from src.sources.momo import parse_momo_search_results
from src.sources.pchome import parse_pchome_search_results
from src.sources.registry import PLATFORM_CATALOG, build_adapters
from src.sources.taobao_1688 import Alibaba1688Adapter, TaobaoAdapter


def test_parse_pchome_search_results():
  sample = {
    'Prods': [
      {
        'Id': 'DYAF12-A900G1234',
        'Name': 'Logitech 羅技 MX Master 3S 無線滑鼠 官方旗艦',
        'Price': 3290,
        'PicS': '/items/DYAF12A900G1234/000001.jpg',
        'is24h': 1,
        'Qty': 5,
      }
    ]
  }
  cands = parse_pchome_search_results(sample, limit=5)
  assert len(cands) == 1
  assert cands[0].platform == 'pchome24h'
  assert cands[0].price_twd == 3290.0
  assert cands[0].store_type == StoreType.OFFICIAL_FLAGSHIP
  assert cands[0].is_official_or_direct is True
  assert cands[0].in_stock is True


def test_parse_momo_search_results():
  sample = {
    'rtnSearchData': {
      'goodsInfoList': [
        {
          'goodsCode': '12345678',
          'goodsName': '【官方直營】PHILIPS 飛利浦氣炸鍋',
          'goodsPrice': '2,990',
          'imgUrl': '//i1.momoshop.com.tw/12345678.jpg',
          'isDirect': '1',
          'stockYn': 'Y',
        }
      ]
    }
  }
  cands = parse_momo_search_results(sample, limit=5)
  assert len(cands) == 1
  assert cands[0].platform == 'momo'
  assert cands[0].price_twd == 2990.0
  assert cands[0].is_official_or_direct is True
  assert cands[0].image_url == 'https://i1.momoshop.com.tw/12345678.jpg'


@pytest.mark.asyncio
async def test_reserved_1688_taobao_adapters():
  with pytest.raises(NotImplementedError):
    await Alibaba1688Adapter().search('藍牙耳機')
  with pytest.raises(NotImplementedError):
    await TaobaoAdapter().search('藍牙耳機')


def test_platform_registry_multiselect():
  adapters = build_adapters(['pchome24h', 'momo', 'iherb', 'amazon_jp'])
  assert [a.platform_name for a in adapters] == ['pchome24h', 'momo', 'iherb', 'amazon_jp']
  assert PLATFORM_CATALOG['iherb'].implemented is True
  assert 'pinduoduo' in PLATFORM_CATALOG
  assert 'jd' in PLATFORM_CATALOG


def test_parse_iherb_search_html():
  sample_html = """
  <div class="product-cell-container" data-product-id="71782">
    <a class="product-link" href="/pr/california-gold-nutrition-gold-c-1000-mg-240-veggie-capsules/71782" title="California Gold Nutrition Gold C 1000mg 240粒"></a>
    <div class="product-title">California Gold Nutrition Gold C 1000mg 240粒</div>
    <span class="price" data-ga-discount-price="480">NT$480</span>
    <img src="https://cloudinary.images-iherb.com/image/upload/cgn.jpg" />
  </div>
  """
  cands = parse_iherb_search_html(sample_html, limit=5)
  assert len(cands) == 1
  assert cands[0].platform == 'iherb'
  assert cands[0].source_item_id == '71782'
  assert cands[0].price_twd == 480.0
  assert cands[0].is_official_or_direct is True


