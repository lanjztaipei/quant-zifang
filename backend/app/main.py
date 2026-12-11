"""FastAPI application factory and default ASGI app for Quant Zifang."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import Engine
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.config import Settings
from app.core.errors import DomainError
from app.db.session import create_db_engine, create_session_factory
from app.providers.base import Clock, MarketDataFetcher, SystemClock
from app.providers.yfinance_provider import (
    MarketDataProvider,
    YFinanceFetcher,
    ensure_ascii_ca_bundle,
)
from app.routers import calculator, holdings, market
from app.storage.atr_cache_store import SqlAlchemyAtrCacheStore
from app.storage.holdings_store import DEFAULT_SESSION_ID, SqlAlchemyHoldingsStore

logger = logging.getLogger("app")

HTTP_STATUS_CODE_MAP: dict[int, str] = {
    404: "NOT_FOUND",
    409: "BASE_LOT_EXISTS",
    422: "VALIDATION_ERROR",
}


def _configure_logging(app_settings: Settings) -> None:
    level = getattr(logging, app_settings.log_level)
    app_logger = logging.getLogger("app")
    app_logger.setLevel(level)
    if not logging.getLogger().handlers and not app_logger.handlers:
        logging.basicConfig(
            level=level,
            format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
        )


def _format_request_validation_error(exc: RequestValidationError) -> str:
    parts: list[str] = []
    for err in exc.errors():
        loc = ".".join(str(item) for item in err.get("loc", ()))
        msg = err.get("msg", "驗證失敗")
        parts.append(f"{loc}: {msg}" if loc else msg)
    return "; ".join(parts) if parts else "請求參數驗證失敗"


def create_app(
    *,
    settings: Settings | None = None,
    clock: Clock | None = None,
    fetcher: MarketDataFetcher | None = None,
    engine: Engine | None = None,
) -> FastAPI:
    resolved_settings = settings or Settings.from_env()
    active_clock = clock or SystemClock()
    active_fetcher = fetcher or YFinanceFetcher()

    @asynccontextmanager
    async def lifespan(app_instance: FastAPI) -> AsyncIterator[None]:
        _configure_logging(resolved_settings)
        ca_bundle = ensure_ascii_ca_bundle()
        if ca_bundle is not None:
            logger.info("Configured ASCII CURL_CA_BUNDLE at %s", ca_bundle)

        owns_engine = engine is None
        active_engine = engine if engine is not None else create_db_engine(resolved_settings)
        session_factory = create_session_factory(active_engine)
        atr_cache_repo = SqlAlchemyAtrCacheStore(session_factory)

        app_instance.state.settings = resolved_settings
        app_instance.state.db_engine = active_engine
        app_instance.state.db_session_factory = session_factory
        app_instance.state.atr_cache_repo = atr_cache_repo
        app_instance.state.market_provider = MarketDataProvider(
            fetcher=active_fetcher,
            cache_repo=atr_cache_repo,
            clock=active_clock,
        )
        app_instance.state.holdings_repo = SqlAlchemyHoldingsStore(
            session_factory,
            session_id=DEFAULT_SESSION_ID,
        )
        logger.info(
            "Quant Zifang API started (env=%s, app_mode=%s, log_level=%s)",
            resolved_settings.env,
            resolved_settings.app_mode,
            resolved_settings.log_level,
        )
        try:
            yield
        finally:
            if owns_engine:
                active_engine.dispose()
            logger.info("Quant Zifang API shutting down")

    application = FastAPI(
        title="Quant Zifang（張良）API",
        description="每日開盤前一次頻率的交易掛單決策支援系統（波動率自適應網格 VAG Grid）",
        version="0.1.0",
        debug=resolved_settings.env == "dev",
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=list(resolved_settings.cors_origins),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.exception_handler(DomainError)
    async def domain_error_handler(_request: Request, exc: DomainError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"code": exc.code, "message": exc.message},
        )

    @application.exception_handler(RequestValidationError)
    async def request_validation_handler(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={
                "code": "VALIDATION_ERROR",
                "message": _format_request_validation_error(exc),
            },
        )

    @application.exception_handler(StarletteHTTPException)
    async def http_exception_handler(
        _request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        code = HTTP_STATUS_CODE_MAP.get(exc.status_code, f"HTTP_{exc.status_code}")
        message = str(exc.detail) if exc.detail else "請求發生錯誤"
        return JSONResponse(
            status_code=exc.status_code,
            content={"code": code, "message": message},
        )

    @application.get("/health", tags=["health"])
    def health() -> dict[str, str]:
        return {"status": "ok"}

    application.include_router(market.router, prefix="/api/v1")
    application.include_router(calculator.router, prefix="/api/v1")
    application.include_router(holdings.router, prefix="/api/v1")

    return application


app = create_app()
