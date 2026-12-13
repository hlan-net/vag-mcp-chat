from fastmcp.server.auth import require_scopes

from server import mcp_instance as mcp
from server.tools._common import freshness, load_vehicle_state


@mcp.tool(auth=require_scopes("vehicle:read"))
async def get_climate_status(vin: str = "") -> dict:
    """Return cabin and exterior temperature and whether climatisation is active.

    Args:
        vin: Vehicle Identification Number. Defaults to VW_DEFAULT_VIN if empty.
    """
    vehicle_state = await load_vehicle_state(vin)
    if isinstance(vehicle_state, dict):
        return vehicle_state

    return {
        "vin": vehicle_state.vin,
        "climate_active": vehicle_state.climate_active,
        "interior_temp_c": vehicle_state.interior_temp_c,
        "exterior_temp_c": vehicle_state.exterior_temp_c,
        **freshness(vehicle_state),
    }
