import asyncio
from typing import List

from sqlalchemy.orm import Session

from src.calculator.profit import calculate_net_profit, is_in_active_price_ranges
from src.config import AppConfig, EnvSettings
from src.db.models import ArbitrageMatch, ShopeeProduct, ShopeeSKU, SourceProduct
from src.matching.image_hash import compute_image_phash_from_url, phash_distance
from src.matching.llm_verifier import LLMProductVerifier, rule_based_fallback_verify
from src.matching.sanitizer import check_blacklist, clean_shopee_title
from src.sources.base import BaseSourceAdapter, SourceCandidate
from src.sources.registry import PLATFORM_CATALOG, build_adapters


def _upsert_source_product(
  session: Session, candidate: SourceCandidate, phash_val: str | None
) -> SourceProduct:
  existing = (
    session.query(SourceProduct)
    .filter_by(platform=candidate.platform, source_item_id=candidate.source_item_id)
    .one_or_none()
  )
  if existing is None:
    src = SourceProduct(
      platform=candidate.platform,
      source_item_id=candidate.source_item_id,
      title=candidate.title,
      store_name=candidate.store_name,
      store_type=candidate.store_type.value,
      is_official_or_direct=candidate.is_official_or_direct,
      price_twd=candidate.price_twd,
      original_price=candidate.original_price,
      currency=candidate.currency,
      in_stock=candidate.in_stock,
      url=candidate.url,
      image_url=candidate.image_url,
      image_phash=phash_val,
    )
    session.add(src)
    session.flush()
    return src

  existing.title = candidate.title
  existing.store_name = candidate.store_name
  existing.store_type = candidate.store_type.value
  existing.is_official_or_direct = candidate.is_official_or_direct
  existing.price_twd = candidate.price_twd
  existing.original_price = candidate.original_price
  existing.in_stock = candidate.in_stock
  existing.image_url = candidate.image_url or existing.image_url
  if phash_val:
    existing.image_phash = phash_val
  return existing


