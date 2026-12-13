"""Tests for DataPoller.trigger_immediate_refresh."""

import asyncio
from datetime import datetime, timezone

from server.vw.models import VehicleState
from server.vw.poller import DataPoller

_STATE = VehicleState(
    vin="WVWTEST123",
    battery_level_pct=50.0,
    recorded_at=datetime(2026, 6, 2, 12, 0, 0, tzinfo=timezone.utc),
)


class TestTriggerImmediateRefresh:
    async def test_returns_fresh_state(self):
        poller = DataPoller()

        async def fake_fetch(vin: str) -> None:
            poller._cache[vin] = _STATE

        poller._fetch_for_vin = fake_fetch  # type: ignore[method-assign]

        assert await poller.trigger_immediate_refresh("WVWTEST123") == _STATE

    async def test_returns_promptly_when_fetch_yields_no_data(self):
        """A failed fetch must not leave the caller waiting for the full timeout."""
        poller = DataPoller()

        async def fake_fetch(vin: str) -> None:
            return None  # e.g. portal error or unparseable ZIP

        poller._fetch_for_vin = fake_fetch  # type: ignore[method-assign]

        result = await asyncio.wait_for(
            poller.trigger_immediate_refresh("WVWTEST123"), timeout=5
        )
        assert result is None

    async def test_concurrent_callers_share_one_fetch(self):
        poller = DataPoller()
        calls = 0

        async def fake_fetch(vin: str) -> None:
            nonlocal calls
            calls += 1
            await asyncio.sleep(0.01)
            poller._cache[vin] = _STATE

        poller._fetch_for_vin = fake_fetch  # type: ignore[method-assign]

        results = await asyncio.gather(
            poller.trigger_immediate_refresh("WVWTEST123"),
            poller.trigger_immediate_refresh("WVWTEST123"),
        )
        assert results == [_STATE, _STATE]
        assert calls == 1

    async def test_finished_refresh_tasks_are_not_retained(self):
        poller = DataPoller()

        async def fake_fetch(vin: str) -> None:
            poller._cache[vin] = _STATE

        poller._fetch_for_vin = fake_fetch  # type: ignore[method-assign]

        await poller.trigger_immediate_refresh("WVWTEST123")
        await asyncio.sleep(0)  # let the done-callback run

        assert poller._refresh_tasks == {}
