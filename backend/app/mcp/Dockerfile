# Hosted Snowflake MCP server image (for OpenShift).
#
# Build from the backend/ directory so the app package is on the path:
#   docker build -f app/mcp/Dockerfile -t snowflake-mcp:latest .
#
# The image contains NO credentials. At runtime it validates each caller's Okta
# OAuth token and forwards it to Snowflake, so every request runs as that user.
FROM python:3.12-slim

WORKDIR /app

# Slim, server-only dependencies (no FastAPI/LangGraph).
COPY app/mcp/requirements.txt /app/mcp-requirements.txt
RUN pip install --no-cache-dir -r /app/mcp-requirements.txt

# Just the code the server needs.
COPY app/__init__.py /app/app/__init__.py
COPY app/mcp/__init__.py /app/app/mcp/__init__.py
COPY app/mcp/snowflake_server.py /app/app/mcp/snowflake_server.py

# Hosted mode, listening on 8080. Snowflake/Okta config is supplied via env
# (ConfigMap) and Secret at deploy time — never baked into the image.
ENV MCP_TRANSPORT=http \
    MCP_HOST=0.0.0.0 \
    MCP_PORT=8080 \
    SNOWFLAKE_READ_ONLY=true

# OpenShift runs containers as an arbitrary non-root UID; nothing here needs root.
EXPOSE 8080
CMD ["python", "-m", "app.mcp.snowflake_server"]
