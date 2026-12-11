from fastmcp.server.auth import require_scopes

from server import mcp_instance as mcp
from server.tools._common import freshness, load_vehicle_state


@mcp.tool(auth=require_scopes("vehicle:read"))
async def get_vehicle_battery(vin: str = "") -> dict:
    """Return current battery level, estimated range, and charging state.

    Args:
        vin: Vehicle Identification Number. Defaults to VW_DEFAULT_VIN if empty.
    """
    vehicle_state = await load_vehicle_state(
        vin,
        no_data_error={
            "error": "No data available. The portal may still be preparing your data package.",
            "hint": "Try again in a few minutes.",
        },
    )
    if isinstance(vehicle_state, dict):
        return vehicle_state

    return {
        "vin": vehicle_state.vin,
        "battery_level_pct": vehicle_state.battery_level_pct,
        "range_km": vehicle_state.range_km,
        "is_charging": vehicle_state.is_charging,
        **freshness(vehicle_state),
    }
