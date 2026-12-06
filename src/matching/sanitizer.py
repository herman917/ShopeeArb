from dataclasses import dataclass
import re
from typing import List, Optional

MARKETING_NOISE_PATTERNS = [
  r'【[^】]*】',
  r'\[[^\]]*\]',
  r'\([^)]*(?:免運|現貨|出貨|折扣|優惠|保固|公司貨|正品|限時)[^)]*\)',
  r'🔥|⚡|✨|💥|🎉|👍|💯|🚀|❤️|⭐',
  r'(?:台灣現貨|台灣出貨|快速出貨|24H出貨|隔日到貨|隔日達|免運費|免運|限時特價|特價|下殺|賠本|熱銷|爆款|蝦皮代開發票|開發票|電子發票|原廠公司貨|全新未拆|全新正品|公司貨|正品保證)',
]

QUANTITY_PATTERN = re.compile(
  r'(\d+\s*(?:入|組|盒|瓶|罐|包|片|顆|粒|條|支|ml|ML|l|L|g|G|kg|KG|W|w|GB|TB))'
)


@dataclass
class CleanedTitleResult:
  search_query: str
  quantities: List[str]


def check_blacklist(text: str, blacklist: List[str]) -> Optional[str]:
  lower_text = text.lower()
  for kw in blacklist:
    if kw.strip() and kw.strip().lower() in lower_text:
      return kw.strip()
  return None


def clean_shopee_title(title: str, brand: Optional[str] = None) -> CleanedTitleResult:
  """移除行銷干擾詞，保留品牌、型號與容量/入數等關鍵規格"""
  cleaned = title
  for pattern in MARKETING_NOISE_PATTERNS:
    cleaned = re.sub(pattern, ' ', cleaned, flags=re.IGNORECASE)

  cleaned = re.sub(r'[/|｜,+＊*!！?？~～]+', ' ', cleaned)
  cleaned = re.sub(r'\s+', ' ', cleaned).strip()

  if brand and brand.lower() not in cleaned.lower():
    cleaned = f'{brand} {cleaned}'

  quantities = QUANTITY_PATTERN.findall(cleaned)
  # 限制搜尋字串長度避免電商搜尋引擎過嚴查無結果
  tokens = cleaned.split()
  search_query = ' '.join(tokens[:8])
  return CleanedTitleResult(search_query=search_query, quantities=quantities)
