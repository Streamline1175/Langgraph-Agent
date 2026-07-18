"""Interactive OAuth (browser/SSO) for the Snowflake MCP server.

This mirrors how you authenticate in VS Code: the Snowflake team gives you a
**client ID**, the app opens an Okta/SSO URL in your browser, you log in as
yourself, and the returned token is used for every MCP request — so the server
runs as *you*.

It uses the MCP SDK's OAuth client (authorization-code + PKCE). The server's
OAuth endpoints and scopes are discovered automatically from its well-known
metadata — the same discovery VS Code does — so you only supply the client ID,
a loopback redirect URI, and (optionally) a scope.
"""

from __future__ import annotations

import asyncio
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

from mcp.client.auth import OAuthClientProvider, TokenStorage
from mcp.shared.auth import OAuthClientInformationFull, OAuthClientMetadata, OAuthToken


class _MemoryStorage(TokenStorage):
    """In-memory token store, pre-seeded with the issued client ID.

    Pre-seeding client info makes the provider use *your* client ID instead of
    attempting dynamic client registration. Tokens live only for this process,
    so a fresh `python app.py` re-runs the browser login (like a new session).
    """

    def __init__(self, client_id: str, redirect_uri: str, scope: str | None):
        self._tokens: OAuthToken | None = None
        self._client = OAuthClientInformationFull(
            client_id=client_id,
            redirect_uris=[redirect_uri],
            grant_types=["authorization_code", "refresh_token"],
            response_types=["code"],
            token_endpoint_auth_method="none",  # public client + PKCE
            scope=scope or None,
        )

    async def get_tokens(self) -> OAuthToken | None:
        return self._tokens

    async def set_tokens(self, tokens: OAuthToken) -> None:
        self._tokens = tokens

    async def get_client_info(self) -> OAuthClientInformationFull | None:
        return self._client

    async def set_client_info(self, client_info: OAuthClientInformationFull) -> None:
        self._client = client_info


class _CallbackServer:
    """Tiny loopback HTTP server that captures the OAuth redirect once."""

    def __init__(self, host: str, port: int):
        self.result: dict[str, str | None] = {}
        self._event = threading.Event()
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):  # silence
                pass

            def do_GET(self):  # noqa: N802
                q = parse_qs(urlparse(self.path).query)
                outer.result = {
                    "code": (q.get("code") or [None])[0],
                    "state": (q.get("state") or [None])[0],
                    "error": (q.get("error") or [None])[0],
                }
                outer._event.set()
                self.send_response(200)
                self.send_header("Content-Type", "text/html")
                self.end_headers()
                self.wfile.write(
                    b"<html><body style='font:16px system-ui;padding:40px'>"
                    b"<h3>Authentication complete.</h3>"
                    b"<p>You can close this tab and return to the app.</p>"
                    b"</body></html>"
                )

        self._httpd = HTTPServer((host, port), Handler)
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)

    def start(self) -> None:
        self._thread.start()

    async def wait(self, timeout: float) -> dict[str, str | None]:
        await asyncio.get_event_loop().run_in_executor(None, self._event.wait, timeout)
        return self.result


def build_oauth_provider(
    server_url: str,
    client_id: str,
    redirect_uri: str,
    callback_host: str,
    callback_port: int,
    scope: str | None = None,
    timeout: float = 300.0,
) -> OAuthClientProvider:
    """Return an httpx-compatible OAuth provider that drives the browser flow."""
    callback = _CallbackServer(callback_host, callback_port)
    callback.start()

    async def redirect_handler(authorization_url: str) -> None:
        # This is the "opens a URL to authenticate with Okta/SSO" step.
        webbrowser.open(authorization_url)
        print(f"\n[auth] Opened browser to sign in. If it didn't open, visit:\n{authorization_url}\n")

    async def callback_handler() -> tuple[str, str | None]:
        res = await callback.wait(timeout)
        if res.get("error"):
            raise RuntimeError(f"OAuth error from server: {res['error']}")
        if not res.get("code"):
            raise RuntimeError("Timed out waiting for the OAuth browser callback")
        return res["code"], res.get("state")

    return OAuthClientProvider(
        server_url=server_url,
        client_metadata=OAuthClientMetadata(
            client_name="LangGraph Snowflake Validator",
            redirect_uris=[redirect_uri],
            grant_types=["authorization_code", "refresh_token"],
            response_types=["code"],
            token_endpoint_auth_method="none",
            scope=scope or None,
        ),
        storage=_MemoryStorage(client_id, redirect_uri, scope),
        redirect_handler=redirect_handler,
        callback_handler=callback_handler,
        timeout=timeout,
    )
