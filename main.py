import argparse
import asyncio

import uvicorn

from src.config import load_config, load_env
from src.db.session import db_session, init_db
from src.matching.pipeline import run_matching_pipeline
from src.scheduler.recheck import run_recheck_job, start_recheck_scheduler
from src.shopee.scraper import ShopeePlaywrightScraper


def main() -> None:
  parser = argparse.ArgumentParser(description='蝦皮選品與跨平台套利監控系統 CLI')
  sub = parser.add_subparsers(dest='command', required=True)

  sub.add_parser('init-db', help='初始化 SQLite 資料庫')
  sub.add_parser('receiver', help='啟動 FastAPI 本地攔截接收端點')

  scrape_p = sub.add_parser('scrape', help='使用 Playwright 抓取蝦皮關鍵字商品')
  scrape_p.add_argument('--keyword', required=True, help='搜尋關鍵字')
  scrape_p.add_argument('--pages', type=int, default=1, help='抓取頁數')
  scrape_p.add_argument('--pdp', action='store_true', help='是否進入商品頁抓取完整多規格 models')

  sub.add_parser('match', help='執行跨平台商品比對與淨利計算管線')
  sub.add_parser('recheck', help='執行一次貨源價格與庫存重檢')
  sub.add_parser('schedule', help='啟動定期 Re-check 排程')

  args = parser.parse_args()
  config = load_config()
  env = load_env()

  if args.command == 'init-db':
    init_db()
    print('資料庫初始化完成')
  elif args.command == 'receiver':
    uvicorn.run('src.shopee.receiver:app', host=env.receiver_host, port=env.receiver_port, reload=False)
  elif args.command == 'scrape':
    init_db()
    scraper = ShopeePlaywrightScraper(config.scraper)
    items = asyncio.run(
      scraper.search_and_collect(keyword=args.keyword, max_pages=args.pages, fetch_pdp_details=args.pdp)
    )
    print(f'抓取完成，共採集 {len(items)} 筆蝦皮商品')
  elif args.command == 'match':
    init_db()
    with db_session() as session:
      count = asyncio.run(run_matching_pipeline(session, config, env))
    print(f'比對完成，共新增或更新 {count} 筆套利標的')
  elif args.command == 'recheck':
    init_db()
    stats = run_recheck_job()
    print(f'重檢完成：{stats}')
  elif args.command == 'schedule':
    init_db()
    start_recheck_scheduler()


if __name__ == '__main__':
  main()
