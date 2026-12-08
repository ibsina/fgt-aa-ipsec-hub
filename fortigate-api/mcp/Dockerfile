# FortiGate MCP server container.
# Build context is the fortigate-api/ project root (see docker-compose.yml):
#   docker build -f mcp/Dockerfile -t fortigate-mcp .
#
# Python 3.12 + mcp<2 keeps the proven FastMCP API; fortigate_mcp.py also runs on
# mcp 2.x (MCPServer) if you bump the pin.
FROM python:3.12-slim

WORKDIR /app

# Python deps first (better layer caching).
COPY mcp/requirements.txt /app/mcp/requirements.txt
RUN pip install --no-cache-dir -r /app/mcp/requirements.txt

# App code.
COPY fortiapi.py fgt_apply.py /app/
COPY configs /app/configs
COPY mcp /app/mcp
COPY tests /app/tests

# Serve Streamable HTTP on /mcp so MCP hosts can reach it over the network.
ENV FGT_MCP_TRANSPORT=streamable-http \
    FGT_MCP_HOST=0.0.0.0 \
    FGT_MCP_PORT=8811 \
    FGT_PORT=443 \
    FGT_VDOM=root \
    FGT_VERIFY=0

EXPOSE 8811

HEALTHCHECK --interval=30s --timeout=5s --start-period=5s --retries=3 \
  CMD python -c "import socket; socket.create_connection(('127.0.0.1', 8811), 3)" || exit 1

CMD ["python", "mcp/fortigate_mcp.py"]
