from dataclasses import dataclass
from typing import Dict, List

from src.sources.base import BaseSourceAdapter
from src.sources.cross_border import (
  AmazonJPAdapter,
  JDAdapter,
  PinduoduoAdapter,
  TmallAdapter,
)
from src.sources.iherb import IHerbAdapter
from src.sources.momo import MomoAdapter
from src.sources.pchome import PChome24hAdapter
from src.sources.taobao_1688 import Alibaba1688Adapter, TaobaoAdapter


@dataclass(frozen=True)
class PlatformMeta:
  key: str
  label: str
  currency: str
  default_fx_rate: float
  default_shipping_twd: float
  implemented: bool


PLATFORM_CATALOG: Dict[str, PlatformMeta] = {
  'pchome24h': PlatformMeta('pchome24h', 'PChome 24h', 'TWD', 1.0, 0.0, True),
  'momo': PlatformMeta('momo', 'momo 購物網', 'TWD', 1.0, 0.0, True),
  'iherb': PlatformMeta('iherb', 'iHerb', 'TWD', 1.0, 0.0, True),
  'amazon_jp': PlatformMeta('amazon_jp', '日本亞馬遜 (待接)', 'JPY', 0.215, 250.0, False),
  '1688': PlatformMeta('1688', '1688 批發 (待接)', 'CNY', 4.5, 90.0, False),
  'taobao': PlatformMeta('taobao', '淘寶 Taobao (待接)', 'CNY', 4.5, 90.0, False),
  'tmall': PlatformMeta('tmall', '天貓 Tmall (待接)', 'CNY', 4.5, 90.0, False),
  'jd': PlatformMeta('jd', '京東 JD.com (待接)', 'CNY', 4.5, 110.0, False),
  'pinduoduo': PlatformMeta('pinduoduo', '拼多多 (待接)', 'CNY', 4.5, 90.0, False),
}


def build_adapters(selected_platforms: List[str] | None = None) -> List[BaseSourceAdapter]:
  factory = {
    'pchome24h': PChome24hAdapter,
    'momo': MomoAdapter,
    'iherb': IHerbAdapter,
    'amazon_jp': AmazonJPAdapter,
    '1688': Alibaba1688Adapter,
    'taobao': TaobaoAdapter,
    'tmall': TmallAdapter,
    'jd': JDAdapter,
    'pinduoduo': PinduoduoAdapter,
  }
  keys = selected_platforms or ['pchome24h', 'momo']
  return [factory[k]() for k in keys if k in factory]
