from dataclasses import dataclass
from typing import Optional

from src.config import CostsConfig, FiltersConfig


@dataclass(frozen=True)
class ProfitBreakdown:
  """蝦皮真實淨利試算結果明細"""

  shopee_price_twd: float
  source_price_original: float
  source_price_twd: float
  commission_fee_twd: float
  payment_fee_twd: float
  campaign_fee_twd: float
  total_platform_fees_twd: float
  business_tax_twd: float
  packaging_and_misc_twd: float
  cross_border_shipping_twd: float
  total_other_costs_twd: float
  total_cost_twd: float
  estimated_net_profit_twd: float
  estimated_net_margin_pct: float


def calculate_net_profit(
  shopee_price_twd: float,
  source_price: float,
  costs: CostsConfig,
  fx_rate_override: Optional[float] = None,
  cross_border_shipping_override: Optional[float] = None,
) -> ProfitBreakdown:
  """
  計算真實淨利與真實淨利率：
  - 平台扣費 = 蝦皮售價 * (成交手續費率 + 金流服務費率 + 活動加碼費率)
  - 貨源台幣成本 = 貨源原幣單價 * 匯率
  - 營業稅 = 若 tax_on_gross_revenue 為 True -> 蝦皮售價 * 營業稅率
             否則 -> max(0, 蝦皮售價 - 貨源台幣成本 - 平台扣費) * 營業稅率
  - 其他成本 = 單件包材與雜費 + 跨境運費
  - 預估淨利 = 蝦皮售價 - 貨源台幣成本 - 平台扣費 - 營業稅 - 其他成本
  - 真實淨利率 (%) = (預估淨利 / 蝦皮售價) * 100
  """
  if shopee_price_twd <= 0:
    raise ValueError('shopee_price_twd 必須大於 0')
  if source_price < 0:
    raise ValueError('source_price 不可為負數')

  fx = fx_rate_override if fx_rate_override is not None else costs.fx_rate
  shipping = (
    cross_border_shipping_override
    if cross_border_shipping_override is not None
    else costs.cross_border_shipping_twd
  )

  source_price_twd = round(source_price * fx, 2)
  commission_fee = round(shopee_price_twd * costs.shopee_commission_rate, 2)
  payment_fee = round(shopee_price_twd * costs.payment_processing_rate, 2)
  campaign_fee = round(shopee_price_twd * costs.campaign_addon_rate, 2)
  total_platform_fees = round(commission_fee + payment_fee + campaign_fee, 2)

  if costs.tax_on_gross_revenue:
    business_tax = round(shopee_price_twd * costs.business_tax_rate, 2)
  else:
    taxable_base = max(0.0, shopee_price_twd - source_price_twd - total_platform_fees)
    business_tax = round(taxable_base * costs.business_tax_rate, 2)

  other_costs = round(costs.packaging_and_misc_twd + shipping, 2)
  total_cost = round(source_price_twd + total_platform_fees + business_tax + other_costs, 2)
  net_profit = round(shopee_price_twd - total_cost, 2)
  net_margin_pct = round((net_profit / shopee_price_twd) * 100.0, 2)

  return ProfitBreakdown(
    shopee_price_twd=round(shopee_price_twd, 2),
    source_price_original=round(source_price, 2),
    source_price_twd=source_price_twd,
    commission_fee_twd=commission_fee,
    payment_fee_twd=payment_fee,
    campaign_fee_twd=campaign_fee,
    total_platform_fees_twd=total_platform_fees,
    business_tax_twd=business_tax,
    packaging_and_misc_twd=round(costs.packaging_and_misc_twd, 2),
    cross_border_shipping_twd=round(shipping, 2),
    total_other_costs_twd=other_costs,
    total_cost_twd=total_cost,
    estimated_net_profit_twd=net_profit,
    estimated_net_margin_pct=net_margin_pct,
  )


def is_in_active_price_ranges(price_twd: float, filters: FiltersConfig) -> bool:
  active = filters.get_active_ranges()
  if not active:
    return True
  return any(r.min <= price_twd <= r.max for r in active)
