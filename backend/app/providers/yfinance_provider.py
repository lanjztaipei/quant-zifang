"""YFinance bar fetcher and cached MarketDataProvider."""

from __future__ import annotations

import logging
import os
import shutil
import tempfile
import threading
from datetime import date
from pathlib import Path

import certifi
import pandas as pd
import yfinance as yf

from app.core.atr import OHLCBar, compute_wilder_atr, filter_closed_bars
from app.core.calendar import get_latest_closed_session
from app.core.decimal_utils import round_price, to_decimal
from app.core.errors import MarketDataUnavailableError, NotFoundError, ValidationError
from app.core.strategy import WarningItem, validate_symbol
from app.providers.base import Clock, MarketDataFetcher, MarketDataResult
from app.storage.atr_cache_store import AtrCacheEntry, AtrCacheRepository

logger = logging.getLogger("app.providers")

MIN_BARS_FOR_ATR50 = 51

_CA_BUNDLE_LOCK = threading.Lock()


def ensure_ascii_ca_bundle() -> Path | None:
    """Work around libcurl/curl_cffi error 77 on Windows when certifi path has non-ASCII chars.

    Intended to run once during application startup (FastAPI lifespan) so concurrent
    request threads never mutate process-wide ``os.environ`` or race on file writes.
    """
    with _CA_BUNDLE_LOCK:
        if os.environ.get("CURL_CA_BUNDLE"):
            return None
        ca_src = certifi.where()
        if ca_src.isascii():
            return None

        tmp_dir = Path(tempfile.gettempdir())
        ca_dst = tmp_dir / "quant_zifang_cacert.pem"
        src_size = Path(ca_src).stat().st_size
        if not ca_dst.exists() or ca_dst.stat().st_size != src_size:
            fd, tmp_name = tempfile.mkstemp(
                prefix="quant_zifang_cacert_",
                suffix=".tmp",
                dir=str(tmp_dir),
            )
            os.close(fd)
            try:
                shutil.copyfile(ca_src, tmp_name)
                os.replace(tmp_name, ca_dst)
            except BaseException:
                Path(tmp_name).unlink(missing_ok=True)
                raise

        os.environ["CURL_CA_BUNDLE"] = str(ca_dst)
        return ca_dst


class YFinanceFetcher:
    """Fetches 2 years of auto-adjusted daily OHLC bars via yfinance (no `.info`)."""

    def fetch_daily_bars(self, symbol: str) -> list[OHLCBar]:
        ticker = yf.Ticker(symbol)
        history_df = ticker.history(period="2y", auto_adjust=True)
        if history_df is None or history_df.empty:
            return []

        bars: list[OHLCBar] = []
        for bar_index, row in history_df.iterrows():
            high = row.get("High")
            low = row.get("Low")
            close = row.get("Close")
            if pd.isna(high) or pd.isna(low) or pd.isna(close):
                continue

            bar_date = (
                bar_index.date()
                if hasattr(bar_index, "date")
                else date.fromisoformat(str(bar_index)[:10])
            )
            bars.append(
                OHLCBar(
                    date=bar_date,
                    high=to_decimal(float(high), "High"),
                    low=to_decimal(float(low), "Low"),
                    close=to_decimal(float(close), "Close"),
                )
            )
        return bars


