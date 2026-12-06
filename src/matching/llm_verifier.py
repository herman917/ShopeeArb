import json
import re
from typing import Optional

from openai import AsyncOpenAI
from pydantic import BaseModel

from src.config import EnvSettings
from src.matching.sanitizer import QUANTITY_PATTERN


class MatchVerificationResult(BaseModel):
  is_same_product: bool
  is_same_quantity: bool
  confidence: float
  reason: str


def _extract_pack_count(text: str) -> Optional[int]:
  m = re.search(r'(\d+)\s*(?:入|組|盒|包|瓶|罐|支)', text)
  return int(m.group(1)) if m else None


def rule_based_fallback_verify(
  shopee_title: str,
  shopee_sku: str,
  source_title: str,
) -> MatchVerificationResult:
  """當未設定 LLM API Key 或關閉 LLM 驗證時的輕量規則備援"""
  shopee_full = f'{shopee_title} {shopee_sku}'
  s_pack = _extract_pack_count(shopee_full) or 1
  src_pack = _extract_pack_count(source_title) or 1

  if s_pack != src_pack:
    return MatchVerificationResult(
      is_same_product=True,
      is_same_quantity=False,
      confidence=0.3,
      reason=f'規則偵測入數不一致：蝦皮 {s_pack} 入 vs 貨源 {src_pack} 入',
    )

  s_specs = set(q.lower().replace(' ', '') for q in QUANTITY_PATTERN.findall(shopee_full))
  src_specs = set(q.lower().replace(' ', '') for q in QUANTITY_PATTERN.findall(source_title))
  if s_specs and src_specs and not s_specs.intersection(src_specs):
    return MatchVerificationResult(
      is_same_product=False,
      is_same_quantity=False,
      confidence=0.4,
      reason=f'規則偵測規格差異：{s_specs} vs {src_specs}',
    )

  return MatchVerificationResult(
    is_same_product=True,
    is_same_quantity=True,
    confidence=0.78,
    reason='規則初篩通過（未啟用 LLM 深度驗證）',
  )


class LLMProductVerifier:
  """OpenAI / Gemini 相容的跨平台同款商品與入數驗證器"""

  def __init__(self, env: EnvSettings):
    self.env = env
    self.client: Optional[AsyncOpenAI] = None
    if env.llm_api_key and env.llm_api_key != 'your_api_key_here':
      self.client = AsyncOpenAI(
        api_key=env.llm_api_key,
        base_url=env.llm_base_url,
      )

  async def verify(
    self,
    shopee_title: str,
    shopee_sku: str,
    shopee_image_url: Optional[str],
    source_platform: str,
    source_title: str,
    source_image_url: Optional[str],
  ) -> MatchVerificationResult:
    if self.client is None:
      return rule_based_fallback_verify(shopee_title, shopee_sku, source_title)

    prompt = (
      '你是一位電商商品比對專家。請判斷以下「蝦皮商品(含SKU)」與「貨源平台商品」是否為完全相同的商品與相同入數/容量。\n'
      '特別注意排除「單入 vs 多入組」、「主機 vs 配件/保護殼」、「不同容量/型號」的誤判。\n\n'
      f'【蝦皮商品】\n標題：{shopee_title}\n規格(SKU)：{shopee_sku}\n\n'
      f'【貨源商品 ({source_platform})】\n標題：{source_title}\n\n'
      '請只回傳嚴格的 JSON 物件，不要包含 Markdown 標記：\n'
      '{"is_same_product": true/false, "is_same_quantity": true/false, "confidence": 0.0~1.0, "reason": "簡短繁體中文理由"}'
    )

    content: list = [{'type': 'text', 'text': prompt}]
    if shopee_image_url:
      content.append({'type': 'image_url', 'image_url': {'url': shopee_image_url}})
    if source_image_url:
      content.append({'type': 'image_url', 'image_url': {'url': source_image_url}})

    try:
      resp = await self.client.chat.completions.create(
        model=self.env.llm_model,
        messages=[{'role': 'user', 'content': content}],
        temperature=0.1,
        response_format={'type': 'json_object'},
      )
      raw_text = (resp.choices[0].message.content or '').strip()
      data = json.loads(raw_text)
      return MatchVerificationResult.model_validate(data)
    except Exception as exc:
      fallback = rule_based_fallback_verify(shopee_title, shopee_sku, source_title)
      fallback.reason = f'{fallback.reason} (LLM 呼叫失敗: {exc})'
      return fallback
