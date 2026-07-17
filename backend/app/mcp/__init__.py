"""Custom MCP integration.

This package holds a **credential-free** Snowflake MCP server and the client
wiring that loads its tools into the LangGraph agents. The design goal is that
the server never stores a user's Okta password: identity arrives *at runtime*
— from the local browser SSO flow (stdio) or from a per-request OAuth bearer
token (hosted). See ``README.md`` in this directory for the full picture.
"""
