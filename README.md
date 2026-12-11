# vag-mcp-chat

Chat with your Volkswagen. An MCP server that exposes vehicle telemetry from
the VW **EU Data Act portal** as tools, with a built-in browser chat UI and a
CLI agent.

- **Server** (`server/`) — FastMCP server (OAuth 2.1 Authorization Server and
  Resource Server, with VW OIDC upstream) exposing the MCP endpoint at `/mcp`
  and a web chat UI at `/`.
- **Agent** (`agent/`) — local CLI chat client that connects to the server
  over MCP using OAuth 2.1 + PKCE.

Telemetry is not real-time: the portal delivers a ZIP package within about
15 minutes of a request. A background poller refreshes an in-memory cache
every 14 minutes, and every tool response includes `data_age_seconds`.

## Tools

| Tool | Returns |
|---|---|
| `get_vehicle_battery` | battery level, range, charging state |
| `get_charging_status` | charging power, target SoC, battery level, range |
| `get_climate_status` | interior/exterior temperature, climatisation state |
| `get_vehicle_location` | GPS coordinates, odometer |
| `get_vehicle_summary` | everything above in one snapshot |

All tools take an optional `vin`; when omitted, `VW_DEFAULT_VIN` is used.

## Quick start

Requires Python 3.11+ and [uv](https://docs.astral.sh/uv/).

```bash
uv pip install -e ".[dev]"

cp .env.example .env          # then fill in the values (see below)

python -m server.setup        # one-time VW login; stores encrypted tokens in data/
uvicorn server.main:app --host 0.0.0.0 --port 8000
```

Open <http://localhost:8000> for the web chat, or run the CLI agent against
the running server:

```bash
python -m agent.main --vin WVWXXX... --debug
```

## Configuration

Settings are read from the environment or `.env` (see `.env.example` for the
full list and `server/settings.py` for defaults).

| Variable | Required | Purpose |
|---|---|---|
| `MCP_JWT_SECRET` | yes | Signing key for the JWTs issued to MCP clients |
| `MCP_FERNET_KEY` | yes | Encrypts the stored VW tokens at rest |
| `VW_OIDC_CLIENT_ID` / `VW_OIDC_CLIENT_SECRET` | yes | VW EU Data Act portal OAuth client |
| `MCP_BASE_URL` | no | Public URL of the server (default `http://localhost:8000`) |
| `VW_DEFAULT_VIN` | no | VIN used when a tool call does not name one |
| `OPENAI_API_KEY` / `OPENAI_MODEL` | for chat | Used by the web chat UI and the CLI agent |

Getting the VW OAuth client and registering redirect URIs is described in
[docs/vw-oidc-setup.md](docs/vw-oidc-setup.md).

> **Note:** the web chat UI (`/` and `/api/chat`) has no authentication of its
> own — anyone who can reach it can query the vehicle and use the OpenAI key.
> Only expose it behind an authenticating reverse proxy or on a trusted
> network. The `/mcp` endpoint is protected by OAuth.

## Development

```bash
pytest                               # run all tests
pytest tests/test_parser.py -v       # a single file
```

Tests set their own environment in `tests/conftest.py`; no `.env` is needed.
The portal's ZIP field names are not publicly documented — `server/vw/parser.py`
maps a list of candidate names, so run with `DEBUG` logging against a real ZIP
to discover and add new ones.

## Deployment

A `Dockerfile` and a Helm chart (`helm/vag-mcp-chat`) are included; see
[CLAUDE.md](CLAUDE.md) for the architecture notes and deployment specifics.

## License

See [LICENSE](LICENSE).
