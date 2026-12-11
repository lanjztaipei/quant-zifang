"""PostgreSQL-backed ATR market data cache repository."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Protocol

from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session, sessionmaker

from app.db.models import AtrCacheModel


@dataclass(frozen=True)
class AtrCacheEntry:
    cache_key: str
    symbol: str
    trading_date: date
    close: Decimal
    atr_14_pct: Decimal
    atr_50_pct: Decimal
    fetched_at: datetime


class AtrCacheRepository(Protocol):
    """Protocol for global market close & ATR% cache persistence."""

    def get(self, cache_key: str) -> AtrCacheEntry | None: ...

    def upsert(self, entry: AtrCacheEntry) -> None: ...


class SqlAlchemyAtrCacheStore:
    """SQLAlchemy 2.0 PostgreSQL implementation of AtrCacheRepository."""

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def get(self, cache_key: str) -> AtrCacheEntry | None:
        with self._session_factory() as db:
            row = db.get(AtrCacheModel, cache_key)
            if row is None:
                return None
            return AtrCacheEntry(
                cache_key=row.cache_key,
                symbol=row.symbol,
                trading_date=row.trading_date,
                close=row.close,
                atr_14_pct=row.atr_14_pct,
                atr_50_pct=row.atr_50_pct,
                fetched_at=row.fetched_at,
            )

    def upsert(self, entry: AtrCacheEntry) -> None:
        stmt = pg_insert(AtrCacheModel).values(
            cache_key=entry.cache_key,
            symbol=entry.symbol,
            trading_date=entry.trading_date,
            close=entry.close,
            atr_14_pct=entry.atr_14_pct,
            atr_50_pct=entry.atr_50_pct,
            fetched_at=entry.fetched_at,
        )
        upsert_stmt = stmt.on_conflict_do_update(
            index_elements=[AtrCacheModel.cache_key],
            set_={
                "symbol": stmt.excluded.symbol,
                "trading_date": stmt.excluded.trading_date,
                "close": stmt.excluded.close,
                "atr_14_pct": stmt.excluded.atr_14_pct,
                "atr_50_pct": stmt.excluded.atr_50_pct,
                "fetched_at": stmt.excluded.fetched_at,
            },
        )
        with self._session_factory() as db, db.begin():
            db.execute(upsert_stmt)
