"""Unit and API tests for async BrokerAdapter, MockBrokerAdapter, and /api/v1/orders/* routes."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any
from unittest.mock import patch

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.brokers.base import OrderDraft, normalize_order_draft, validate_draft_batch
from app.brokers.mock_broker import MockBrokerAdapter
from app.core.errors import (
    IdempotencyConflictError,
    NotFoundError,
    OrderStateError,
    ValidationError,
)
from tests.conftest import ClientFactory, FixedClock


def _sample_lmt_draft(**overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "symbol": "AAPL",
        "side": "BUY",
        "order_type": "LMT",
        "source_kind": "initial_base",
        "shares": 26,
        "limit_price": "228.50",
        "outside_rth": True,
    }
    payload.update(overrides)
    return payload


def _sample_grid_bracket_drafts() -> list[dict[str, Any]]:
    return [
        {
            "client_ref": "grid-L3",
            "symbol": "aapl",
            "side": "BUY",
            "order_type": "STP_LMT",
            "source_kind": "future_grid_buy",
            "grid_level": 3,
            "shares": 12,
            "trigger_price": "220.97",
            "stop_price": "221.39",
            "limit_price": "221.81",
            "trail_pct": "0.001900",
            "outside_rth": True,
        },
        {
            "parent_client_ref": "grid-L3",
            "symbol": "AAPL",
            "side": "SELL",
            "order_type": "TRAIL",
            "source_kind": "reverse_sell",
            "grid_level": 3,
            "shares": 11,
            "trigger_price": "223.01",
            "trail_pct": "0.001900",
            "outside_rth": True,
        },
    ]


def test_broker_health_endpoint(make_client: ClientFactory) -> None:
    client = make_client(app_mode="self_hosted")
    resp = client.get("/api/v1/orders/broker/health")
    assert resp.status_code == 200
    assert resp.json() == {
        "broker": "mock",
        "connected": True,
        "mode": "mock",
        "stage_only": False,
        "message": "MockBrokerAdapter 已就緒（模擬券商，不會送出真實委託）",
    }


def test_preview_orders_all_order_types_and_warnings(make_client: ClientFactory) -> None:
    client = make_client(app_mode="self_hosted")
    resp = client.post(
        "/api/v1/orders/preview",
        json={
            "orders": [
                _sample_lmt_draft(limit_price="228.50", shares=10),
                {
                    "client_ref": "tp-lot-1",
                    "symbol": "AAPL",
                    "side": "SELL",
                    "order_type": "TRAIL_LMT",
                    "source_kind": "holding_take_profit",
                    "source_lot_id": "lot-abc",
                    "shares": 8,
                    "trigger_price": "230.00",
                    "limit_price": "229.50",
                    "trail_pct": "0.002000",
                    "outside_rth": True,
                },
                {
                    "parent_client_ref": "tp-lot-1",
                    "symbol": "AAPL",
                    "side": "BUY",
                    "order_type": "STP_LMT",
                    "source_kind": "reverse_buy",
                    "source_lot_id": "lot-abc",
                    "shares": 8,
                    "trigger_price": "227.45",
                    "stop_price": "227.90",
                    "limit_price": "228.36",
                    "trail_pct": "0.002000",
                    "outside_rth": True,
                },
                {
                    "symbol": "NVDA",
                    "side": "SELL",
                    "order_type": "TRAIL",
                    "source_kind": "holding_take_profit",
                    "shares": 5,
                    "trigger_price": "145.00",
                    "trail_pct": "0.0040",
                    "outside_rth": False,
                },
            ]
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["previews"]) == 4

    # LMT: 10 * 228.50 = 2285.00
    assert body["previews"][0]["reference_price"] == "228.50"
    assert body["previews"][0]["estimated_notional"] == "2285.00"
    assert body["previews"][0]["warnings"] == []

    # TRAIL_LMT with outside_rth=True: 8 * 230.00 = 1840.00 + warning
    assert body["previews"][1]["reference_price"] == "230.00"
    assert body["previews"][1]["estimated_notional"] == "1840.00"
    assert body["previews"][1]["trail_pct"] == "0.002000"
    assert [w["code"] for w in body["previews"][1]["warnings"]] == ["TRAIL_OUTSIDE_RTH_NOTE"]

    # STP_LMT uses stop_price: 8 * 227.90 = 1823.20
    assert body["previews"][2]["reference_price"] == "227.90"
    assert body["previews"][2]["estimated_notional"] == "1823.20"
    assert body["previews"][2]["warnings"] == []

    # TRAIL with outside_rth=False: 5 * 145.00 = 725.00, no warning
    assert body["previews"][3]["reference_price"] == "145.00"
    assert body["previews"][3]["estimated_notional"] == "725.00"
    assert body["previews"][3]["warnings"] == []

    # Total = 2285.00 + 1840.00 + 1823.20 + 725.00 = 6673.20
    assert body["total_estimated_notional"] == "6673.20"


@pytest.mark.parametrize(
    ("bad_orders", "expected_substring"),
    [
        (
            [_sample_lmt_draft(side="SELL", source_kind="initial_base")],
            "委託方向必須為 BUY",
        ),
        (
            [_sample_lmt_draft(shares=0)],
            "shares 必須為 >= 1",
        ),
        (
            [_sample_lmt_draft(grid_level=0)],
            "grid_level 必須為 >= 1",
        ),
        (
            [_sample_lmt_draft(limit_price=None)],
            "LMT 委託必須提供 limit_price",
        ),
        (
            [_sample_lmt_draft(limit_price="-10")],
            "limit_price 必須大於 0",
        ),
        (
            [
                {
                    "symbol": "AAPL",
                    "side": "BUY",
                    "order_type": "STP_LMT",
                    "source_kind": "future_grid_buy",
                    "shares": 10,
                    "stop_price": "100.00",
                    "limit_price": None,
                }
            ],
            "STP_LMT 委託必須同時提供 stop_price 與 limit_price",
        ),
        (
            [
                {
                    "symbol": "AAPL",
                    "side": "BUY",
                    "order_type": "STP_LMT",
                    "source_kind": "future_grid_buy",
                    "shares": 10,
                    "stop_price": "100.00",
                    "limit_price": "99.50",
                }
            ],
            "買進 STP_LMT 委託的 limit_price 不可低於 stop_price",
        ),
        (
            [
                {
                    "symbol": "AAPL",
                    "side": "SELL",
                    "order_type": "STP_LMT",
                    "source_kind": "holding_take_profit",
                    "shares": 10,
                    "stop_price": "100.00",
                    "limit_price": "100.50",
                }
            ],
            "賣出 STP_LMT 委託的 limit_price 不可高於 stop_price",
        ),
        (
            [
                {
                    "symbol": "AAPL",
                    "side": "SELL",
                    "order_type": "TRAIL",
                    "source_kind": "holding_take_profit",
                    "shares": 10,
                    "trigger_price": None,
                    "trail_pct": "0.005",
                }
            ],
            "TRAIL 委託必須提供 trigger_price",
        ),
        (
            [
                {
                    "symbol": "AAPL",
                    "side": "SELL",
                    "order_type": "TRAIL",
                    "source_kind": "holding_take_profit",
                    "shares": 10,
                    "trigger_price": "100.00",
                    "trail_pct": "0",
                }
            ],
            "TRAIL 委託必須提供大於 0 的 trail_pct",
        ),
        (
            [
                {
                    "symbol": "AAPL",
                    "side": "SELL",
                    "order_type": "TRAIL",
                    "source_kind": "holding_take_profit",
                    "shares": 10,
                    "trigger_price": "100.00",
                    "trail_pct": "1.0",
                }
            ],
            "trail_pct 必須介於 [0, 1)",
        ),
        (
            [
                {
                    "symbol": "AAPL",
                    "side": "SELL",
                    "order_type": "TRAIL_LMT",
                    "source_kind": "holding_take_profit",
                    "shares": 10,
                    "trigger_price": "100.00",
                    "limit_price": None,
                    "trail_pct": "0.005",
                }
            ],
            "TRAIL_LMT 委託必須同時提供 trigger_price 與 limit_price",
        ),
        (
            [
                {
                    "symbol": "AAPL",
                    "side": "SELL",
                    "order_type": "TRAIL_LMT",
                    "source_kind": "holding_take_profit",
                    "shares": 10,
                    "trigger_price": "100.00",
                    "limit_price": "99.50",
                    "trail_pct": "0",
                }
            ],
            "TRAIL_LMT 委託必須提供大於 0 的 trail_pct",
        ),
        (
            [_sample_lmt_draft(client_ref="a", parent_client_ref="a")],
            "不可將自身指定為母單",
        ),
        (
            [_sample_lmt_draft(parent_client_ref="p1", parent_order_id="oid-1")],
            "不可同時指定",
        ),
        (
            [_sample_lmt_draft(client_ref="dup"), _sample_lmt_draft(client_ref="dup")],
            "重複的 client_ref",
        ),
        (
            [_sample_lmt_draft(parent_client_ref="missing-ref")],
            "找不到母單參照",
        ),
        (
            [
                _sample_lmt_draft(client_ref="p1", symbol="AAPL"),
                _sample_lmt_draft(parent_client_ref="p1", symbol="MSFT"),
            ],
            "與母單標的 AAPL 不一致",
        ),
        (
            [
                _sample_lmt_draft(client_ref="a", parent_client_ref="b"),
                _sample_lmt_draft(client_ref="b", parent_client_ref="a"),
            ],
            "循環依賴",
        ),
        (
            [_sample_lmt_draft(source_lot_id="x" * 37)],
            "長度不可超過 36",
        ),
    ],
)
def test_preview_orders_validation_guards(
    make_client: ClientFactory,
    bad_orders: list[dict[str, Any]],
    expected_substring: str,
) -> None:
    client = make_client(app_mode="self_hosted")
    resp = client.post("/api/v1/orders/preview", json={"orders": bad_orders})
    assert resp.status_code == 422
    body = resp.json()
    assert body["code"] == "VALIDATION_ERROR"
    assert expected_substring in body["message"]


def test_calculator_to_bracket_order_full_hitl_lifecycle_and_idempotency(
    make_client: ClientFactory,
) -> None:
    clock = FixedClock(datetime(2026, 12, 11, 13, 0, tzinfo=UTC))
    client = make_client(app_mode="demo", clock=clock)

    # 1. Fetch seeded AAPL holding and run VAG Grid calculator
    holding = client.get("/api/v1/holdings/AAPL").json()
    calc_resp = client.post(
        "/api/v1/calculator/compute",
        json={
            "symbol": holding["symbol"],
            "budget": holding["budget"],
            "initial_price": holding["initial_price"],
            "base_ratio": holding["base_ratio"],
            "grid_step_atr_mult": holding["grid_step_atr_mult"],
            "trail_buffer_atr_mult": holding["trail_buffer_atr_mult"],
            "take_profit_atr_mult": holding["take_profit_atr_mult"],
            "max_depth_atr_mult": holding["max_depth_atr_mult"],
            "realized_profit": holding["realized_profit"],
            "base_profit_pool": holding["base_profit_pool"],
            "atr_14_pct": holding["atr_14_pct"],
            "atr_50_pct": holding["atr_50_pct"],
            "holdings": holding["lots"],
        },
    )
    assert calc_resp.status_code == 200
    calc = calc_resp.json()
    first_grid = calc["future_grid"][0]
    first_grid_lot = next(lot for lot in calc["holdings"] if lot["type"] == "grid")

    # 2. Queue parent-child brackets from calculator output starting in 'draft'
    queue_resp = client.post(
        "/api/v1/orders/queue",
        json={
            "initial_status": "draft",
            "orders": [
                {
                    "client_ref": f"fg-{first_grid['level']}",
                    "symbol": "AAPL",
                    "side": "BUY",
                    "order_type": "STP_LMT",
                    "source_kind": "future_grid_buy",
                    "grid_level": first_grid["level"],
                    "shares": first_grid["buy_shares"],
                    "trigger_price": first_grid["buy_trigger_price"],
                    "stop_price": first_grid["buy_max_price"],
                    "limit_price": first_grid["buy_stop_limit_price"],
                    "trail_pct": first_grid["buy_trail_pct"],
                    "outside_rth": True,
                },
                {
                    "parent_client_ref": f"fg-{first_grid['level']}",
                    "symbol": "AAPL",
                    "side": "SELL",
                    "order_type": "TRAIL",
                    "source_kind": "reverse_sell",
                    "grid_level": first_grid["level"],
                    "shares": first_grid["reverse_sell"]["sell_shares"],
                    "trigger_price": first_grid["reverse_sell"]["sell_trigger_price"],
                    "trail_pct": first_grid["reverse_sell"]["sell_trail_pct"],
                    "outside_rth": False,
                },
                {
                    "client_ref": "tp-1",
                    "symbol": "AAPL",
                    "side": "SELL",
                    "order_type": "TRAIL",
                    "source_kind": "holding_take_profit",
                    "source_lot_id": first_grid_lot["id"],
                    "shares": first_grid_lot["sell_shares"],
                    "trigger_price": first_grid_lot["take_profit_price"],
                    "trail_pct": first_grid_lot["take_profit_trail_pct"],
                    "outside_rth": False,
                },
                {
                    "parent_client_ref": "tp-1",
                    "symbol": "AAPL",
                    "side": "BUY",
                    "order_type": "STP_LMT",
                    "source_kind": "reverse_buy",
                    "source_lot_id": first_grid_lot["id"],
                    "shares": first_grid_lot["reverse_buy"]["shares"],
                    "trigger_price": first_grid_lot["reverse_buy"]["buy_trigger_price"],
                    "stop_price": first_grid_lot["reverse_buy"]["buy_max_price"],
                    "limit_price": first_grid_lot["reverse_buy"]["buy_stop_limit_price"],
                    "trail_pct": first_grid_lot["reverse_buy"]["buy_trail_pct"],
                    "outside_rth": True,
                },
            ],
        },
    )
    assert queue_resp.status_code == 200
    queued = queue_resp.json()["orders"]
    assert len(queued) == 4
    fg_parent, fg_child, tp_parent, tp_child = queued

    assert fg_parent["status"] == "draft"
    assert fg_parent["parent_order_id"] is None
    assert fg_parent["order_group_id"] is not None
    assert fg_child["parent_order_id"] == fg_parent["id"]
    assert fg_child["order_group_id"] == fg_parent["order_group_id"]
    assert tp_child["parent_order_id"] == tp_parent["id"]
    assert tp_child["order_group_id"] == tp_parent["order_group_id"]
    assert tp_parent["order_group_id"] != fg_parent["order_group_id"]
    assert fg_parent["created_at"] == "2026-12-11T13:00:00+00:00"
    assert fg_parent["reviewed_at"] is None
    assert fg_parent["submitted_at"] is None

    # 3. Draft cannot be submitted directly
    bad_submit = client.post(
        "/api/v1/orders/submit",
        json={"order_ids": [fg_parent["id"]], "idempotency_key": "try-draft"},
    )
    assert bad_submit.status_code == 409
    assert bad_submit.json()["code"] == "INVALID_ORDER_STATE"

    # 4. Promote draft -> pending_review
    clock.advance(minutes=5)
    review_resp = client.post(
        "/api/v1/orders/review",
        json={"order_ids": [fg_parent["id"], fg_child["id"], tp_parent["id"], tp_child["id"]]},
    )
    assert review_resp.status_code == 200
    assert all(o["status"] == "pending_review" for o in review_resp.json()["orders"])

    # Cannot call /review again on pending_review orders
    dup_review = client.post("/api/v1/orders/review", json={"order_ids": [fg_parent["id"]]})
    assert dup_review.status_code == 409
    assert dup_review.json()["code"] == "INVALID_ORDER_STATE"

    # 5. Child cannot be submitted while its parent is still only pending_review
    orphan_submit = client.post(
        "/api/v1/orders/submit",
        json={"order_ids": [fg_child["id"]], "idempotency_key": "orphan-child"},
    )
    assert orphan_submit.status_code == 409
    assert orphan_submit.json()["code"] == "INVALID_ORDER_STATE"

    # 6. Human confirms & submits future_grid bracket with idempotency_key
    clock.advance(minutes=10)
    submit_resp = client.post(
        "/api/v1/orders/submit",
        json={
            "order_ids": [fg_parent["id"], fg_child["id"]],
            "idempotency_key": "batch-aapl-20261211-01",
        },
    )
    assert submit_resp.status_code == 200
    sub_body = submit_resp.json()
    assert sub_body["idempotency_key"] == "batch-aapl-20261211-01"
    assert sub_body["idempotent_replay"] is False
    assert len(sub_body["orders"]) == 2
    for item in sub_body["orders"]:
        assert item["status"] == "submitted"
        assert item["broker_name"] == "mock"
        assert item["broker_order_id"].startswith("MOCK-")
        assert item["idempotency_key"] == "batch-aapl-20261211-01"
        assert item["reviewed_at"] == "2026-12-11T13:15:00+00:00"
        assert item["submitted_at"] == "2026-12-11T13:15:00+00:00"

    # 7. Exact idempotent replay returns same broker_order_ids without re-submitting
    clock.advance(minutes=1)
    replay_resp = client.post(
        "/api/v1/orders/submit",
        json={
            "order_ids": [fg_parent["id"], fg_child["id"]],
            "idempotency_key": "batch-aapl-20261211-01",
        },
    )
    assert replay_resp.status_code == 200
    replay_body = replay_resp.json()
    assert replay_body["idempotent_replay"] is True
    assert [o["broker_order_id"] for o in replay_body["orders"]] == [
        o["broker_order_id"] for o in sub_body["orders"]
    ]

    # 8. Reusing the same idempotency_key with different order_ids -> 409 IDEMPOTENCY_CONFLICT
    conflict_resp = client.post(
        "/api/v1/orders/submit",
        json={
            "order_ids": [tp_parent["id"], tp_child["id"]],
            "idempotency_key": "batch-aapl-20261211-01",
        },
    )
    assert conflict_resp.status_code == 409
    assert conflict_resp.json()["code"] == "IDEMPOTENCY_CONFLICT"

    # 9. Simulate fill on parent (default price/shares) and simulate cancel on child
    clock.advance(minutes=15)
    fill_resp = client.post(f"/api/v1/orders/{fg_parent['id']}/simulate-fill")
    assert fill_resp.status_code == 200
    filled = fill_resp.json()
    assert filled["status"] == "filled"
    assert filled["filled_price"] == first_grid["buy_max_price"]
    assert filled["filled_shares"] == first_grid["buy_shares"]
    assert filled["filled_at"] == "2026-12-11T13:31:00+00:00"

    clock.advance(minutes=2)
    sim_cancel_resp = client.post(f"/api/v1/orders/{fg_child['id']}/simulate-cancel")
    assert sim_cancel_resp.status_code == 200
    cancelled = sim_cancel_resp.json()
    assert cancelled["status"] == "cancelled"
    assert cancelled["cancelled_at"] == "2026-12-11T13:33:00+00:00"

    # 10. Idempotent replay STILL succeeds after terminal fill/cancel
    replay_after = client.post(
        "/api/v1/orders/submit",
        json={
            "order_ids": [fg_parent["id"], fg_child["id"]],
            "idempotency_key": "batch-aapl-20261211-01",
        },
    )
    assert replay_after.status_code == 200
    assert replay_after.json()["idempotent_replay"] is True
    assert [o["status"] for o in replay_after.json()["orders"]] == ["filled", "cancelled"]

    # 11. List filtering by symbol, status, order_group_id + single get
    filtered = client.get(
        "/api/v1/orders",
        params={
            "symbol": "aapl",
            "status": "filled",
            "order_group_id": fg_parent["order_group_id"],
        },
    )
    assert filtered.status_code == 200
    assert [o["id"] for o in filtered.json()["orders"]] == [fg_parent["id"]]

    detail = client.get(f"/api/v1/orders/{fg_parent['id']}")
    assert detail.status_code == 200
    assert detail.json()["filled_price"] == first_grid["buy_max_price"]

    # 12. Demo reset clears all parent+child orders and idempotency guards cleanly
    reset_resp = client.post("/api/v1/demo/reset")
    assert reset_resp.status_code == 200
    assert client.get("/api/v1/orders").json() == {"orders": []}


def test_attach_child_to_existing_parent_and_order_group_consistency(
    make_client: ClientFactory,
) -> None:
    client = make_client(app_mode="self_hosted")

    # Queue standalone parent without order_group_id
    parent_resp = client.post(
        "/api/v1/orders/queue",
        json={"orders": [_sample_lmt_draft(symbol="MSFT", limit_price="418.00", shares=17)]},
    )
    assert parent_resp.status_code == 200
    parent = parent_resp.json()["orders"][0]
    assert parent["order_group_id"] is None

    # Submit parent first
    sub_parent = client.post(
        "/api/v1/orders/submit",
        json={"order_ids": [parent["id"]], "idempotency_key": "msft-parent"},
    )
    assert sub_parent.status_code == 200

    # Attach child referencing existing parent_order_id (different symbol rejected)
    bad_sym = client.post(
        "/api/v1/orders/queue",
        json={
            "orders": [
                {
                    "parent_order_id": parent["id"],
                    "symbol": "AAPL",
                    "side": "SELL",
                    "order_type": "TRAIL",
                    "source_kind": "reverse_sell",
                    "shares": 5,
                    "trigger_price": "230.00",
                    "trail_pct": "0.002",
                }
            ]
        },
    )
    assert bad_sym.status_code == 422

    # Missing existing parent_order_id -> 404
    missing_parent = client.post(
        "/api/v1/orders/queue",
        json={
            "orders": [
                {
                    "parent_order_id": "non-existent-parent",
                    "symbol": "MSFT",
                    "side": "SELL",
                    "order_type": "TRAIL",
                    "source_kind": "reverse_sell",
                    "shares": 5,
                    "trigger_price": "425.00",
                    "trail_pct": "0.002",
                }
            ]
        },
    )
    assert missing_parent.status_code == 404

    # Valid attachment auto-assigns shared order_group_id to both parent and child
    child_resp = client.post(
        "/api/v1/orders/queue",
        json={
            "orders": [
                {
                    "parent_order_id": parent["id"],
                    "symbol": "MSFT",
                    "side": "SELL",
                    "order_type": "TRAIL",
                    "source_kind": "reverse_sell",
                    "shares": 5,
                    "trigger_price": "425.00",
                    "trail_pct": "0.002",
                }
            ]
        },
    )
    assert child_resp.status_code == 200
    child = child_resp.json()["orders"][0]
    assert child["parent_order_id"] == parent["id"]
    assert child["order_group_id"] is not None

    refreshed_parent = client.get(f"/api/v1/orders/{parent['id']}").json()
    assert refreshed_parent["order_group_id"] == child["order_group_id"]

    # Child can be submitted independently because parent is already submitted
    sub_child = client.post(
        "/api/v1/orders/submit",
        json={"order_ids": [child["id"]], "idempotency_key": "msft-child"},
    )
    assert sub_child.status_code == 200
    assert sub_child.json()["orders"][0]["status"] == "submitted"

    # Mismatched order_group_id against existing parent -> 422
    mismatch_existing = client.post(
        "/api/v1/orders/queue",
        json={
            "orders": [
                {
                    "parent_order_id": parent["id"],
                    "order_group_id": "different-group",
                    "symbol": "MSFT",
                    "side": "SELL",
                    "order_type": "TRAIL",
                    "source_kind": "reverse_sell",
                    "shares": 5,
                    "trigger_price": "426.00",
                    "trail_pct": "0.002",
                }
            ]
        },
    )
    assert mismatch_existing.status_code == 422

    # Mismatched order_group_id inside same batch -> 422
    mismatch_batch = client.post(
        "/api/v1/orders/queue",
        json={
            "orders": [
                _sample_lmt_draft(client_ref="p", order_group_id="grp-a"),
                {
                    "parent_client_ref": "p",
                    "order_group_id": "grp-b",
                    "symbol": "AAPL",
                    "side": "SELL",
                    "order_type": "TRAIL",
                    "source_kind": "reverse_sell",
                    "shares": 5,
                    "trigger_price": "235.00",
                    "trail_pct": "0.002",
                },
            ]
        },
    )
    assert mismatch_batch.status_code == 422


def test_cancel_reject_and_demo_simulation_guards(make_client: ClientFactory) -> None:
    clock = FixedClock(datetime(2026, 12, 11, 14, 0, tzinfo=UTC))
    self_hosted = make_client(app_mode="self_hosted", clock=clock)

    queued = self_hosted.post(
        "/api/v1/orders/queue",
        json={
            "orders": [
                _sample_lmt_draft(symbol="AAPL", shares=10, limit_price="228.50"),
                _sample_lmt_draft(symbol="NVDA", shares=5, limit_price="142.00"),
                _sample_lmt_draft(symbol="MSFT", shares=4, limit_price="418.00"),
            ]
        },
    ).json()["orders"]
    o1, o2, o3 = queued

    # Submit o1
    self_hosted.post(
        "/api/v1/orders/submit",
        json={"order_ids": [o1["id"]], "idempotency_key": "sh-1"},
    )

    # Simulation endpoints forbidden in self_hosted mode
    assert self_hosted.post(f"/api/v1/orders/{o1['id']}/simulate-fill").status_code == 403
    assert self_hosted.post(f"/api/v1/orders/{o1['id']}/simulate-cancel").status_code == 403

    # Cancel submitted o1 -> cancelled, second cancel -> 409
    cancel_ok = self_hosted.post(f"/api/v1/orders/{o1['id']}/cancel")
    assert cancel_ok.status_code == 200
    assert cancel_ok.json()["status"] == "cancelled"
    assert cancel_ok.json()["cancelled_at"] == "2026-12-11T14:00:00+00:00"
    assert self_hosted.post(f"/api/v1/orders/{o1['id']}/cancel").status_code == 409

    # Reject pending_review o2 -> rejected; empty reason -> 422; second reject -> 409
    assert (
        self_hosted.post(f"/api/v1/orders/{o2['id']}/reject", json={"reason": "   "}).status_code
        == 422
    )
    rej_ok = self_hosted.post(
        f"/api/v1/orders/{o2['id']}/reject",
        json={"reason": "價位過高，人工退回"},
    )
    assert rej_ok.status_code == 200
    assert rej_ok.json()["status"] == "rejected"
    assert rej_ok.json()["rejection_reason"] == "價位過高，人工退回"
    assert rej_ok.json()["reviewed_at"] == "2026-12-11T14:00:00+00:00"
    assert (
        self_hosted.post(f"/api/v1/orders/{o2['id']}/reject", json={"reason": "again"}).status_code
        == 409
    )

    # Cancel pending_review o3 works
    assert self_hosted.post(f"/api/v1/orders/{o3['id']}/cancel").json()["status"] == "cancelled"

    # Unknown order ID -> 404 across endpoints
    assert self_hosted.get("/api/v1/orders/missing").status_code == 404
    assert self_hosted.post("/api/v1/orders/missing/cancel").status_code == 404
    assert (
        self_hosted.post("/api/v1/orders/missing/reject", json={"reason": "x"}).status_code == 404
    )

    # Demo mode explicit filled_price / filled_shares + guards
    demo = make_client(app_mode="demo", clock=clock)
    d_orders = demo.post(
        "/api/v1/orders/queue",
        json={"orders": _sample_grid_bracket_drafts()},
    ).json()["orders"]
    d_parent, d_child = d_orders

    # Cannot simulate fill/cancel before submit
    assert demo.post(f"/api/v1/orders/{d_parent['id']}/simulate-fill").status_code == 409
    assert demo.post(f"/api/v1/orders/{d_parent['id']}/simulate-cancel").status_code == 409

    demo.post(
        "/api/v1/orders/submit",
        json={"order_ids": [d_parent["id"], d_child["id"]], "idempotency_key": "demo-fill-test"},
    )

    # Invalid filled_price / filled_shares -> 422
    assert (
        demo.post(
            f"/api/v1/orders/{d_parent['id']}/simulate-fill",
            json={"filled_price": "0"},
        ).status_code
        == 422
    )
    assert (
        demo.post(
            f"/api/v1/orders/{d_parent['id']}/simulate-fill",
            json={"filled_shares": 999},
        ).status_code
        == 422
    )

    # Partial fill with custom price on parent, default price on TRAIL child
    fill_parent = demo.post(
        f"/api/v1/orders/{d_parent['id']}/simulate-fill",
        json={"filled_price": "221.105", "filled_shares": 10},
    )
    assert fill_parent.status_code == 200
    assert fill_parent.json()["filled_price"] == "221.10"
    assert fill_parent.json()["filled_shares"] == 10

    fill_child = demo.post(f"/api/v1/orders/{d_child['id']}/simulate-fill")
    assert fill_child.status_code == 200
    assert fill_child.json()["filled_price"] == "223.01"
    assert fill_child.json()["filled_shares"] == 11

    # Cannot fill or cancel already-filled order
    assert demo.post(f"/api/v1/orders/{d_parent['id']}/simulate-fill").status_code == 409
    assert demo.post(f"/api/v1/orders/{d_parent['id']}/cancel").status_code == 409
    assert demo.post("/api/v1/orders/missing/simulate-fill").status_code == 404


def test_demo_orders_are_strictly_isolated_between_visitors(make_client: ClientFactory) -> None:
    visitor_a = make_client(app_mode="demo")
    visitor_b = make_client(app_mode="demo")

    created_a = visitor_a.post(
        "/api/v1/orders/queue",
        json={"orders": [_sample_lmt_draft(symbol="AAPL", shares=10, limit_price="228.50")]},
    ).json()["orders"]
    order_a_id = created_a[0]["id"]

    # Visitor B sees empty order list and gets 404 on every mutation of Visitor A's order
    assert visitor_b.get("/api/v1/orders").json() == {"orders": []}
    assert visitor_b.get(f"/api/v1/orders/{order_a_id}").status_code == 404
    assert visitor_b.post(f"/api/v1/orders/{order_a_id}/cancel").status_code == 404
    assert (
        visitor_b.post(
            "/api/v1/orders/submit",
            json={"order_ids": [order_a_id], "idempotency_key": "steal-attempt"},
        ).status_code
        == 404
    )
    assert (
        visitor_b.post(
            "/api/v1/orders/queue",
            json={
                "orders": [
                    {
                        "parent_order_id": order_a_id,
                        "symbol": "AAPL",
                        "side": "SELL",
                        "order_type": "TRAIL",
                        "source_kind": "reverse_sell",
                        "shares": 5,
                        "trigger_price": "235.00",
                        "trail_pct": "0.002",
                    }
                ]
            },
        ).status_code
        == 404
    )

    # Visitor A still has its order intact
    assert [o["id"] for o in visitor_a.get("/api/v1/orders").json()["orders"]] == [order_a_id]


def test_mock_broker_adapter_direct_async_edge_cases(
    db_session_factory: sessionmaker[Session],
) -> None:
    clock = FixedClock(datetime(2026, 12, 11, 15, 0, tzinfo=UTC))
    adapter = MockBrokerAdapter(db_session_factory, session_id="unit-test-session", clock=clock)

    async def _run() -> None:
        assert adapter.broker_name == "mock"

        # Empty draft batch & bad draft enums
        with pytest.raises(ValidationError):
            validate_draft_batch([])
        with pytest.raises(ValidationError):
            normalize_order_draft(
                OrderDraft(
                    symbol="AAPL",
                    side="HOLD",  # type: ignore[arg-type]
                    order_type="LMT",
                    source_kind="initial_base",
                    shares=1,
                    limit_price=Decimal("100.00"),
                )
            )
        with pytest.raises(ValidationError):
            normalize_order_draft(
                OrderDraft(
                    symbol="AAPL",
                    side="BUY",
                    order_type="MKT",  # type: ignore[arg-type]
                    source_kind="initial_base",
                    shares=1,
                    limit_price=Decimal("100.00"),
                )
            )
        with pytest.raises(ValidationError):
            normalize_order_draft(
                OrderDraft(
                    symbol="AAPL",
                    side="BUY",
                    order_type="LMT",
                    source_kind="unknown",  # type: ignore[arg-type]
                    shares=1,
                    limit_price=Decimal("100.00"),
                )
            )

        # Invalid initial_status, empty/duplicate order_ids, invalid idempotency_key, invalid status filter
        draft = OrderDraft(
            symbol="AAPL",
            side="BUY",
            order_type="LMT",
            source_kind="initial_base",
            shares=5,
            limit_price=Decimal("200.00"),
            client_ref="  ",
        )
        with pytest.raises(ValidationError):
            await adapter.queue_orders([draft], initial_status="submitted")  # type: ignore[arg-type]

        created = await adapter.queue_orders([draft], initial_status="pending_review")
        oid = created[0].id

        with pytest.raises(ValidationError):
            await adapter.submit_orders([], idempotency_key="k1")
        with pytest.raises(ValidationError):
            await adapter.submit_orders(["  "], idempotency_key="k1")
        with pytest.raises(ValidationError):
            await adapter.submit_orders([oid, oid], idempotency_key="k1")
        with pytest.raises(ValidationError):
            await adapter.submit_orders([oid], idempotency_key="   ")
        with pytest.raises(ValidationError):
            await adapter.submit_orders([oid], idempotency_key="k" * 129)
        with pytest.raises(NotFoundError):
            await adapter.mark_pending_review(["missing-id"])
        with pytest.raises(ValidationError):
            await adapter.list_orders(status="invalid")  # type: ignore[arg-type]

        # Test IntegrityError fallback path during concurrent submission race
        first_res = await adapter.submit_orders([oid], idempotency_key="race-key")
        assert first_res.idempotent_replay is False

        # Simulate concurrent race where db.get returns None initially, then db.flush hits IntegrityError
        original_get = Session.get
        original_flush = Session.flush
        calls = {"get": 0}

        def _fake_get(self_session: Session, entity: Any, ident: Any, **kwargs: Any) -> Any:
            calls["get"] += 1
            if calls["get"] == 1:
                return None
            return original_get(self_session, entity, ident, **kwargs)

        def _fake_flush(self_session: Session, *args: Any, **kwargs: Any) -> None:
            raise IntegrityError("INSERT INTO order_submissions", {}, Exception("duplicate key"))

        # Create a fresh pending_review order to exercise the IntegrityError branch
        second = await adapter.queue_orders([draft], initial_status="pending_review")
        with (
            patch.object(Session, "get", _fake_get),
            patch.object(Session, "flush", _fake_flush),
            pytest.raises(IdempotencyConflictError),
        ):
            await adapter.submit_orders([second[0].id], idempotency_key="race-key")

        # Restore and confirm normal OrderStateError on already-submitted order with new key
        with pytest.raises(OrderStateError):
            await adapter.submit_orders([oid], idempotency_key="another-key")

        # Make sure original_flush is still intact and LMT default fill price works
        filled = await adapter.simulate_fill(oid)
        assert filled.filled_price == Decimal("200.00")
        assert filled.filled_shares == 5
        assert original_flush is Session.flush

    asyncio.run(_run())
