from fastmcp.server.auth import require_scopes

from server import mcp_instance as mcp
from server.tools._common import freshness, load_vehicle_state


@mcp.tool(auth=require_scopes("vehicle:read"))
async def get_vehicle_summary(vin: str = "") -> dict:
    """Return a complete snapshot of all available vehicle telemetry fields.

    Use this when the user asks a general question about their car's status.

    Args:
        vin: Vehicle Identification Number. Defaults to VW_DEFAULT_VIN if empty.
    """
    vehicle_state = await load_vehicle_state(vin)
    if isinstance(vehicle_state, dict):
        return vehicle_state

    return {
        "vin": vehicle_state.vin,
        "battery_level_pct": vehicle_state.battery_level_pct,
        "range_km": vehicle_state.range_km,
        "is_charging": vehicle_state.is_charging,
        "charging_power_kw": vehicle_state.charging_power_kw,
        "charge_target_pct": vehicle_state.charge_target_pct,
        "latitude": vehicle_state.latitude,
        "longitude": vehicle_state.longitude,
        "interior_temp_c": vehicle_state.interior_temp_c,
        "exterior_temp_c": vehicle_state.exterior_temp_c,
        "climate_active": vehicle_state.climate_active,
        "odometer_km": vehicle_state.odometer_km,
        **freshness(vehicle_state),
    }
