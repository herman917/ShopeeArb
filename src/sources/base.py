from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import Enum
from typing import List, Optional


class StoreType(str, Enum):
  OFFICIAL_FLAGSHIP = 'official_flagship'  # 官方旗艦店
  PLATFORM_DIRECT = 'platform_direct'      # 平台自營 (如 PChome 24h / momo 直營)
  MALL_VERIFIED = 'mall_verified'          # 商城認證
  THIRD_PARTY = 'third_party'              # 一般第三方賣家


@dataclass
class SourceCandidate:
  platform: str
  source_item_id: str
  title: str
  price_twd: float
  original_price: float
  currency: str
  in_stock: bool
  url: str
  image_url: Optional[str] = None
  store_name: Optional[str] = None
  store_type: StoreType = StoreType.THIRD_PARTY
  is_official_or_direct: bool = False


class BaseSourceAdapter(ABC):
  """可插拔貨源平台抽象基底類別"""

  platform_name: str = 'base'

  @abstractmethod
  async def search(self, query: str, limit: int = 8) -> List[SourceCandidate]:
    """依關鍵字搜尋貨源商品，回傳前 limit 筆候選"""

  @abstractmethod
  async def fetch_item_status(
    self, source_item_id: str, url: str = ''
  ) -> Optional[SourceCandidate]:
    """重新抓取單一貨源商品最新價格與庫存狀態 (供 Re-check 排程使用)"""
