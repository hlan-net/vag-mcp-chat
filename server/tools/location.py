from fastmcp.server.auth import require_scopes

from server import mcp_instance as mcp
from server.tools._common import freshness, load_vehicle_state


@mcp.tool(auth=require_scopes("vehicle:read"))
async def get_vehicle_location(vin: str = "") -> dict:
    """Return the vehicle's last known GPS coordinates and odometer reading.

    Args:
        vin: Vehicle Identification Number. Defaults to VW_DEFAULT_VIN if empty.
    """
    vehicle_state = await load_vehicle_state(vin)
    if isinstance(vehicle_state, dict):
        return vehicle_state

    return {
        "vin": vehicle_state.vin,
        "latitude": vehicle_state.latitude,
        "longitude": vehicle_state.longitude,
        "odometer_km": vehicle_state.odometer_km,
        **freshness(vehicle_state),
    }
