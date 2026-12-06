import asyncio
import random
from pathlib import Path
from typing import List
from urllib.parse import quote

from playwright.async_api import Response, async_playwright

from src.config import ScraperConfig
from src.db.session import db_session
from src.shopee.parser import ParsedShopeeItem, extract_items_from_payload, upsert_shopee_items

try:
  from playwright_stealth import Stealth

  async def _apply_stealth(page) -> None:
    await Stealth().apply_stealth_async(page)
except Exception:
  try:
    from playwright_stealth import stealth_async

    async def _apply_stealth(page) -> None:
      await stealth_async(page)
  except Exception:

    async def _apply_stealth(page) -> None:
      return None


class ShopeePlaywrightScraper:
  """
  使用 Playwright + Stealth + 持久化 Cookie Context 抓取蝦皮搜尋與商品頁。
  透過監聽網路回應攔截 search_items 與 pdp/get_pc JSON，避免直接打 API 觸發風控。
  """

  def __init__(self, config: ScraperConfig):
    self.config = config
    self.user_data_dir = Path(config.user_data_dir)
    self.user_data_dir.mkdir(parents=True, exist_ok=True)

  async def search_and_collect(
    self,
    keyword: str,
    max_pages: int = 1,
    fetch_pdp_details: bool = False,
  ) -> List[ParsedShopeeItem]:
    collected: List[ParsedShopeeItem] = []

    async with async_playwright() as p:
      context = await p.chromium.launch_persistent_context(
        user_data_dir=str(self.user_data_dir),
        headless=self.config.headless,
        viewport={'width': 1366, 'height': 900},
        locale='zh-TW',
      )
      page = context.pages[0] if context.pages else await context.new_page()
      await _apply_stealth(page)

      async def on_response(response: Response):
        url = response.url
        if any(
          k in url
          for k in ('/api/v4/search/search_items', '/api/v4/pdp/get_pc', '/api/v4/item/get')
        ):
          try:
            if response.status == 200:
              payload = await response.json()
              items = extract_items_from_payload(payload)
              if items:
                collected.extend(items)
          except Exception:
            pass

      page.on('response', on_response)

      for page_idx in range(max_pages):
        encoded = quote(keyword)
        search_url = f'https://shopee.tw/search?keyword={encoded}&page={page_idx}&sortBy=sales'
        await page.goto(search_url, wait_until='domcontentloaded', timeout=45000)
        await asyncio.sleep(random.uniform(*self.config.request_delay_sec))
        # 模擬滾動以觸發圖片與分頁資料載入
        await page.mouse.wheel(0, 1200)
        await asyncio.sleep(1.5)

      if fetch_pdp_details and collected:
        unique_urls = list({item.url for item in collected})
        for url in unique_urls[:10]:
          await page.goto(url, wait_until='domcontentloaded', timeout=45000)
          await asyncio.sleep(random.uniform(*self.config.request_delay_sec))

      await context.close()

    if collected:
      with db_session() as session:
        upsert_shopee_items(session, collected)

    return collected
