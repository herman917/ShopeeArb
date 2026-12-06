from datetime import datetime, timezone
from typing import List, Optional

from sqlalchemy import (
  Boolean,
  DateTime,
  Float,
  ForeignKey,
  Integer,
  String,
  Text,
  UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utc_now() -> datetime:
  return datetime.now(timezone.utc)


class Base(DeclarativeBase):
  pass


class ShopeeProduct(Base):
  """蝦皮商品主表"""

  __tablename__ = 'shopee_products'

  id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
  item_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
  shop_id: Mapped[str] = mapped_column(String(64), index=True)
  title: Mapped[str] = mapped_column(String(512))
  clean_title: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
  brand: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
  url: Mapped[str] = mapped_column(String(1024))
  image_url: Mapped[Optional[str]] = mapped_column(String(1024), nullable=True)
  image_phash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)

  rating: Mapped[float] = mapped_column(Float, default=0.0)
  rating_count: Mapped[int] = mapped_column(Integer, default=0)
  historical_sold: Mapped[int] = mapped_column(Integer, default=0)
  monthly_sold_est: Mapped[int] = mapped_column(Integer, default=0)
  sales_estimation_method: Mapped[str] = mapped_column(String(64), default='unknown')
  ctime: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

  min_price_twd: Mapped[float] = mapped_column(Float, default=0.0)
  max_price_twd: Mapped[float] = mapped_column(Float, default=0.0)
  is_blacklisted: Mapped[bool] = mapped_column(Boolean, default=False)
  blacklist_reason: Mapped[Optional[str]] = mapped_column(String(256), nullable=True)

  created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
  updated_at: Mapped[datetime] = mapped_column(
    DateTime(timezone=True), default=utc_now, onupdate=utc_now
  )

  skus: Mapped[List['ShopeeSKU']] = relationship(
    back_populates='product', cascade='all, delete-orphan'
  )


class ShopeeSKU(Base):
  """蝦皮商品多規格 (models) 拆解表，避免被最低價引流 SKU 誤導"""

  __tablename__ = 'shopee_skus'
  __table_args__ = (UniqueConstraint('product_id', 'model_id', name='uq_shopee_product_model'),)

  id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
  product_id: Mapped[int] = mapped_column(ForeignKey('shopee_products.id', ondelete='CASCADE'))
  model_id: Mapped[str] = mapped_column(String(64), index=True)
  sku_name: Mapped[str] = mapped_column(String(256))
  price_twd: Mapped[float] = mapped_column(Float)
  stock: Mapped[int] = mapped_column(Integer, default=0)
  sold: Mapped[int] = mapped_column(Integer, default=0)
  is_available: Mapped[bool] = mapped_column(Boolean, default=True)
  updated_at: Mapped[datetime] = mapped_column(
    DateTime(timezone=True), default=utc_now, onupdate=utc_now
  )

  product: Mapped['ShopeeProduct'] = relationship(back_populates='skus')
  matches: Mapped[List['ArbitrageMatch']] = relationship(
    back_populates='shopee_sku', cascade='all, delete-orphan'
  )


class SourceProduct(Base):
  """貨源平台商品表 (PChome 24h / momo / 1688 / 淘寶)"""

  __tablename__ = 'source_products'
  __table_args__ = (UniqueConstraint('platform', 'source_item_id', name='uq_platform_item'),)

  id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
  platform: Mapped[str] = mapped_column(String(32), index=True)  # pchome24h, momo, 1688, taobao
  source_item_id: Mapped[str] = mapped_column(String(128), index=True)
  title: Mapped[str] = mapped_column(String(512))
  store_name: Mapped[Optional[str]] = mapped_column(String(256), nullable=True)
  store_type: Mapped[str] = mapped_column(
    String(64), default='third_party'
  )  # official_flagship | platform_direct | mall_verified | third_party
  is_official_or_direct: Mapped[bool] = mapped_column(Boolean, default=False)

  price_twd: Mapped[float] = mapped_column(Float)
  original_price: Mapped[float] = mapped_column(Float, default=0.0)
  currency: Mapped[str] = mapped_column(String(16), default='TWD')
  in_stock: Mapped[bool] = mapped_column(Boolean, default=True)
  url: Mapped[str] = mapped_column(String(1024))
  image_url: Mapped[Optional[str]] = mapped_column(String(1024), nullable=True)
  image_phash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)

  last_checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

  matches: Mapped[List['ArbitrageMatch']] = relationship(
    back_populates='source_product', cascade='all, delete-orphan'
  )
  snapshots: Mapped[List['PriceSnapshot']] = relationship(
    back_populates='source_product', cascade='all, delete-orphan'
  )


class ArbitrageMatch(Base):
  """跨平台配對與淨利試算結果表"""

  __tablename__ = 'arbitrage_matches'
  __table_args__ = (UniqueConstraint('shopee_sku_id', 'source_product_id', name='uq_sku_source'),)

  id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
  shopee_sku_id: Mapped[int] = mapped_column(ForeignKey('shopee_skus.id', ondelete='CASCADE'))
  source_product_id: Mapped[int] = mapped_column(
    ForeignKey('source_products.id', ondelete='CASCADE')
  )

  # 比對分數與驗證
  phash_distance: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
  is_same_product: Mapped[bool] = mapped_column(Boolean, default=False)
  is_same_quantity: Mapped[bool] = mapped_column(Boolean, default=False)
  ai_confidence: Mapped[float] = mapped_column(Float, default=0.0)
  ai_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

  # 淨利試算快照
  shopee_price_twd: Mapped[float] = mapped_column(Float)
  source_price_twd: Mapped[float] = mapped_column(Float)
  platform_fees_twd: Mapped[float] = mapped_column(Float)
  tax_twd: Mapped[float] = mapped_column(Float)
  other_costs_twd: Mapped[float] = mapped_column(Float)
  estimated_net_profit_twd: Mapped[float] = mapped_column(Float)
  estimated_net_margin_pct: Mapped[float] = mapped_column(Float, index=True)

  status: Mapped[str] = mapped_column(
    String(32), default='active'
  )  # active | out_of_stock | margin_dropped | rejected
  created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
  updated_at: Mapped[datetime] = mapped_column(
    DateTime(timezone=True), default=utc_now, onupdate=utc_now
  )

  shopee_sku: Mapped['ShopeeSKU'] = relationship(back_populates='matches')
  source_product: Mapped['SourceProduct'] = relationship(back_populates='matches')


class PriceSnapshot(Base):
  """價格與庫存變動歷史快照 (用於 Re-check 與月銷量增量追蹤)"""

  __tablename__ = 'price_snapshots'

  id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
  entity_type: Mapped[str] = mapped_column(String(32))  # shopee | source
  shopee_product_id: Mapped[Optional[int]] = mapped_column(
    ForeignKey('shopee_products.id', ondelete='CASCADE'), nullable=True
  )
  source_product_id: Mapped[Optional[int]] = mapped_column(
    ForeignKey('source_products.id', ondelete='CASCADE'), nullable=True
  )
  price_twd: Mapped[float] = mapped_column(Float)
  stock_or_sold: Mapped[int] = mapped_column(Integer, default=0)
  in_stock: Mapped[bool] = mapped_column(Boolean, default=True)
  recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

  source_product: Mapped[Optional['SourceProduct']] = relationship(back_populates='snapshots')
