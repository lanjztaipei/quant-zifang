"""Holdings repository protocol and JSON-backed implementation."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any, Literal, Protocol

from app.core.decimal_utils import ZERO, fmt_price, fmt_ratio, round_price, round_ratio, to_decimal
from app.core.errors import BaseLotExistsError, NotFoundError, ValidationError
from app.core.strategy import (
    compute_initial_base_shares,
    compute_settlement,
    validate_atr_params,
    validate_core_params,
    validate_lot_fields,
    validate_symbol,
)
from app.storage.json_store import JsonFileStore

UNSET = object()


@dataclass(frozen=True)
class StoredLot:
    id: str
    type: Literal["base", "grid"]
    price: Decimal
    shares: int
    filled_at: str | None = None
    note: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "type": self.type,
            "price": fmt_price(self.price),
            "shares": self.shares,
            "filled_at": self.filled_at,
            "note": self.note,
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> StoredLot:
        return cls(
            id=str(raw["id"]),
            type=raw["type"],
            price=to_decimal(raw["price"], "lot.price"),
            shares=int(raw["shares"]),
            filled_at=raw.get("filled_at"),
            note=raw.get("note"),
        )


@dataclass(frozen=True)
class StoredHolding:
    symbol: str
    budget: Decimal
    initial_price: Decimal
    base_ratio: Decimal
    grid_step_atr_mult: Decimal
    trail_buffer_atr_mult: Decimal
    take_profit_atr_mult: Decimal
    max_depth_atr_mult: Decimal
    realized_profit: Decimal
    base_profit_pool: Decimal
    atr_14_pct: Decimal | None
    atr_50_pct: Decimal | None
    atr_source: Literal["fetched", "manual"] | None
    atr_date: str | None
    lots: tuple[StoredLot, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "symbol": self.symbol,
            "budget": fmt_price(self.budget),
            "initial_price": fmt_price(self.initial_price),
            "base_ratio": str(self.base_ratio),
            "grid_step_atr_mult": str(self.grid_step_atr_mult),
            "trail_buffer_atr_mult": str(self.trail_buffer_atr_mult),
            "take_profit_atr_mult": str(self.take_profit_atr_mult),
            "max_depth_atr_mult": str(self.max_depth_atr_mult),
            "realized_profit": fmt_price(self.realized_profit),
            "base_profit_pool": fmt_price(self.base_profit_pool),
            "atr_14_pct": fmt_ratio(self.atr_14_pct) if self.atr_14_pct is not None else None,
            "atr_50_pct": fmt_ratio(self.atr_50_pct) if self.atr_50_pct is not None else None,
            "atr_source": self.atr_source,
            "atr_date": self.atr_date,
            "lots": [lot.to_dict() for lot in self.lots],
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> StoredHolding:
        return cls(
            symbol=str(raw["symbol"]),
            budget=to_decimal(raw["budget"], "budget"),
            initial_price=to_decimal(raw["initial_price"], "initial_price"),
            base_ratio=to_decimal(raw["base_ratio"], "base_ratio"),
            grid_step_atr_mult=to_decimal(raw["grid_step_atr_mult"], "grid_step_atr_mult"),
            trail_buffer_atr_mult=to_decimal(raw["trail_buffer_atr_mult"], "trail_buffer_atr_mult"),
            take_profit_atr_mult=to_decimal(raw["take_profit_atr_mult"], "take_profit_atr_mult"),
            max_depth_atr_mult=to_decimal(raw["max_depth_atr_mult"], "max_depth_atr_mult"),
            realized_profit=to_decimal(raw.get("realized_profit", "0"), "realized_profit"),
            base_profit_pool=to_decimal(raw.get("base_profit_pool", "0"), "base_profit_pool"),
            atr_14_pct=(
                to_decimal(raw["atr_14_pct"], "atr_14_pct")
                if raw.get("atr_14_pct") is not None
                else None
            ),
            atr_50_pct=(
                to_decimal(raw["atr_50_pct"], "atr_50_pct")
                if raw.get("atr_50_pct") is not None
                else None
            ),
            atr_source=raw.get("atr_source"),
            atr_date=raw.get("atr_date"),
            lots=tuple(StoredLot.from_dict(item) for item in raw.get("lots", [])),
        )


@dataclass(frozen=True)
class SettlementSummary:
    lot_id: str
    exit_price: Decimal
    realized_gain: Decimal
    retain_shares: int
    sell_shares: int
    realized_profit: Decimal
    base_profit_pool: Decimal


class HoldingsRepository(Protocol):
    def list_symbols(self) -> list[str]: ...
    def get(self, symbol: str) -> StoredHolding: ...
    def upsert_params(
        self,
        symbol: str,
        *,
        budget: Decimal,
        initial_price: Decimal,
        base_ratio: Decimal,
        grid_step_atr_mult: Decimal,
        trail_buffer_atr_mult: Decimal,
        take_profit_atr_mult: Decimal,
        max_depth_atr_mult: Decimal,
        realized_profit: Any = UNSET,
        base_profit_pool: Any = UNSET,
        atr_14_pct: Any = UNSET,
        atr_50_pct: Any = UNSET,
        atr_source: Any = UNSET,
        atr_date: Any = UNSET,
    ) -> StoredHolding: ...
    def delete_symbol(self, symbol: str) -> None: ...
    def add_lot(
        self,
        symbol: str,
        *,
        lot_type: Literal["base", "grid"],
        price: Decimal,
        shares: int,
        filled_at: str | None = None,
        note: str | None = None,
    ) -> tuple[str, StoredHolding]: ...
    def update_lot(
        self,
        symbol: str,
        lot_id: str,
        *,
        lot_type: Literal["base", "grid"],
        price: Decimal,
        shares: int,
        filled_at: str | None = None,
        note: str | None = None,
    ) -> StoredHolding: ...
    def delete_lot(self, symbol: str, lot_id: str) -> StoredHolding: ...
    def settle_lot(
        self,
        symbol: str,
        lot_id: str,
        *,
        exit_price: Decimal,
        retain_shares: int | None = None,
    ) -> tuple[SettlementSummary, StoredHolding]: ...


class JsonHoldingsStore:
    """JSON-file implementation of HoldingsRepository."""

    def __init__(self, path: Path) -> None:
        self._store = JsonFileStore(path)

    def list_symbols(self) -> list[str]:
        data = self._store.read()
        return sorted(data.keys())

    def get(self, symbol: str) -> StoredHolding:
        normalized_symbol = symbol.upper()
        data = self._store.read()
        if normalized_symbol not in data:
            raise NotFoundError(f"找不到代號 {normalized_symbol} 的持股設定")
        return StoredHolding.from_dict(data[normalized_symbol])

    def upsert_params(
        self,
        symbol: str,
        *,
        budget: Decimal,
        initial_price: Decimal,
        base_ratio: Decimal,
        grid_step_atr_mult: Decimal,
        trail_buffer_atr_mult: Decimal,
        take_profit_atr_mult: Decimal,
        max_depth_atr_mult: Decimal,
        realized_profit: Any = UNSET,
        base_profit_pool: Any = UNSET,
        atr_14_pct: Any = UNSET,
        atr_50_pct: Any = UNSET,
        atr_source: Any = UNSET,
        atr_date: Any = UNSET,
    ) -> StoredHolding:
        normalized_symbol = validate_symbol(symbol)

        # Validate paired ATR presence before acquiring lock
        atr_14_provided = atr_14_pct is not UNSET
        atr_50_provided = atr_50_pct is not UNSET
        if atr_14_provided != atr_50_provided:
            raise ValidationError("atr_14_pct 與 atr_50_pct 必須同時提供或同時省略")
        if atr_14_provided and ((atr_14_pct is None) != (atr_50_pct is None)):
            raise ValidationError("atr_14_pct 與 atr_50_pct 必須同時有值或同時為空")

        if (
            atr_source is not UNSET
            and atr_source is not None
            and atr_source not in ("fetched", "manual")
        ):
            raise ValidationError("atr_source 只能為 'fetched' 或 'manual'")

        def _mutate(data: dict[str, Any]) -> StoredHolding:
            existing = (
                StoredHolding.from_dict(data[normalized_symbol])
                if normalized_symbol in data
                else None
            )

            effective_realized_profit = (
                realized_profit
                if realized_profit is not UNSET and realized_profit is not None
                else (existing.realized_profit if existing is not None else ZERO)
            )
            effective_base_profit_pool = (
                base_profit_pool
                if base_profit_pool is not UNSET and base_profit_pool is not None
                else (existing.base_profit_pool if existing is not None else ZERO)
            )
            effective_atr_14_pct = (
                atr_14_pct
                if atr_14_provided
                else (existing.atr_14_pct if existing is not None else None)
            )
            effective_atr_50_pct = (
                atr_50_pct
                if atr_50_provided
                else (existing.atr_50_pct if existing is not None else None)
            )
            effective_atr_source = (
                atr_source
                if atr_source is not UNSET
                else (existing.atr_source if existing is not None else None)
            )
            effective_atr_date = (
                atr_date
                if atr_date is not UNSET
                else (existing.atr_date if existing is not None else None)
            )

            validate_core_params(
                budget=budget,
                initial_price=initial_price,
                base_ratio=base_ratio,
                grid_step_atr_mult=grid_step_atr_mult,
                trail_buffer_atr_mult=trail_buffer_atr_mult,
                take_profit_atr_mult=take_profit_atr_mult,
                max_depth_atr_mult=max_depth_atr_mult,
                realized_profit=effective_realized_profit,
                base_profit_pool=effective_base_profit_pool,
            )
            if effective_atr_14_pct is not None and effective_atr_50_pct is not None:
                validate_atr_params(
                    atr_14_pct=effective_atr_14_pct,
                    atr_50_pct=effective_atr_50_pct,
                    grid_step_atr_mult=grid_step_atr_mult,
                )

            existing_lots = list(existing.lots) if existing is not None else []
            if len(existing_lots) == 0:
                initial_base_shares = compute_initial_base_shares(
                    budget=budget,
                    realized_profit=effective_realized_profit,
                    base_ratio=base_ratio,
                    initial_price=initial_price,
                )
                if initial_base_shares > 0:
                    existing_lots = [
                        StoredLot(
                            id=str(uuid.uuid4()),
                            type="base",
                            price=round_price(initial_price),
                            shares=initial_base_shares,
                            filled_at=None,
                            note=None,
                        )
                    ]

            updated = StoredHolding(
                symbol=normalized_symbol,
                budget=round_price(budget),
                initial_price=round_price(initial_price),
                base_ratio=base_ratio,
                grid_step_atr_mult=grid_step_atr_mult,
                trail_buffer_atr_mult=trail_buffer_atr_mult,
                take_profit_atr_mult=take_profit_atr_mult,
                max_depth_atr_mult=max_depth_atr_mult,
                realized_profit=round_price(effective_realized_profit),
                base_profit_pool=round_price(effective_base_profit_pool),
                atr_14_pct=(
                    round_ratio(effective_atr_14_pct) if effective_atr_14_pct is not None else None
                ),
                atr_50_pct=(
                    round_ratio(effective_atr_50_pct) if effective_atr_50_pct is not None else None
                ),
                atr_source=effective_atr_source,
                atr_date=effective_atr_date,
                lots=tuple(existing_lots),
            )
            data[normalized_symbol] = updated.to_dict()
            return updated

        return self._store.update(_mutate)

    def delete_symbol(self, symbol: str) -> None:
        normalized_symbol = symbol.upper()

        def _mutate(data: dict[str, Any]) -> None:
            if normalized_symbol not in data:
                raise NotFoundError(f"找不到代號 {normalized_symbol} 的持股設定")
            del data[normalized_symbol]

        self._store.update(_mutate)

    def add_lot(
        self,
        symbol: str,
        *,
        lot_type: Literal["base", "grid"],
        price: Decimal,
        shares: int,
        filled_at: str | None = None,
        note: str | None = None,
    ) -> tuple[str, StoredHolding]:
        normalized_symbol = symbol.upper()
        validate_lot_fields(lot_type, price, shares)

        def _mutate(data: dict[str, Any]) -> tuple[str, StoredHolding]:
            if normalized_symbol not in data:
                raise NotFoundError(f"找不到代號 {normalized_symbol} 的持股設定")
            holding = StoredHolding.from_dict(data[normalized_symbol])
            if lot_type == "base" and any(lot.type == "base" for lot in holding.lots):
                raise BaseLotExistsError(
                    f"代號 {normalized_symbol} 已存在底倉（base lot），不可重複新增"
                )

            new_id = str(uuid.uuid4())
            new_lot = StoredLot(
                id=new_id,
                type=lot_type,
                price=round_price(price),
                shares=shares,
                filled_at=filled_at,
                note=note,
            )
            updated = StoredHolding(
                symbol=holding.symbol,
                budget=holding.budget,
                initial_price=holding.initial_price,
                base_ratio=holding.base_ratio,
                grid_step_atr_mult=holding.grid_step_atr_mult,
                trail_buffer_atr_mult=holding.trail_buffer_atr_mult,
                take_profit_atr_mult=holding.take_profit_atr_mult,
                max_depth_atr_mult=holding.max_depth_atr_mult,
                realized_profit=holding.realized_profit,
                base_profit_pool=holding.base_profit_pool,
                atr_14_pct=holding.atr_14_pct,
                atr_50_pct=holding.atr_50_pct,
                atr_source=holding.atr_source,
                atr_date=holding.atr_date,
                lots=holding.lots + (new_lot,),
            )
            data[normalized_symbol] = updated.to_dict()
            return new_id, updated

        return self._store.update(_mutate)

    def update_lot(
        self,
        symbol: str,
        lot_id: str,
        *,
        lot_type: Literal["base", "grid"],
        price: Decimal,
        shares: int,
        filled_at: str | None = None,
        note: str | None = None,
    ) -> StoredHolding:
        normalized_symbol = symbol.upper()
        validate_lot_fields(lot_type, price, shares)

        def _mutate(data: dict[str, Any]) -> StoredHolding:
            if normalized_symbol not in data:
                raise NotFoundError(f"找不到代號 {normalized_symbol} 的持股設定")
            holding = StoredHolding.from_dict(data[normalized_symbol])
            target_index = next(
                (lot_index for lot_index, lot in enumerate(holding.lots) if lot.id == lot_id),
                None,
            )
            if target_index is None:
                raise NotFoundError(f"找不到持股編號 {lot_id}")

            if lot_type == "base" and any(
                lot.type == "base" and lot.id != lot_id for lot in holding.lots
            ):
                raise BaseLotExistsError(f"代號 {normalized_symbol} 已存在其他底倉（base lot）")

            new_lots = list(holding.lots)
            new_lots[target_index] = StoredLot(
                id=lot_id,
                type=lot_type,
                price=round_price(price),
                shares=shares,
                filled_at=filled_at,
                note=note,
            )
            updated = StoredHolding(
                symbol=holding.symbol,
                budget=holding.budget,
                initial_price=holding.initial_price,
                base_ratio=holding.base_ratio,
                grid_step_atr_mult=holding.grid_step_atr_mult,
                trail_buffer_atr_mult=holding.trail_buffer_atr_mult,
                take_profit_atr_mult=holding.take_profit_atr_mult,
                max_depth_atr_mult=holding.max_depth_atr_mult,
                realized_profit=holding.realized_profit,
                base_profit_pool=holding.base_profit_pool,
                atr_14_pct=holding.atr_14_pct,
                atr_50_pct=holding.atr_50_pct,
                atr_source=holding.atr_source,
                atr_date=holding.atr_date,
                lots=tuple(new_lots),
            )
            data[normalized_symbol] = updated.to_dict()
            return updated

        return self._store.update(_mutate)

    def delete_lot(self, symbol: str, lot_id: str) -> StoredHolding:
        normalized_symbol = symbol.upper()

        def _mutate(data: dict[str, Any]) -> StoredHolding:
            if normalized_symbol not in data:
                raise NotFoundError(f"找不到代號 {normalized_symbol} 的持股設定")
            holding = StoredHolding.from_dict(data[normalized_symbol])
            new_lots = [lot for lot in holding.lots if lot.id != lot_id]
            if len(new_lots) == len(holding.lots):
                raise NotFoundError(f"找不到持股編號 {lot_id}")

            updated = StoredHolding(
                symbol=holding.symbol,
                budget=holding.budget,
                initial_price=holding.initial_price,
                base_ratio=holding.base_ratio,
                grid_step_atr_mult=holding.grid_step_atr_mult,
                trail_buffer_atr_mult=holding.trail_buffer_atr_mult,
                take_profit_atr_mult=holding.take_profit_atr_mult,
                max_depth_atr_mult=holding.max_depth_atr_mult,
                realized_profit=holding.realized_profit,
                base_profit_pool=holding.base_profit_pool,
                atr_14_pct=holding.atr_14_pct,
                atr_50_pct=holding.atr_50_pct,
                atr_source=holding.atr_source,
                atr_date=holding.atr_date,
                lots=tuple(new_lots),
            )
            data[normalized_symbol] = updated.to_dict()
            return updated

        return self._store.update(_mutate)

    def settle_lot(
        self,
        symbol: str,
        lot_id: str,
        *,
        exit_price: Decimal,
        retain_shares: int | None = None,
    ) -> tuple[SettlementSummary, StoredHolding]:
        normalized_symbol = symbol.upper()

        def _mutate(data: dict[str, Any]) -> tuple[SettlementSummary, StoredHolding]:
            if normalized_symbol not in data:
                raise NotFoundError(f"找不到代號 {normalized_symbol} 的持股設定")
            holding = StoredHolding.from_dict(data[normalized_symbol])

            target_lot = next((lot for lot in holding.lots if lot.id == lot_id), None)
            if target_lot is None:
                raise NotFoundError(f"找不到持股編號 {lot_id}")

            base_lot = next((lot for lot in holding.lots if lot.type == "base"), None)
            settlement = compute_settlement(
                lot_type=target_lot.type,
                lot_price=target_lot.price,
                lot_shares=target_lot.shares,
                exit_price=exit_price,
                retain_shares=retain_shares,
                base_ratio=holding.base_ratio,
                realized_profit=holding.realized_profit,
                base_profit_pool=holding.base_profit_pool,
                existing_base_shares=base_lot.shares if base_lot is not None else None,
                existing_base_price=base_lot.price if base_lot is not None else None,
            )

            new_lots: list[StoredLot] = []
            for lot in holding.lots:
                if lot.id == lot_id:
                    continue
                if base_lot is not None and lot.id == base_lot.id and settlement.retain_shares > 0:
                    assert settlement.new_base_shares is not None
                    assert settlement.new_base_price is not None
                    new_lots.append(
                        StoredLot(
                            id=lot.id,
                            type="base",
                            price=settlement.new_base_price,
                            shares=settlement.new_base_shares,
                            filled_at=lot.filled_at,
                            note=lot.note,
                        )
                    )
                else:
                    new_lots.append(lot)

            if base_lot is None and settlement.retain_shares > 0:
                assert settlement.new_base_shares is not None
                assert settlement.new_base_price is not None
                new_lots.insert(
                    0,
                    StoredLot(
                        id=str(uuid.uuid4()),
                        type="base",
                        price=settlement.new_base_price,
                        shares=settlement.new_base_shares,
                        filled_at=None,
                        note=None,
                    ),
                )

            updated = StoredHolding(
                symbol=holding.symbol,
                budget=holding.budget,
                initial_price=holding.initial_price,
                base_ratio=holding.base_ratio,
                grid_step_atr_mult=holding.grid_step_atr_mult,
                trail_buffer_atr_mult=holding.trail_buffer_atr_mult,
                take_profit_atr_mult=holding.take_profit_atr_mult,
                max_depth_atr_mult=holding.max_depth_atr_mult,
                realized_profit=settlement.new_realized_profit,
                base_profit_pool=settlement.new_base_profit_pool,
                atr_14_pct=holding.atr_14_pct,
                atr_50_pct=holding.atr_50_pct,
                atr_source=holding.atr_source,
                atr_date=holding.atr_date,
                lots=tuple(new_lots),
            )
            data[normalized_symbol] = updated.to_dict()

            summary = SettlementSummary(
                lot_id=lot_id,
                exit_price=round_price(exit_price),
                realized_gain=settlement.realized_gain,
                retain_shares=settlement.retain_shares,
                sell_shares=settlement.sell_shares,
                realized_profit=settlement.new_realized_profit,
                base_profit_pool=settlement.new_base_profit_pool,
            )
            return summary, updated

        return self._store.update(_mutate)
