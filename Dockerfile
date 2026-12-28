# Container for the reference MCP server in reference/a202_mcp, so that a
# registry checker or an agent host can start the server and speak MCP over
# stdio without preparing a Python environment. The server reads the
# schemas, profiles, and conformance runner from this repository, which is
# why the build context is the repository root and the working directory is
# reference/, exactly as reference/a202_mcp/README.md describes. The
# dependency set and Python version mirror .github/workflows/checks.yml,
# where the same server's tests run on every change.
FROM python:3.12-slim

# The first label is how the MCP Registry verifies that the image at
# ghcr.io/a202-protocol/a202-mcp belongs to the server named
# io.github.a202-protocol/a202-mcp in server.json. The second links the
# GHCR package back to this repository.
LABEL io.modelcontextprotocol.server.name="io.github.a202-protocol/a202-mcp"
LABEL org.opencontainers.image.source="https://github.com/a202-protocol/a202"

WORKDIR /a202
COPY . .

RUN python -m pip install --no-cache-dir \
    "mcp>=2.0,<3" "jsonschema>=4.18" "referencing>=0.30" "cryptography>=41"

# The server needs no privilege, so it runs with none. A state directory
# mounted for A202_MCP_STATE_DIR has to be writable by this user.
RUN useradd --create-home --uid 10001 a202
USER a202

WORKDIR /a202/reference

# Stdio transport: stdout is the protocol channel, and the server prints
# nothing on start.
ENTRYPOINT ["python", "-m", "a202_mcp"]
