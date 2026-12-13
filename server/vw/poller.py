"""Background poller for VW EU Data Act telemetry.

Runs as an asyncio task alongside the FastMCP server. Every
VW_DATA_POLL_INTERVAL_SECONDS (default 14 min), it:
  1. Loads the current VW access token from the encrypted store.
  2. Requests a new data package from the EU Data Act portal.
  3. Waits up to 15 minutes for the ZIP to become available.
  4. Parses the ZIP and updates the in-memory VehicleState cache.

Tool calls read from the cache (see server/state.py). On the first call when
the cache is empty, trigger_immediate_refresh() is awaited instead.
"""

import asyncio
import logging

from server.auth.token_store import token_store
from server.settings import settings
from server.vw.client import VWDataActClient
from server.vw.models import VehicleState
from server.vw.parser import parse_zip

logger = logging.getLogger(__name__)

# Slightly longer than the client's 15-minute package wait, so the fetch itself
# normally finishes (or fails) before the caller gives up.
_REFRESH_TIMEOUT_S = 960


class DataPoller:
    def __init__(self) -> None:
        self._cache: dict[str, VehicleState] = {}
        self._task: asyncio.Task | None = None
        self._refresh_tasks: dict[str, asyncio.Task] = {}

    # ── Lifecycle ──────────────────────────────────────────────────────────────

    def start(self) -> None:
        self._task = asyncio.create_task(self._poll_loop(), name="vw-poller")
        logger.info("VW data poller started (interval=%ds)", settings.vw_data_poll_interval_seconds)

    def stop(self) -> None:
        if self._task and not self._task.done():
            self._task.cancel()
        for task in self._refresh_tasks.values():
            if not task.done():
                task.cancel()
        self._refresh_tasks.clear()

    # ── Public API (used by tools) ─────────────────────────────────────────────

    def get_cached_state(self, vin: str) -> VehicleState | None:
        return self._cache.get(vin)

    async def trigger_immediate_refresh(self, vin: str) -> VehicleState | None:
        """Fetch a fresh data package now, waiting up to 16 minutes.

        Concurrent callers for the same VIN share a single in-flight fetch
        rather than each requesting a new package from the portal. Returns as
        soon as the fetch finishes, whether or not it produced data.
        """
        task = self._refresh_tasks.get(vin)
        if task is None or task.done():
            task = asyncio.create_task(self._fetch_for_vin(vin), name=f"vw-refresh-{vin}")
            self._refresh_tasks[vin] = task
            task.add_done_callback(lambda done, vin=vin: self._forget_refresh(vin, done))
        try:
            # shield() so one caller timing out or disconnecting does not cancel
            # the fetch for the other waiters.
            await asyncio.wait_for(asyncio.shield(task), timeout=_REFRESH_TIMEOUT_S)
        except asyncio.TimeoutError:
            logger.warning("Immediate refresh timed out for VIN %s", vin)
        return self._cache.get(vin)

    # ── Internal ───────────────────────────────────────────────────────────────

    def _forget_refresh(self, vin: str, task: asyncio.Task) -> None:
        """Drop a finished refresh task, unless a newer one has replaced it."""
        if self._refresh_tasks.get(vin) is task:
            del self._refresh_tasks[vin]

    async def _poll_loop(self) -> None:
        while True:
            try:
                await self._poll_all_vins()
            except asyncio.CancelledError:
                break
            except Exception:
                logger.exception("Poller iteration failed")
            await asyncio.sleep(settings.vw_data_poll_interval_seconds)

    async def _poll_all_vins(self) -> None:
        tokens = await token_store.load()
        if tokens is None:
            logger.warning(
                "No VW tokens found. Run `python -m server.setup` first."
            )
            return

        client = VWDataActClient(tokens.access_token)
        try:
            vehicles = await client.list_vehicles()
        except Exception:
            logger.exception("Failed to list vehicles")
            return

        vins: list[str] = [str(v["vin"]) for v in vehicles if v.get("vin")]
        if settings.vw_default_vin and settings.vw_default_vin not in vins:
            vins.append(settings.vw_default_vin)

        for vin in vins:
            await self._fetch_for_vin(vin)

    async def _fetch_for_vin(self, vin: str) -> None:
        tokens = await token_store.load()
        if tokens is None:
            return

        client = VWDataActClient(tokens.access_token)
        try:
            package_id = await client.request_data_package(vin)
            download_url = await client.poll_for_package(package_id)
            zip_bytes = await client.download_zip(download_url)
        except Exception:
            logger.exception("Failed to fetch data package for VIN %s", vin)
            return

        state = parse_zip(zip_bytes, default_vin=vin)
        if state is not None:
            self._cache[vin] = state
            logger.info(
                "Updated cache for VIN %s (recorded_at=%s)", vin, state.recorded_at
            )
        else:
            logger.warning("ZIP parsing yielded no data for VIN %s", vin)


data_poller = DataPoller()
