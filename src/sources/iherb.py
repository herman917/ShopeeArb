import json
import re
from typing import Any, Dict, List, Optional

from bs4 import BeautifulSoup
import httpx

from src.sources.base import BaseSourceAdapter, SourceCandidate, StoreType

IHERB_SEARCH_URL = 'https://tw.iherb.com/search'
IHERB_HEADERS = {
  'User-Agent': (
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
    'AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36'
  ),
  'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
  'Accept-Language': 'zh-TW,zh;q=0.9,en;q=0.8',
}


def _clean_twd_price(raw: Any) -> float:
  if raw is None:
    return 0.0
  text = re.sub(r'[^\d.]', '', str(raw))
  return float(text) if text else 0.0


def parse_iherb_search_html(html: str, limit: int = 8) -> List[SourceCandidate]:
  """解析 iHerb 台灣站搜尋頁 HTML (支援商品卡片與 JSON-LD)"""
  soup = BeautifulSoup(html, 'lxml')
  results: List[SourceCandidate] = []

  # 1. 優先解析商品卡片 div.product-cell-container / div.product
  cards = soup.select('div.product-cell-container, div.product')
  for card in cards:
    if len(results) >= limit:
      break

    link_el = card.select_one('a.product-link, a[href*="/pr/"]')
    if not link_el:
      continue
    href = link_el.get('href', '')
    url = href if href.startswith('http') else f'https://tw.iherb.com{href}'

    pid_match = re.search(r'/pr/[^/]+/(\d+)', url)
    prod_id = pid_match.group(1) if pid_match else str(card.get('data-product-id') or '')
    if not prod_id:
      continue

    title_el = card.select_one('.product-title, bdi, a.product-link[title]')
    title = (
      title_el.get('title') or title_el.get_text(strip=True)
      if title_el
      else link_el.get('title', '').strip()
    )
    price_el = card.select_one('.price, [data-ga-discount-price], bdi.price')
    price = _clean_twd_price(
      price_el.get('data-ga-discount-price') or price_el.get_text() if price_el else ''
    )
    if not title or price <= 0:
      continue

    img_el = card.select_one('img')
    img_url = img_el.get('src') or img_el.get('data-src') if img_el else None
    out_of_stock = bool(card.select_one('.out-of-stock, .notify-me'))

    results.append(
      SourceCandidate(
        platform='iherb',
        source_item_id=prod_id,
        title=title.strip(),
        price_twd=price,
        original_price=price,
        currency='TWD',
        in_stock=not out_of_stock,
        url=url,
        image_url=img_url,
        store_name='iHerb 官方直營',
        store_type=StoreType.PLATFORM_DIRECT,
        is_official_or_direct=True,
      )
    )

  if results:
    return results

  # 2. Fallback: 解析頁面內的 JSON-LD ItemList
  for script in soup.select('script[type="application/ld+json"]'):
    try:
      data = json.loads(script.string or '{}')
    except Exception:
      continue
    items = data.get('itemListElement') if isinstance(data, dict) else None
    if not isinstance(items, list):
      continue
    for entry in items[:limit]:
      item: Dict[str, Any] = entry.get('item') or entry
      url = item.get('url') or ''
      title = (item.get('name') or '').strip()
      offers = item.get('offers') or {}
      price = _clean_twd_price(offers.get('price'))
      pid_match = re.search(r'/pr/[^/]+/(\d+)', url)
      prod_id = pid_match.group(1) if pid_match else ''
      if prod_id and title and price > 0:
        results.append(
          SourceCandidate(
            platform='iherb',
            source_item_id=prod_id,
            title=title,
            price_twd=price,
            original_price=price,
            currency='TWD',
            in_stock='OutOfStock' not in str(offers.get('availability', '')),
            url=url,
            image_url=item.get('image'),
            store_name='iHerb 官方直營',
            store_type=StoreType.PLATFORM_DIRECT,
            is_official_or_direct=True,
          )
        )
  return results


class IHerbAdapter(BaseSourceAdapter):
  platform_name = 'iherb'

  def __init__(self, timeout: float = 15.0):
    self.timeout = timeout

  async def search(self, query: str, limit: int = 8) -> List[SourceCandidate]:
    async with httpx.AsyncClient(
      headers=IHERB_HEADERS, timeout=self.timeout, follow_redirects=True
    ) as client:
      resp = await client.get(IHERB_SEARCH_URL, params={'kw': query})
      if resp.status_code != 200:
        return []
      return parse_iherb_search_html(resp.text, limit=limit)

  async def fetch_item_status(
    self, source_item_id: str, url: str = ''
  ) -> Optional[SourceCandidate]:
    target_url = url or f'https://tw.iherb.com/pr/product/{source_item_id}'
    async with httpx.AsyncClient(
      headers=IHERB_HEADERS, timeout=self.timeout, follow_redirects=True
    ) as client:
      resp = await client.get(target_url)
      if resp.status_code != 200:
        return None
    soup = BeautifulSoup(resp.text, 'lxml')
    title_el = soup.select_one('h1#name, meta[property="og:title"]')
    price_el = soup.select_one('meta[property="og:price:amount"], #price')
    title = (
      title_el.get('content', '').strip()
      if title_el and title_el.has_attr('content')
      else (title_el.get_text(strip=True) if title_el else '')
    )
    price = _clean_twd_price(
      price_el.get('content') if price_el and price_el.has_attr('content') else (
        price_el.get_text() if price_el else ''
      )
    )
    if price <= 0:
      return None

    in_stock = 'OutOfStock' not in resp.text and '暫時缺貨' not in resp.text
    return SourceCandidate(
      platform='iherb',
      source_item_id=source_item_id,
      title=title or f'iHerb {source_item_id}',
      price_twd=price,
      original_price=price,
      currency='TWD',
      in_stock=in_stock,
      url=target_url,
      store_name='iHerb 官方直營',
      store_type=StoreType.PLATFORM_DIRECT,
      is_official_or_direct=True,
    )
