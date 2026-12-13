"""Helpers shared by the vehicle tool modules."""

from server import state
from server.settings import settings
from server.vw.models import VehicleState

_NO_VIN_ERROR = {"error": "No VIN provided and VW_DEFAULT_VIN is not configured."}
_NO_DATA_ERROR = {"error": "No data available yet. Try again in a few minutes."}


async def load_vehicle_state(
    vin: str, no_data_error: dict | None = None
) -> VehicleState | dict:
    """Resolve the VIN and return its telemetry, or an error payload (a dict).

    Reads the poller cache first and falls back to an immediate refresh when
    nothing is cached yet. `state.data_poller` is looked up at call time so
    tests can patch `server.state.data_poller`.
    """
    vin = vin or settings.vw_default_vin
    if not vin:
        return dict(_NO_VIN_ERROR)

    vehicle_state = state.data_poller.get_cached_state(vin)
    if vehicle_state is None:
        vehicle_state = await state.data_poller.trigger_immediate_refresh(vin)
    if vehicle_state is None:
        return dict(no_data_error or _NO_DATA_ERROR)
    return vehicle_state


def freshness(vehicle_state: VehicleState) -> dict:
    """Fields every tool reports so the caller can judge how old the data is."""
    return {
        "data_age_seconds": round(vehicle_state.data_age_seconds),
        "recorded_at": vehicle_state.recorded_at.isoformat(),
    }
