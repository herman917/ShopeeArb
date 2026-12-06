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
from src.dashboard.demo_data import (
  import_uploaded_json,
  import_uploaded_sqlite,
  load_demo_shopee_items,
)
from src.db.models import ArbitrageMatch, ShopeeProduct, ShopeeSKU, SourceProduct
from src.db.session import db_session, init_db
from src.matching.pipeline import run_matching_pipeline
from src.scheduler.recheck import recheck_matches_async
from src.sources.registry import PLATFORM_CATALOG


def _inject_mobile_css() -> None:
  st.markdown(
    """
    <style>
      .block-container {
        padding-top: 1.2rem;
        padding-left: 0.9rem;
        padding-right: 0.9rem;
        max-width: 960px;
      }
      .arb-card {
        border: 1px solid #e5e7eb;
        border-radius: 12px;
        padding: 12px 14px;
        margin-bottom: 12px;
        background: #ffffff;
        box-shadow: 0 1px 3px rgba(0, 0, 0, 0.05);
        word-break: break-word;
        overflow-wrap: anywhere;
      }
      .arb-title {
        font-size: 0.98rem;
        font-weight: 700;
        color: #111827;
        margin-bottom: 4px;
      }
      .arb-sub {
        font-size: 0.84rem;
        color: #4b5563;
        margin-bottom: 8px;
      }
      .arb-grid {
        display: grid;
        grid-template-columns: repeat(2, minmax(0, 1fr));
        gap: 6px 10px;
        font-size: 0.86rem;
        margin-bottom: 8px;
      }
      .arb-profit {
        font-size: 0.96rem;
        font-weight: 700;
        color: #059669;
      }
      .arb-badge {
        display: inline-block;
        padding: 2px 8px;
        border-radius: 999px;
        font-size: 0.76rem;
        background: #eff6ff;
        color: #1d4ed8;
        margin-right: 6px;
      }
    </style>
    """,
    unsafe_allow_html=True,
  )


def _render_mobile_cards(df: pd.DataFrame) -> None:
  for _, row in df.iterrows():
    st.markdown(
      f"""
      <div class="arb-card">
        <div class="arb-title">{row['蝦皮商品名稱']}</div>
        <div class="arb-sub">
          <span class="arb-badge">{row['貨源平台名稱']}</span>
          <span class="arb-badge">{row['庫存狀態']}</span>
          規格：{row['規格(SKU)']}
        </div>
        <div class="arb-grid">
          <div>蝦皮價：<b>${row['蝦皮單價']:,.0f}</b></div>
          <div>貨源價：<b>${row['貨源單價']:,.0f}</b></div>
          <div>評價/月銷：<b>{row['蝦皮評價']}★ / {row['月銷量']}</b></div>
          <div>平台扣費：<b>${row['預估平台扣費']:,.0f}</b></div>
          <div class="arb-profit">淨利：${row['預估淨利金額']:,.0f}</div>
          <div class="arb-profit">淨利率：{row['預估淨利率 (%)']:.2f}%</div>
        </div>
        <div class="arb-sub">
          貨源：{row['貨源商品名稱']}<br/>
          店家：{row['貨源店家類型']}<br/>
          AI 信心：<b>{row['AI 同款信心分數']:.2f}</b>｜{row['AI 判斷理由']}
        </div>
      </div>
      """,
      unsafe_allow_html=True,
    )
    link_col1, link_col2 = st.columns(2)
    with link_col1:
      st.link_button('開啟蝦皮賣場', row['蝦皮連結'], use_container_width=True)
    with link_col2:
      st.link_button('開啟貨源頁面', row['貨源連結'], use_container_width=True)


