import re
from typing import Any, Dict, List, Optional

from bs4 import BeautifulSoup
import httpx

from src.sources.base import BaseSourceAdapter, SourceCandidate, StoreType

MOMO_SEARCH_API = 'https://apisearch.momoshop.com.tw/momoSearchCloud/moec/textSearch'

MOMO_HEADERS = {
  'User-Agent': (
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
    'AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36'
  ),
  'Accept': 'application/json, text/plain, */*',
  'Content-Type': 'application/json;charset=UTF-8',
  'Origin': 'https://www.momoshop.com.tw',
  'Referer': 'https://www.momoshop.com.tw/',
}


def _clean_price(raw_val: Any) -> float:
  if raw_val is None:
    return 0.0
  digits = re.sub(r'[^\d.]', '', str(raw_val))
  return float(digits) if digits else 0.0


def classify_momo_store(item: Dict[str, Any]) -> tuple[str, StoreType, bool]:
  title = item.get('goodsName') or ''
  entp_name = item.get('entpName') or item.get('brandName') or ''
  is_direct = str(item.get('isDirect') or '').lower() in ('1', 'true', 'y')

  if '官方' in title or '旗艦' in title or '官方' in entp_name or '旗艦' in entp_name:
    return entp_name or 'momo 官方旗艦店', StoreType.OFFICIAL_FLAGSHIP, True
  if is_direct or '直營' in title:
    return entp_name or 'momo 購物網自營', StoreType.PLATFORM_DIRECT, True
  if entp_name:
    return entp_name, StoreType.MALL_VERIFIED, True
  return 'momo 平台商家', StoreType.PLATFORM_DIRECT, True


def parse_momo_search_results(data: Dict[str, Any], limit: int = 8) -> List[SourceCandidate]:
  rtn_data = data.get('rtnSearchData') or data
  goods_list = rtn_data.get('goodsInfoList') or []
  results: List[SourceCandidate] = []

  for g in goods_list[:limit]:
    goods_code = str(g.get('goodsCode') or '').strip()
    title = (g.get('goodsName') or '').strip()
    price = _clean_price(g.get('goodsPrice') or g.get('salePrice'))
    if not goods_code or not title or price <= 0:
      continue

    img_url = g.get('imgUrl') or g.get('goodsImgUrl')
    if img_url and img_url.startswith('//'):
      img_url = f'https:{img_url}'

    store_name, store_type, is_official = classify_momo_store(g)
    stock_flag = g.get('stockYn')
    in_stock = True if stock_flag is None else str(stock_flag).upper() == 'Y'

    results.append(
      SourceCandidate(
        platform='momo',
        source_item_id=goods_code,
        title=title,
        price_twd=price,
        original_price=price,
        currency='TWD',
        in_stock=in_stock,
        url=f'https://www.momoshop.com.tw/goods/GoodsDetail.jsp?i_code={goods_code}',
        image_url=img_url,
        store_name=store_name,
        store_type=store_type,
        is_official_or_direct=is_official,
      )
    )
  return results


class MomoAdapter(BaseSourceAdapter):
  platform_name = 'momo'

  def __init__(self, timeout: float = 15.0):
    self.timeout = timeout

  async def search(self, query: str, limit: int = 8) -> List[SourceCandidate]:
    payload = {
      'host': 'momoshop',
      'flag': 'searchEngine',
      'data': {
        'searchValue': query,
        'curPage': '1',
        'searchType': '1',
        'cateLevel': '-1',
        'showType': 'chessboardType',
      },
    }
    async with httpx.AsyncClient(headers=MOMO_HEADERS, timeout=self.timeout) as client:
      resp = await client.post(MOMO_SEARCH_API, json=payload)
      resp.raise_for_status()
      data = resp.json()
    return parse_momo_search_results(data, limit=limit)

  async def fetch_item_status(
    self, source_item_id: str, url: str = ''
  ) -> Optional[SourceCandidate]:
    target_url = url or f'https://www.momoshop.com.tw/goods/GoodsDetail.jsp?i_code={source_item_id}'
    headers = {
      'User-Agent': MOMO_HEADERS['User-Agent'],
      'Accept-Language': 'zh-TW,zh;q=0.9',
    }
    async with httpx.AsyncClient(headers=headers, timeout=self.timeout, follow_redirects=True) as client:
      resp = await client.get(target_url)
      if resp.status_code != 200:
        return None
      html = resp.text

    soup = BeautifulSoup(html, 'lxml')
    title_el = soup.select_one('meta[property="og:title"]')
    price_el = soup.select_one('meta[property="product:price:amount"]') or soup.select_one(
      '.prdPrice li.special span'
    )
    title = title_el.get('content', '').strip() if title_el else ''
    price_raw = price_el.get('content') if price_el and price_el.has_attr('content') else (
      price_el.get_text() if price_el else ''
    )
    price = _clean_price(price_raw)
    if price <= 0:
      return None

    in_stock = '已售完' not in html and '補貨中' not in html
    return SourceCandidate(
      platform='momo',
      source_item_id=source_item_id,
      title=title or f'momo {source_item_id}',
      price_twd=price,
      original_price=price,
      currency='TWD',
      in_stock=in_stock,
      url=target_url,
      store_name='momo 購物網',
      store_type=StoreType.PLATFORM_DIRECT,
      is_official_or_direct=True,
    )
