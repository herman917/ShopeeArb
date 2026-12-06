from typing import Any, Dict, List, Optional

import httpx

from src.sources.base import BaseSourceAdapter, SourceCandidate, StoreType

PCHOME_SEARCH_API = 'https://ecshweb.pchome.com.tw/search/v4.3/all/results'
PCHOME_PROD_API = 'https://ecapi-cdn.pchome.com.tw/ecshop/prodapi/v2/prod'
PCHOME_IMG_CDN = 'https://cs-a.ecimg.tw'

DEFAULT_HEADERS = {
  'User-Agent': (
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
    'AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36'
  ),
  'Accept': 'application/json, text/plain, */*',
  'Referer': 'https://24h.pchome.com.tw/',
}


def classify_pchome_store(item: Dict[str, Any]) -> tuple[str, StoreType, bool]:
  name = item.get('Name') or ''
  store_name = item.get('Store') or ''
  is_24h = bool(item.get('is24h') or str(item.get('Id', '')).startswith('D'))

  if '官方' in name or '旗艦' in name or '官方' in store_name or '旗艦' in store_name:
    return store_name or 'PChome 官方旗艦', StoreType.OFFICIAL_FLAGSHIP, True
  if is_24h:
    return store_name or 'PChome 24h自營', StoreType.PLATFORM_DIRECT, True
  if store_name:
    return store_name, StoreType.MALL_VERIFIED, True
  return 'PChome 第三方店家', StoreType.THIRD_PARTY, False


def parse_pchome_search_results(data: Dict[str, Any], limit: int = 8) -> List[SourceCandidate]:
  prods = data.get('Prods') or data.get('prods') or []
  results: List[SourceCandidate] = []
  for p in prods[:limit]:
    prod_id = str(p.get('Id') or p.get('id') or '').strip()
    title = (p.get('Name') or p.get('name') or '').strip()
    price = float(p.get('Price') or p.get('price') or 0)
    if not prod_id or not title or price <= 0:
      continue

    pic_path = p.get('PicS') or p.get('PicB') or ''
    img_url = (
      pic_path if pic_path.startswith('http') else f'{PCHOME_IMG_CDN}{pic_path}' if pic_path else None
    )
    store_name, store_type, is_official = classify_pchome_store(p)
    stock_qty = p.get('Qty')
    in_stock = True if stock_qty is None else int(stock_qty) > 0

    results.append(
      SourceCandidate(
        platform='pchome24h',
        source_item_id=prod_id,
        title=title,
        price_twd=price,
        original_price=price,
        currency='TWD',
        in_stock=in_stock,
        url=f'https://24h.pchome.com.tw/prod/{prod_id}',
        image_url=img_url,
        store_name=store_name,
        store_type=store_type,
        is_official_or_direct=is_official,
      )
    )
  return results


class PChome24hAdapter(BaseSourceAdapter):
  platform_name = 'pchome24h'

  def __init__(self, timeout: float = 15.0):
    self.timeout = timeout

  async def search(self, query: str, limit: int = 8) -> List[SourceCandidate]:
    params = {'q': query, 'page': 1, 'sort': 'rnk/dc'}
    async with httpx.AsyncClient(headers=DEFAULT_HEADERS, timeout=self.timeout) as client:
      resp = await client.get(PCHOME_SEARCH_API, params=params)
      resp.raise_for_status()
      data = resp.json()
    return parse_pchome_search_results(data, limit=limit)

  async def fetch_item_status(
    self, source_item_id: str, url: str = ''
  ) -> Optional[SourceCandidate]:
    params = {'id': source_item_id, 'fields': 'Seq,Id,Name,Price,Qty,PicS'}
    async with httpx.AsyncClient(headers=DEFAULT_HEADERS, timeout=self.timeout) as client:
      resp = await client.get(PCHOME_PROD_API, params=params)
      if resp.status_code != 200:
        return None
      data = resp.json()

    # ecapi 回傳 dict keyed by "{id}-000" 或 list
    item_data: Optional[Dict[str, Any]] = None
    if isinstance(data, dict):
      for v in data.values():
        if isinstance(v, dict) and v.get('Id'):
          item_data = v
          break
    elif isinstance(data, list) and data:
      item_data = data[0]

    if not item_data:
      return None

    price_obj = item_data.get('Price')
    if isinstance(price_obj, dict):
      price = float(price_obj.get('P') or price_obj.get('M') or 0)
    else:
      price = float(price_obj or 0)
    if price <= 0:
      return None

    qty = int(item_data.get('Qty') or 0)
    pic_path = item_data.get('PicS') or ''
    img_url = f'{PCHOME_IMG_CDN}{pic_path}' if pic_path else None
    store_name, store_type, is_official = classify_pchome_store(item_data)

    return SourceCandidate(
      platform='pchome24h',
      source_item_id=source_item_id,
      title=(item_data.get('Name') or '').strip(),
      price_twd=price,
      original_price=price,
      currency='TWD',
      in_stock=qty > 0,
      url=url or f'https://24h.pchome.com.tw/prod/{source_item_id}',
      image_url=img_url,
      store_name=store_name,
      store_type=store_type,
      is_official_or_direct=is_official,
    )
