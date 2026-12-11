"""VW vehicle tools.

Each module registers its tool on the shared FastMCP instance via
`@mcp.tool()` at import time; importing this package registers all of them.
"""

from server.tools import battery, charging, climate, location, summary  # noqa: F401