def main() -> None:
  st.set_page_config(
    page_title='蝦皮選品與跨平台套利監控系統',
    layout='centered',
    initial_sidebar_state='collapsed',
  )
  _inject_mobile_css()
  init_db()
  config = load_config()
  env = load_env()

  st.title('蝦皮選品與跨平台套利監控')

  # 1. 首頁：篩選與成本參數 (手機直向友善)
  with st.expander('篩選與成本參數', expanded=True):
    platform_options = list(PLATFORM_CATALOG.keys())
    selected_platforms = st.multiselect(
      '貨源平台（可複選）',
      options=platform_options,
      default=['pchome24h', 'momo', 'iherb'],
      format_func=lambda k: PLATFORM_CATALOG[k].label,
    )
    min_margin = st.slider(
      '目標真實淨利率門檻 (%)',
      min_value=0.0,
      max_value=50.0,
      value=float(config.filters.target_profit_margin_pct),
      step=1.0,
    )
    p_col1, p_col2 = st.columns(2)
    with p_col1:
      min_price = st.number_input('蝦皮單價下限 (TWD)', min_value=0, value=0, step=100)
    with p_col2:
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
    st.button('查詢套利結果', type='primary', use_container_width=True)

  with st.expander('即時成本微調', expanded=False):
    c_col1, c_col2 = st.columns(2)
    with c_col1:
      commission_rate = st.number_input(
        '蝦皮成交手續費率',
        min_value=0.0,
        max_value=0.3,
        value=float(config.costs.shopee_commission_rate),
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
    with c_col2:
      payment_rate = st.number_input(
        '金流服務費率',
        min_value=0.0,
        max_value=0.1,
        value=float(config.costs.payment_processing_rate),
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

  # 2. 資料匯入與測試操作 (直接放在首頁)
  with st.expander('資料匯入、比對與重檢', expanded=False):
    uploaded_file = st.file_uploader(
      '上傳蝦皮 JSON 或本機 arbitrage.db',
      type=['json', 'db', 'sqlite'],
      help='可上傳從蝦皮攔截到的 search_items/pdp JSON，或本機產生的 arbitrage.db',
    )
    if uploaded_file is not None and st.button('匯入上傳檔案', use_container_width=True):
      raw_bytes = uploaded_file.getvalue()
      try:
        if uploaded_file.name.endswith('.json'):
          parsed_cnt, saved_cnt = import_uploaded_json(raw_bytes)
          st.success(f'JSON 匯入成功：解析 {parsed_cnt} 筆，寫入 {saved_cnt} 筆商品')
        else:
          saved_path = import_uploaded_sqlite(raw_bytes)
          st.success(f'SQLite 資料庫已匯入至 {saved_path.name}')
        st.rerun()
      except Exception as exc:
        st.error(f'匯入失敗：{exc}')

    if st.button('一鍵載入範例並試跑比對', use_container_width=True):
      with st.spinner('正在載入範例商品並即時比對所選貨源平台...'):
        loaded_cnt = load_demo_shopee_items()
        with db_session() as session:
          matched_cnt = asyncio.run(
            run_matching_pipeline(
              session, config, env, selected_platforms=selected_platforms
            )
          )
      st.success(f'已載入 {loaded_cnt} 筆範例蝦皮商品，完成比對 {matched_cnt} 筆標的')
      st.rerun()

    op_col1, op_col2 = st.columns(2)
    with op_col1:
      if st.button('執行比對管線', use_container_width=True):
        with st.spinner('正在比對貨源與計算淨利...'):
          with db_session() as session:
            updated = asyncio.run(
              run_matching_pipeline(
                session, config, env, selected_platforms=selected_platforms
              )
            )
        st.success(f'比對完成，更新 {updated} 筆套利標的')
    with op_col2:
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
    shopee_total = session.query(ShopeeProduct).count()
    rows = (
      session.query(ArbitrageMatch, ShopeeSKU, ShopeeProduct, SourceProduct)
      .join(ShopeeSKU, ArbitrageMatch.shopee_sku_id == ShopeeSKU.id)
      .join(ShopeeProduct, ShopeeSKU.product_id == ShopeeProduct.id)
      .join(SourceProduct, ArbitrageMatch.source_product_id == SourceProduct.id)
      .all()
    )

  st.caption(f'資料庫狀態：目前共有 {shopee_total} 筆蝦皮商品、{len(rows)} 筆已配對紀錄')

  records = []
  for match, sku, prod, src in rows:
    if selected_platforms and src.platform not in selected_platforms:
      continue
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

  m_col1, m_col2, m_col3 = st.columns(3)
  m_col1.metric('符合標的數', len(df))
  m_col2.metric(
    '平均淨利率',
    f"{df['預估淨利率 (%)'].mean():.1f}%" if not df.empty else '0.0%',
  )
  m_col3.metric(
    '最高單件淨利',
    f"${df['預估淨利金額'].max():.0f}" if not df.empty else '$0',
  )

  if df.empty:
    st.info('目前尚無符合條件的套利標的。請展開上方「資料匯入、比對與重檢」，點擊「一鍵載入範例並試跑比對」或上傳資料。')
  else:
    df = df.sort_values(by='預估淨利率 (%)', ascending=False).reset_index(drop=True)
    view_mode = st.radio(
      '結果顯示方式',
      options=['卡片檢視 (手機直向推薦)', '表格檢視'],
      horizontal=True,
    )

    if view_mode.startswith('卡片'):
      _render_mobile_cards(df)
    else:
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