async def run_matching_pipeline(
  session: Session,
  config: AppConfig,
  env: EnvSettings,
  adapters: List[BaseSourceAdapter] | None = None,
  selected_platforms: List[str] | None = None,
) -> int:
  """執行跨平台商品比對管線 (Step 1~4) 並寫入符合門檻的套利標的"""
  active_adapters = adapters or build_adapters(selected_platforms)
  verifier = LLMProductVerifier(env) if config.matching.enable_llm_verification else None

  products = session.query(ShopeeProduct).all()
  created_or_updated = 0

  for prod in products:
    # 品質與黑名單過濾
    matched_kw = check_blacklist(prod.title, config.anti_counterfeit.keyword_blacklist)
    if matched_kw:
      prod.is_blacklisted = True
      prod.blacklist_reason = f'命中黑名單關鍵字: {matched_kw}'
      continue

    if config.filters.shopee_quality.enable_rating_filter:
      if prod.rating < config.filters.shopee_quality.min_rating:
        continue
    if prod.monthly_sold_est < config.filters.shopee_quality.min_monthly_sales:
      continue

    # Step 1: 清洗標題
    cleaned = clean_shopee_title(prod.title, brand=prod.brand)
    prod.clean_title = cleaned.search_query
    if not prod.image_phash and prod.image_url:
      prod.image_phash = await compute_image_phash_from_url(prod.image_url)

    # Step 2: 並發搜尋各貨源平台前 N 筆候選
    search_tasks = [
      adapter.search(cleaned.search_query, limit=config.matching.candidates_per_source)
      for adapter in active_adapters
    ]
    adapter_results = await asyncio.gather(*search_tasks, return_exceptions=True)

    candidates: List[SourceCandidate] = []
    for res in adapter_results:
      if isinstance(res, list):
        candidates.extend(res)

    if config.anti_counterfeit.require_official_or_direct:
      candidates = [c for c in candidates if c.is_official_or_direct]
    elif config.anti_counterfeit.prefer_official_or_direct:
      candidates.sort(key=lambda c: (not c.is_official_or_direct, c.price_twd))

    # 針對每個可用 SKU 進行配對與淨利試算
    for sku in prod.skus:
      if not sku.is_available or not is_in_active_price_ranges(sku.price_twd, config.filters):
        continue
      if check_blacklist(sku.sku_name, config.anti_counterfeit.keyword_blacklist):
        continue

      for cand in candidates:
        if not cand.in_stock:
          continue

        # Step 3a: 價格合理性初篩 (依貨源平台幣別換算台幣)
        meta = PLATFORM_CATALOG.get(cand.platform)
        fx_override = meta.default_fx_rate if meta and cand.currency != 'TWD' else None
        ship_override = meta.default_shipping_twd if meta and meta.default_shipping_twd > 0 else None
        cand_twd = cand.price_twd * (fx_override or 1.0)
        price_ratio = cand_twd / sku.price_twd
        if not (config.matching.min_price_ratio <= price_ratio <= config.matching.max_price_ratio):
          continue

        # 先試算淨利，若未達目標淨利率則不必浪費 LLM token
        profit = calculate_net_profit(
          sku.price_twd,
          cand.price_twd,
          config.costs,
          fx_rate_override=fx_override,
          cross_border_shipping_override=ship_override,
        )
        if profit.estimated_net_margin_pct < config.filters.target_profit_margin_pct:
          continue

        # Step 3b: pHash 主圖相似度初篩
        cand_phash = await compute_image_phash_from_url(cand.image_url)
        dist = phash_distance(prod.image_phash, cand_phash)
        if dist is not None and dist > config.matching.phash_max_distance:
          continue

        # Step 4: LLM / VLM 同款與入數驗證
        if verifier is not None:
          verification = await verifier.verify(
            shopee_title=prod.title,
            shopee_sku=sku.sku_name,
            shopee_image_url=prod.image_url,
            source_platform=cand.platform,
            source_title=cand.title,
            source_image_url=cand.image_url,
          )
        else:
          verification = rule_based_fallback_verify(prod.title, sku.sku_name, cand.title)

        if (
          not verification.is_same_product
          or not verification.is_same_quantity
          or verification.confidence < config.matching.min_llm_confidence
        ):
          continue

        src_row = _upsert_source_product(session, cand, cand_phash)
        match_row = (
          session.query(ArbitrageMatch)
          .filter_by(shopee_sku_id=sku.id, source_product_id=src_row.id)
          .one_or_none()
        )
        if match_row is None:
          match_row = ArbitrageMatch(
            shopee_sku_id=sku.id,
            source_product_id=src_row.id,
            phash_distance=dist,
            is_same_product=verification.is_same_product,
            is_same_quantity=verification.is_same_quantity,
            ai_confidence=verification.confidence,
            ai_reason=verification.reason,
            shopee_price_twd=profit.shopee_price_twd,
            source_price_twd=profit.source_price_twd,
            platform_fees_twd=profit.total_platform_fees_twd,
            tax_twd=profit.business_tax_twd,
            other_costs_twd=profit.total_other_costs_twd,
            estimated_net_profit_twd=profit.estimated_net_profit_twd,
            estimated_net_margin_pct=profit.estimated_net_margin_pct,
            status='active',
          )
          session.add(match_row)
        else:
          match_row.phash_distance = dist
          match_row.is_same_product = verification.is_same_product
          match_row.is_same_quantity = verification.is_same_quantity
          match_row.ai_confidence = verification.confidence
          match_row.ai_reason = verification.reason
          match_row.shopee_price_twd = profit.shopee_price_twd
          match_row.source_price_twd = profit.source_price_twd
          match_row.platform_fees_twd = profit.total_platform_fees_twd
          match_row.tax_twd = profit.business_tax_twd
          match_row.other_costs_twd = profit.total_other_costs_twd
          match_row.estimated_net_profit_twd = profit.estimated_net_profit_twd
          match_row.estimated_net_margin_pct = profit.estimated_net_margin_pct
          match_row.status = 'active'

        created_or_updated += 1

  return created_or_updated
