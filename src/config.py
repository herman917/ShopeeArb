from pathlib import Path
from typing import List, Optional, Tuple

import yaml
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class PriceRangeConfig(BaseModel):
  label: str
  min: float
  max: float


class ShopeeQualityConfig(BaseModel):
  enable_rating_filter: bool = True
  min_rating: float = 4.5
  min_monthly_sales: int = 100


class FiltersConfig(BaseModel):
  price_ranges: List[PriceRangeConfig] = Field(default_factory=list)
  active_price_range_labels: List[str] = Field(default_factory=list)
  target_profit_margin_pct: float = 15.0
  shopee_quality: ShopeeQualityConfig = Field(default_factory=ShopeeQualityConfig)

  def get_active_ranges(self) -> List[PriceRangeConfig]:
    if not self.active_price_range_labels:
      return self.price_ranges
    label_set = set(self.active_price_range_labels)
    return [r for r in self.price_ranges if r.label in label_set]


class AntiCounterfeitConfig(BaseModel):
  keyword_blacklist: List[str] = Field(default_factory=list)
  prefer_official_or_direct: bool = True
  require_official_or_direct: bool = False


class CostsConfig(BaseModel):
  shopee_commission_rate: float = 0.055
  payment_processing_rate: float = 0.02
  campaign_addon_rate: float = 0.02
  business_tax_rate: float = 0.05
  tax_on_gross_revenue: bool = True
  packaging_and_misc_twd: float = 15.0
  cross_border_shipping_twd: float = 0.0
  fx_rate: float = 1.0


class MatchingConfig(BaseModel):
  candidates_per_source: int = 8
  phash_max_distance: int = 18
  min_price_ratio: float = 0.35
  max_price_ratio: float = 1.15
  min_llm_confidence: float = 0.75
  enable_llm_verification: bool = True


class ScraperConfig(BaseModel):
  user_data_dir: str = './.playwright_profile'
  headless: bool = False
  request_delay_sec: Tuple[float, float] = (1.5, 3.5)
  recheck_interval_hours: int = 12


class DatabaseConfig(BaseModel):
  url: str = 'sqlite:///./arbitrage.db'


class AppConfig(BaseModel):
  database: DatabaseConfig = Field(default_factory=DatabaseConfig)
  filters: FiltersConfig = Field(default_factory=FiltersConfig)
  anti_counterfeit: AntiCounterfeitConfig = Field(default_factory=AntiCounterfeitConfig)
  costs: CostsConfig = Field(default_factory=CostsConfig)
  matching: MatchingConfig = Field(default_factory=MatchingConfig)
  scraper: ScraperConfig = Field(default_factory=ScraperConfig)


class EnvSettings(BaseSettings):
  model_config = SettingsConfigDict(env_file='.env', env_file_encoding='utf-8', extra='ignore')

  llm_api_key: Optional[str] = None
  llm_base_url: str = 'https://generativelanguage.googleapis.com/v1beta/openai/'
  llm_model: str = 'gemini-2.5-flash'
  database_url: Optional[str] = None
  receiver_host: str = '127.0.0.1'
  receiver_port: int = 8765


def load_config(config_path: str | Path = 'config.yaml') -> AppConfig:
  path = Path(config_path)
  if not path.exists():
    return AppConfig()
  with path.open('r', encoding='utf-8') as f:
    raw = yaml.safe_load(f) or {}
  return AppConfig.model_validate(raw)


def load_env() -> EnvSettings:
  env = EnvSettings()
  try:
    import streamlit as st

    if hasattr(st, 'secrets'):
      if not env.llm_api_key and 'LLM_API_KEY' in st.secrets:
        env.llm_api_key = str(st.secrets['LLM_API_KEY'])
      if 'LLM_BASE_URL' in st.secrets:
        env.llm_base_url = str(st.secrets['LLM_BASE_URL'])
      if 'LLM_MODEL' in st.secrets:
        env.llm_model = str(st.secrets['LLM_MODEL'])
      if not env.database_url and 'DATABASE_URL' in st.secrets:
        env.database_url = str(st.secrets['DATABASE_URL'])
  except Exception:
    pass
  return env
