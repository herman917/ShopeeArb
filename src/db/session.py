from contextlib import contextmanager
from typing import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from src.config import load_config, load_env
from src.db.models import Base


def get_database_url() -> str:
  env = load_env()
  if env.database_url:
    return env.database_url
  return load_config().database.url


def create_db_engine(db_url: str | None = None):
  url = db_url or get_database_url()
  connect_args = {'check_same_thread': False} if url.startswith('sqlite') else {}
  return create_engine(url, echo=False, connect_args=connect_args)


def init_db(db_url: str | None = None):
  engine = create_db_engine(db_url)
  Base.metadata.create_all(bind=engine)
  return engine


def get_session_factory(db_url: str | None = None):
  engine = create_db_engine(db_url)
  return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


@contextmanager
def db_session(db_url: str | None = None) -> Iterator[Session]:
  factory = get_session_factory(db_url)
  session = factory()
  try:
    yield session
    session.commit()
  except Exception:
    session.rollback()
    raise
  finally:
    session.close()
