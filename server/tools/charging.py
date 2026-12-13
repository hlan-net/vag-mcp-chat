from fastmcp.server.auth import require_scopes

from server import mcp_instance as mcp
from server.tools._common import freshness, load_vehicle_state


@mcp.tool(auth=require_scopes("vehicle:read"))
async def get_charging_status(vin: str = "") -> dict:
    """Return detailed charging info: power, target SoC, and session state.

    Args:
        vin: Vehicle Identification Number. Defaults to VW_DEFAULT_VIN if empty.
    """
    vehicle_state = await load_vehicle_state(vin)
    if isinstance(vehicle_state, dict):
        return vehicle_state

    return {
        "vin": vehicle_state.vin,
        "is_charging": vehicle_state.is_charging,
        "charging_power_kw": vehicle_state.charging_power_kw,
        "battery_level_pct": vehicle_state.battery_level_pct,
        "charge_target_pct": vehicle_state.charge_target_pct,
        "range_km": vehicle_state.range_km,
        **freshness(vehicle_state),
    }