class MarketDataProvider:
    """Market data & ATR provider with XNYS calendar awareness and PostgreSQL caching."""

    def __init__(
        self,
        *,
        fetcher: MarketDataFetcher,
        cache_repo: AtrCacheRepository,
        clock: Clock,
        fallback_fetcher: MarketDataFetcher | None = None,
    ) -> None:
        self._fetcher = fetcher
        self._cache_repo = cache_repo
        self._clock = clock
        self._fallback_fetcher = fallback_fetcher

    def _try_fallback_bars(
        self,
        normalized_symbol: str,
        latest_session: date,
    ) -> list[OHLCBar] | None:
        if self._fallback_fetcher is None:
            return None
        fallback_raw = self._fallback_fetcher.fetch_daily_bars(normalized_symbol)
        if not fallback_raw:
            return None
        fallback_closed = filter_closed_bars(fallback_raw, latest_session)
        if len(fallback_closed) < MIN_BARS_FOR_ATR50:
            return None
        return fallback_closed

    def get_market_data(self, symbol: str, force_refresh: bool = False) -> MarketDataResult:
        normalized_symbol = validate_symbol(symbol)
        now = self._clock.now()
        latest_session = get_latest_closed_session(now)
        cache_key = f"{normalized_symbol}_{latest_session.isoformat()}"

        if not force_refresh:
            cached = self._cache_repo.get(cache_key)
            if cached is not None:
                return MarketDataResult(
                    symbol=normalized_symbol,
                    trading_date=cached.trading_date,
                    close=cached.close,
                    atr_14_pct=cached.atr_14_pct,
                    atr_50_pct=cached.atr_50_pct,
                    cache_hit=True,
                    warnings=(),
                )

        used_fallback = False
        closed_bars: list[OHLCBar]
        try:
            raw_bars = self._fetcher.fetch_daily_bars(normalized_symbol)
        except Exception as exc:
            logger.warning(
                "Live market fetch failed for %s (%s); checking demo fallback",
                normalized_symbol,
                exc,
            )
            fallback_bars = self._try_fallback_bars(normalized_symbol, latest_session)
            if fallback_bars is None:
                raise MarketDataUnavailableError(
                    f"無法取得代號 {normalized_symbol} 的即時行情資料，請稍後再試"
                ) from exc
            closed_bars = fallback_bars
            used_fallback = True
        else:
            if not raw_bars:
                fallback_bars = self._try_fallback_bars(normalized_symbol, latest_session)
                if fallback_bars is None:
                    raise NotFoundError(f"查無代號 {normalized_symbol} 的行情資料")
                closed_bars = fallback_bars
                used_fallback = True
            else:
                closed_bars = filter_closed_bars(raw_bars, latest_session)
                if len(closed_bars) < MIN_BARS_FOR_ATR50:
                    fallback_bars = self._try_fallback_bars(normalized_symbol, latest_session)
                    if fallback_bars is None:
                        raise ValidationError(
                            f"代號 {normalized_symbol} 已收盤 K 棒僅 {len(closed_bars)} 根，"
                            f"少於 {MIN_BARS_FOR_ATR50} 根無法計算 ATR50"
                        )
                    closed_bars = fallback_bars
                    used_fallback = True

        atr_14 = compute_wilder_atr(closed_bars, 14)
        atr_50 = compute_wilder_atr(closed_bars, 50)
        actual_date = closed_bars[-1].date
        latest_close = round_price(closed_bars[-1].close)

        warnings: tuple[WarningItem, ...] = ()
        if used_fallback:
            warnings = (
                WarningItem(
                    code="DEMO_SNAPSHOT_FALLBACK",
                    message=(
                        f"即時行情暫時無法取得（可能受雲端限流影響），已自動降級使用內建歷史快照資料"
                        f"（資料日期 {actual_date.isoformat()}），未寫入快取。"
                    ),
                ),
            )
        elif actual_date != latest_session:
            warnings = (
                WarningItem(
                    code="STALE_MARKET_DATA",
                    message=(
                        f"實際行情資料日期為 {actual_date.isoformat()}，"
                        f"落後於最新已收盤交易日 {latest_session.isoformat()}（資料延遲或停牌），未寫入快取。"
                    ),
                ),
            )
        else:
            self._cache_repo.upsert(
                AtrCacheEntry(
                    cache_key=cache_key,
                    symbol=normalized_symbol,
                    trading_date=actual_date,
                    close=latest_close,
                    atr_14_pct=atr_14.atr_pct_rounded,
                    atr_50_pct=atr_50.atr_pct_rounded,
                    fetched_at=now,
                )
            )

        return MarketDataResult(
            symbol=normalized_symbol,
            trading_date=actual_date,
            close=latest_close,
            atr_14_pct=atr_14.atr_pct_rounded,
            atr_50_pct=atr_50.atr_pct_rounded,
            cache_hit=False,
            warnings=warnings,
        )
