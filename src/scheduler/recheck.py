import asyncio
from datetime import datetime, timezone
from typing import Dict

from apscheduler.schedulers.blocking import BlockingScheduler
from sqlalchemy.orm import Session

from src.calculator.profit import calculate_net_profit
from src.config import AppConfig, load_config
from src.db.models import ArbitrageMatch, PriceSnapshot
from src.db.session import db_session
from src.sources.base import BaseSourceAdapter
from src.sources.momo import MomoAdapter
from src.sources.pchome import PChome24hAdapter


def _build_adapter_map() -> Dict[str, BaseSourceAdapter]:
  return {
    'pchome24h': PChome24hAdapter(),
    'momo': MomoAdapter(),
  }


async def recheck_matches_async(session: Session, config: AppConfig) -> Dict[str, int]:
  """重新檢查所有已配對貨源的最新價格與庫存，並更新淨利與歷史快照"""
  adapters = _build_adapter_map()
  matches = session.query(ArbitrageMatch).all()
  stats = {'checked': 0, 'active': 0, 'out_of_stock': 0, 'margin_dropped': 0, 'failed': 0}

  for match in matches:
    src = match.source_product
    sku = match.shopee_sku
    adapter = adapters.get(src.platform)
    if not adapter:
      continue

    stats['checked'] += 1
    try:
      latest = await adapter.fetch_item_status(src.source_item_id, url=src.url)
    except Exception:
      stats['failed'] += 1
      continue

    if latest is None:
      stats['failed'] += 1
      continue

    src.price_twd = latest.price_twd
    src.original_price = latest.original_price
    src.in_stock = latest.in_stock
    src.last_checked_at = datetime.now(timezone.utc)

    session.add(
      PriceSnapshot(
        entity_type='source',
        source_product_id=src.id,
        price_twd=latest.price_twd,
        stock_or_sold=1 if latest.in_stock else 0,
        in_stock=latest.in_stock,
      )
    )

    profit = calculate_net_profit(sku.price_twd, latest.price_twd, config.costs)
    match.source_price_twd = profit.source_price_twd
    match.platform_fees_twd = profit.total_platform_fees_twd
    match.tax_twd = profit.business_tax_twd
    match.other_costs_twd = profit.total_other_costs_twd
    match.estimated_net_profit_twd = profit.estimated_net_profit_twd
    match.estimated_net_margin_pct = profit.estimated_net_margin_pct

    if not latest.in_stock:
      match.status = 'out_of_stock'
      stats['out_of_stock'] += 1
    elif profit.estimated_net_margin_pct < config.filters.target_profit_margin_pct:
      match.status = 'margin_dropped'
      stats['margin_dropped'] += 1
    else:
      match.status = 'active'
      stats['active'] += 1

  return stats


def run_recheck_job() -> Dict[str, int]:
  config = load_config()
  with db_session() as session:
    return asyncio.run(recheck_matches_async(session, config))


def start_recheck_scheduler() -> None:
  config = load_config()
  hours = config.scraper.recheck_interval_hours
  scheduler = BlockingScheduler()
  scheduler.add_job(run_recheck_job, 'interval', hours=hours, id='arbitrage_recheck')
  print(f'已啟動價格/庫存定期重檢排程 (每 {hours} 小時執行一次)...')
  scheduler.start()
