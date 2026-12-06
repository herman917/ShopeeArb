import pytest

from src.calculator.profit import calculate_net_profit, is_in_active_price_ranges
from src.config import CostsConfig, FiltersConfig, PriceRangeConfig


def test_calculate_net_profit_standard_twd():
  costs = CostsConfig(
    shopee_commission_rate=0.055,
    payment_processing_rate=0.02,
    campaign_addon_rate=0.02,
    business_tax_rate=0.05,
    tax_on_gross_revenue=True,
    packaging_and_misc_twd=15.0,
    cross_border_shipping_twd=0.0,
    fx_rate=1.0,
  )
  # 蝦皮售價 2000，貨源 1300
  # 平台費 = 2000 * (0.055 + 0.02 + 0.02) = 190
  # 營業稅 = 2000 * 0.05 = 100
  # 包材 = 15
  # 總成本 = 1300 + 190 + 100 + 15 = 1605
  # 淨利 = 2000 - 1605 = 395, 淨利率 = 19.75%
  res = calculate_net_profit(shopee_price_twd=2000.0, source_price=1300.0, costs=costs)
  assert res.total_platform_fees_twd == 190.0
  assert res.business_tax_twd == 100.0
  assert res.estimated_net_profit_twd == 395.0
  assert res.estimated_net_margin_pct == 19.75


def test_calculate_net_profit_cross_border_rmb():
  costs = CostsConfig(
    shopee_commission_rate=0.05,
    payment_processing_rate=0.02,
    campaign_addon_rate=0.0,
    business_tax_rate=0.05,
    tax_on_gross_revenue=False,
    packaging_and_misc_twd=20.0,
    cross_border_shipping_twd=60.0,
    fx_rate=4.5,
  )
  # 蝦皮售價 1000，1688 貨源 100 RMB * 4.5 = 450 TWD
  # 平台費 = 1000 * 0.07 = 70
  # 稅基 = 1000 - 450 - 70 = 480 -> 稅 = 24
  # 其他 = 20 + 60 = 80
  # 淨利 = 1000 - (450 + 70 + 24 + 80) = 376
  res = calculate_net_profit(shopee_price_twd=1000.0, source_price=100.0, costs=costs)
  assert res.source_price_twd == 450.0
  assert res.business_tax_twd == 24.0
  assert res.estimated_net_profit_twd == 376.0
  assert res.estimated_net_margin_pct == 37.6


def test_calculate_net_profit_invalid_price():
  with pytest.raises(ValueError):
    calculate_net_profit(0, 100, CostsConfig())
  with pytest.raises(ValueError):
    calculate_net_profit(500, -10, CostsConfig())


def test_price_ranges_filter():
  filters = FiltersConfig(
    price_ranges=[
      PriceRangeConfig(label='<1000', min=0, max=999),
      PriceRangeConfig(label='1000-2000', min=1000, max=2000),
    ],
    active_price_range_labels=['1000-2000'],
  )
  assert is_in_active_price_ranges(1500, filters) is True
  assert is_in_active_price_ranges(500, filters) is False
