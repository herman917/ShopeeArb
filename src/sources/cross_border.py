from typing import List, Optional

from src.sources.base import BaseSourceAdapter, SourceCandidate


class AmazonJPAdapter(BaseSourceAdapter):
  """預留日本亞馬遜 (Amazon.co.jp) Adapter 介面（建議串接 PA-API 5.0 或 SERP API）"""

  platform_name = 'amazon_jp'

  async def search(self, query: str, limit: int = 8) -> List[SourceCandidate]:
    raise NotImplementedError('Amazon JP Adapter 尚未實作：請串接 Amazon PA-API 5.0 或第三方 SERP API')

  async def fetch_item_status(
    self, source_item_id: str, url: str = ''
  ) -> Optional[SourceCandidate]:
    raise NotImplementedError('Amazon JP Adapter 尚未實作')


class IHerbAdapter(BaseSourceAdapter):
  """預留 iHerb Adapter 介面（保健食品/美妝套利高可行，支援台幣直寄）"""

  platform_name = 'iherb'

  async def search(self, query: str, limit: int = 8) -> List[SourceCandidate]:
    raise NotImplementedError('iHerb Adapter 尚未實作：可透過 Playwright Stealth 搜尋頁攔截接入')

  async def fetch_item_status(
    self, source_item_id: str, url: str = ''
  ) -> Optional[SourceCandidate]:
    raise NotImplementedError('iHerb Adapter 尚未實作')


class TmallAdapter(BaseSourceAdapter):
  """預留天貓 (Tmall) Adapter 介面（高風控，建議走淘寶聯盟 API 或 Chrome Extension 攔截）"""

  platform_name = 'tmall'

  async def search(self, query: str, limit: int = 8) -> List[SourceCandidate]:
    raise NotImplementedError('Tmall Adapter 尚未實作：請串接天貓/淘寶開放平台 API 或 Extension 攔截')

  async def fetch_item_status(
    self, source_item_id: str, url: str = ''
  ) -> Optional[SourceCandidate]:
    raise NotImplementedError('Tmall Adapter 尚未實作')


class JDAdapter(BaseSourceAdapter):
  """預留京東 (JD.com) Adapter 介面（建議使用持久化登入 Cookie 或第三方 API）"""

  platform_name = 'jd'

  async def search(self, query: str, limit: int = 8) -> List[SourceCandidate]:
    raise NotImplementedError('JD Adapter 尚未實作：請串接京東聯盟 API 或 Playwright 登入態抓取')

  async def fetch_item_status(
    self, source_item_id: str, url: str = ''
  ) -> Optional[SourceCandidate]:
    raise NotImplementedError('JD Adapter 尚未實作')


class PinduoduoAdapter(BaseSourceAdapter):
  """預留拼多多 (Pinduoduo) Adapter 介面（無網頁公開端且反爬極強，僅建議走多多客/商業 API）"""

  platform_name = 'pinduoduo'

  async def search(self, query: str, limit: int = 8) -> List[SourceCandidate]:
    raise NotImplementedError('Pinduoduo Adapter 尚未實作：僅建議串接多多客官方聯盟或商業數據 API')

  async def fetch_item_status(
    self, source_item_id: str, url: str = ''
  ) -> Optional[SourceCandidate]:
    raise NotImplementedError('Pinduoduo Adapter 尚未實作')
