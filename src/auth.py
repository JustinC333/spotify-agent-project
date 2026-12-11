import os
import threading
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import spotipy
from spotipy.oauth2 import SpotifyOAuth
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent.parent / ".env")

SCOPES = " ".join([
    "user-read-playback-state",
    "user-modify-playback-state",
    "user-read-currently-playing",
    "playlist-read-private",
    "playlist-modify-public",
    "playlist-modify-private",
    "user-library-read",
    "user-library-modify",
    "user-read-private",
    "user-top-read",
    "user-read-recently-played",
    "playlist-read-collaborative",
    "user-follow-read",
])

CACHE_PATH = str(Path(__file__).parent.parent / ".spotify_cache")

# Read redirect URI from env so it stays in sync with the Spotify dashboard setting
REDIRECT_URI = os.environ.get("SPOTIFY_REDIRECT_URI", "http://127.0.0.1:9090")
# Derive the port from the redirect URI so the local server always binds to the right port
_parsed = urllib.parse.urlparse(REDIRECT_URI)
PORT = _parsed.port or 9090
HOST = _parsed.hostname or "127.0.0.1"


class _CallbackHandler(BaseHTTPRequestHandler):
    """Handles the single GET request Spotify sends to the redirect URI."""

    def do_GET(self):
        # Pull the authorization code out of the query string (?code=...)
        params = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        self.server.auth_code = params.get("code", [None])[0]

        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(b"<h1>Spotify auth successful! You can close this tab.</h1>")

        # Shut the server down from a separate thread so this handler can finish
        # returning the response before the socket closes
        threading.Thread(target=self.server.shutdown, daemon=True).start()

    def log_message(self, format, *args):
        pass  # Suppress per-request log noise


def _build_auth_manager() -> SpotifyOAuth:
    return SpotifyOAuth(
        client_id=os.environ["SPOTIFY_CLIENT_ID"],
        client_secret=os.environ["SPOTIFY_CLIENT_SECRET"],
        redirect_uri=REDIRECT_URI,
        scope=SCOPES,
        cache_path=CACHE_PATH,
        open_browser=False,  # We open the browser ourselves, after the server is ready
    )


def get_spotify_client() -> spotipy.Spotify:
    """Return an authenticated spotipy.Spotify instance.

    - If a valid token is cached, uses it immediately (no browser).
    - If the cached token is expired, refreshes it automatically (no browser).
    - If no cache exists, spins up a local HTTP server on PORT, opens the
      Spotify login page in the browser, catches the OAuth callback, exchanges
      the code for tokens, caches them, then shuts the server down cleanly.
    """
    auth_manager = _build_auth_manager()

    # validate_token: returns None if no cache, returns refreshed token_info if
    # expired-but-refreshable, returns existing token_info if still valid
    token_info = auth_manager.validate_token(auth_manager.cache_handler.get_cached_token())

    if token_info:
        # Token is good (possibly just refreshed) — skip the browser entirely
        return spotipy.Spotify(auth_manager=auth_manager)

    # ── Full OAuth flow ────────────────────────────────────────────────────────
    # Start the local callback server before opening the browser so it's ready
    # to receive the redirect the moment the user approves access
    server = HTTPServer((HOST, PORT), _CallbackHandler)
    server.auth_code = None

    server_thread = threading.Thread(target=server.serve_forever, daemon=True)
    server_thread.start()

    auth_url = auth_manager.get_authorize_url()
    print(f"Opening Spotify login in your browser...\n{auth_url}")
    webbrowser.open(auth_url)

    # Block until _CallbackHandler shuts the server down (or 2-minute timeout)
    server_thread.join(timeout=120)
    server.server_close()

    if not server.auth_code:
        raise RuntimeError(
            "Spotify OAuth callback not received within 120 seconds. "
            "Make sure the redirect URI in your Spotify app dashboard matches: "
            f"{REDIRECT_URI}"
        )

    # Exchange the authorization code for access + refresh tokens.
    # check_cache=False skips the cache read (we already know there's nothing there)
    # and the result is automatically written to .spotify_cache by Spotipy.
    auth_manager.get_access_token(server.auth_code, as_dict=True, check_cache=False)

    # Return a client backed by auth_manager so future calls auto-refresh the token
    return spotipy.Spotify(auth_manager=auth_manager)
