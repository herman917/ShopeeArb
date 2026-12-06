from typing import List, Optional

from src.sources.base import BaseSourceAdapter, SourceCandidate


class Alibaba1688Adapter(BaseSourceAdapter):
  """預留 1688 貨源 Adapter 介面 (第二階段擴充)"""

  platform_name = '1688'

  async def search(self, query: str, limit: int = 8) -> List[SourceCandidate]:
    raise NotImplementedError('1688 Adapter 尚未實作：請串接 1688 開放平台 API 或 Playwright 登入態抓取')

  async def fetch_item_status(
    self, source_item_id: str, url: str = ''
  ) -> Optional[SourceCandidate]:
    raise NotImplementedError('1688 Adapter 尚未實作')


class TaobaoAdapter(BaseSourceAdapter):
  """預留淘寶貨源 Adapter 介面 (第二階段擴充)"""

  platform_name = 'taobao'

  async def search(self, query: str, limit: int = 8) -> List[SourceCandidate]:
    raise NotImplementedError('Taobao Adapter 尚未實作：請串接淘寶聯盟 API 或 Playwright 登入態抓取')

  async def fetch_item_status(
    self, source_item_id: str, url: str = ''
  ) -> Optional[SourceCandidate]:
    raise NotImplementedError('Taobao Adapter 尚未實作')
