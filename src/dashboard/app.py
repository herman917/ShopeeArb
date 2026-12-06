import asyncio
from io import BytesIO
from pathlib import Path
import sys

import pandas as pd
import streamlit as st

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
  sys.path.insert(0, str(ROOT_DIR))

from src.calculator.profit import calculate_net_profit
from src.config import CostsConfig, load_config, load_env
from src.db.models import ArbitrageMatch, ShopeeProduct, ShopeeSKU, SourceProduct
from src.db.session import db_session, init_db
from src.matching.pipeline import run_matching_pipeline
from src.scheduler.recheck import recheck_matches_async


def main() -> None:
  st.set_page_config(page_title='蝦皮選品與跨平台套利監控系統', layout='wide')
  init_db()
  config = load_config()
  env = load_env()

  st.title('蝦皮選品與跨平台套利監控系統 (MVP)')

  with st.sidebar:
    st.header('篩選與成本參數')
    min_margin = st.slider(
      '目標真實淨利率門檻 (%)',
      min_value=0.0,
      max_value=50.0,
      value=float(config.filters.target_profit_margin_pct),
      step=1.0,
    )
    min_price = st.number_input('蝦皮單價下限 (TWD)', min_value=0, value=0, step=100)
    max_price = st.number_input('蝦皮單價上限 (TWD)', min_value=0, value=50000, step=500)
    min_rating = st.slider(
      '蝦皮最低評價星等',
      min_value=0.0,
      max_value=5.0,
      value=float(config.filters.shopee_quality.min_rating),
      step=0.1,
    )
    min_monthly_sales = st.number_input(
      '蝦皮最低月銷量',
      min_value=0,
      value=int(config.filters.shopee_quality.min_monthly_sales),
      step=50,
    )
    only_official = st.checkbox(
      '僅顯示官方旗艦 / 平台自營 / 商城認證',
      value=config.anti_counterfeit.require_official_or_direct,
    )
    only_in_stock = st.checkbox('僅顯示貨源有庫存', value=True)

    st.divider()
    st.subheader('即時成本微調')
    commission_rate = st.number_input(
      '蝦皮成交手續費率',
      min_value=0.0,
      max_value=0.3,
      value=float(config.costs.shopee_commission_rate),
      step=0.005,
      format='%.3f',
    )
    payment_rate = st.number_input(
      '金流服務費率',
      min_value=0.0,
      max_value=0.1,
      value=float(config.costs.payment_processing_rate),
      step=0.005,
      format='%.3f',
    )
    campaign_rate = st.number_input(
      '活動加碼費率',
      min_value=0.0,
      max_value=0.2,
      value=float(config.costs.campaign_addon_rate),
      step=0.005,
      format='%.3f',
    )
    tax_rate = st.number_input(
      '營業稅率',
      min_value=0.0,
      max_value=0.15,
      value=float(config.costs.business_tax_rate),
      step=0.01,
      format='%.2f',
    )
    packaging_twd = st.number_input(
      '單件包材與雜費 (TWD)',
      min_value=0.0,
      value=float(config.costs.packaging_and_misc_twd),
      step=5.0,
    )

    st.divider()
    col_btn1, col_btn2 = st.columns(2)
    with col_btn1:
      if st.button('執行比對管線', use_container_width=True):
        with st.spinner('正在比對貨源與計算淨利...'):
          with db_session() as session:
            updated = asyncio.run(run_matching_pipeline(session, config, env))
        st.success(f'比對完成，更新 {updated} 筆套利標的')
    with col_btn2:
      if st.button('Re-check 價格庫存', use_container_width=True):
        with st.spinner('正在向貨源平台確認最新價格與庫存...'):
          with db_session() as session:
            stats = asyncio.run(recheck_matches_async(session, config))
        st.success(f'重檢完成：{stats}')

  live_costs = CostsConfig(
    shopee_commission_rate=commission_rate,
    payment_processing_rate=payment_rate,
    campaign_addon_rate=campaign_rate,
    business_tax_rate=tax_rate,
    tax_on_gross_revenue=config.costs.tax_on_gross_revenue,
    packaging_and_misc_twd=packaging_twd,
    cross_border_shipping_twd=config.costs.cross_border_shipping_twd,
    fx_rate=config.costs.fx_rate,
  )

  with db_session() as session:
    rows = (
      session.query(ArbitrageMatch, ShopeeSKU, ShopeeProduct, SourceProduct)
      .join(ShopeeSKU, ArbitrageMatch.shopee_sku_id == ShopeeSKU.id)
      .join(ShopeeProduct, ShopeeSKU.product_id == ShopeeProduct.id)
      .join(SourceProduct, ArbitrageMatch.source_product_id == SourceProduct.id)
      .all()
    )

  records = []
  for match, sku, prod, src in rows:
    if not (min_price <= sku.price_twd <= max_price):
      continue
    if prod.rating < min_rating or prod.monthly_sold_est < min_monthly_sales:
      continue
    if only_official and not src.is_official_or_direct:
      continue
    if only_in_stock and not src.in_stock:
      continue

    recalc = calculate_net_profit(sku.price_twd, src.price_twd, live_costs)
    if recalc.estimated_net_margin_pct < min_margin:
      continue

    records.append(
      {
        '蝦皮商品名稱': prod.title,
        '規格(SKU)': sku.sku_name,
        '蝦皮單價': recalc.shopee_price_twd,
        '蝦皮評價': prod.rating,
        '月銷量': prod.monthly_sold_est,
        '蝦皮連結': prod.url,
        '貨源平台名稱': src.platform,
        '貨源商品名稱': src.title,
        '貨源店家類型': f"{src.store_type} ({'自營/旗艦' if src.is_official_or_direct else '第三方'})",
        '貨源單價': recalc.source_price_twd,
        '貨源連結': src.url,
        '預估平台扣費': recalc.total_platform_fees_twd,
        '預估淨利金額': recalc.estimated_net_profit_twd,
        '預估淨利率 (%)': recalc.estimated_net_margin_pct,
        'AI 同款信心分數': match.ai_confidence,
        'AI 判斷理由': match.ai_reason or '',
        '庫存狀態': '有貨' if src.in_stock else '缺貨',
      }
    )

  df = pd.DataFrame(records)

  col1, col2, col3 = st.columns(3)
  col1.metric('符合條件套利標的數', len(df))
  col2.metric(
    '平均真實淨利率 (%)',
    f"{df['預估淨利率 (%)'].mean():.2f}%" if not df.empty else '0.00%',
  )
  col3.metric(
    '最高單件預估淨利 (TWD)',
    f"{df['預估淨利金額'].max():.0f}" if not df.empty else '0',
  )

  if df.empty:
    st.info('目前資料庫尚無符合條件的套利標的。請先透過 Chrome Extension 或 CLI 採集蝦皮商品，再執行比對管線。')
  else:
    df = df.sort_values(by='預估淨利率 (%)', ascending=False).reset_index(drop=True)
    st.dataframe(
      df,
      use_container_width=True,
      column_config={
        '蝦皮連結': st.column_config.LinkColumn('蝦皮連結'),
        '貨源連結': st.column_config.LinkColumn('貨源連結'),
      },
    )

    exp1, exp2 = st.columns(2)
    with exp1:
      csv_bytes = df.to_csv(index=False).encode('utf-8-sig')
      st.download_button(
        label='匯出 CSV 報表',
        data=csv_bytes,
        file_name='shopee_arbitrage_report.csv',
        mime='text/csv',
        use_container_width=True,
      )
    with exp2:
      excel_buf = BytesIO()
      with pd.ExcelWriter(excel_buf, engine='openpyxl') as writer:
        df.to_excel(writer, index=False, sheet_name='套利報表')
      st.download_button(
        label='匯出 Excel (.xlsx) 報表',
        data=excel_buf.getvalue(),
        file_name='shopee_arbitrage_report.xlsx',
        mime='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        use_container_width=True,
      )


if __name__ == '__main__':
  main()
