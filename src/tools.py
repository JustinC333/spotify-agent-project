import requests
import spotipy

from src.auth import get_spotify_client

sp = get_spotify_client()


def search_tracks(query: str, limit: int = 5) -> list[dict]:
    """Search the Spotify catalog for tracks matching a query string.

    Args:
        query: The search query (artist name, song title, keywords, etc.).
        limit: Maximum number of results to return (default 5).

    Returns:
        List of dicts, each with keys: id, name, artist, album, uri, duration_ms.
        On error, returns a dict with success=False and a message field.
    """
    try:
        results = sp.search(q=query, type="track", limit=min(limit, 5))
        tracks = []
        for item in results["tracks"]["items"]:
            tracks.append({
                "id": item["id"],
                "name": item["name"],
                "artist": ", ".join(a["name"] for a in item["artists"]),
                "album": item["album"]["name"],
                "uri": item["uri"],
                "duration_ms": item["duration_ms"],
            })
        return tracks
    except spotipy.exceptions.SpotifyException as e:
        return {"success": False, "message": str(e)}


def get_current_track() -> dict | None:
    """Return information about the currently playing Spotify track.

    Returns:
        Dict with keys: name, artist, album, uri, is_playing, progress_ms.
        Returns None if nothing is currently playing.
        On error, returns a dict with success=False and a message field.
    """
    try:
        playback = sp.current_playback()
        if playback is None or playback.get("item") is None:
            return None
        item = playback["item"]
        return {
            "name": item["name"],
            "artist": ", ".join(a["name"] for a in item["artists"]),
            "album": item["album"]["name"],
            "uri": item["uri"],
            "is_playing": playback["is_playing"],
            "progress_ms": playback["progress_ms"],
        }
    except spotipy.exceptions.SpotifyException as e:
        return {"success": False, "message": str(e)}


def get_user_playlists(limit: int = 10) -> list[dict]:
    """Return the current user's Spotify playlists.

    Args:
        limit: Maximum number of playlists to return (default 10).

    Returns:
        List of dicts, each with keys: id, name, track_count, uri.
        On error, returns a dict with success=False and a message field.
    """
    try:
        results = sp.current_user_playlists(limit=limit)
        playlists = []
        for item in results["items"]:
            playlists.append({
                "id": item["id"],
                "name": item["name"],
                "track_count": item.get("tracks", {}).get("total", 0),
                "uri": item["uri"],
            })
        return playlists
    except spotipy.exceptions.SpotifyException as e:
        return {"success": False, "message": str(e)}



def play_track(uri: str) -> dict:
    """Start playing a specific track by its Spotify URI.

    Requires Spotify Premium. Plays the track on the user's active device.

    Args:
        uri: The Spotify track URI (e.g. "spotify:track:4uLU6hMCjMI75M1A2tKUQC").

    Returns:
        Dict with keys: success (bool), message (str).
    """
    try:
        sp.start_playback(uris=[uri])
        return {"success": True, "message": f"Now playing {uri}."}
    except spotipy.exceptions.SpotifyException as e:
        return {"success": False, "message": str(e)}


def add_to_queue(uri: str) -> dict:
    """Add a track to the user's Spotify playback queue.

    Requires Spotify Premium.

    Args:
        uri: The Spotify track URI to add to the queue.

    Returns:
        Dict with keys: success (bool), message (str).
    """
    try:
        sp.add_to_queue(uri)
        return {"success": True, "message": f"Added {uri} to queue."}
    except spotipy.exceptions.SpotifyException as e:
        return {"success": False, "message": str(e)}


def create_playlist(name: str, description: str = "") -> dict:
    """Create a new empty public playlist for the current user.

    Args:
        name: The name for the new playlist.
        description: An optional description for the playlist.

    Returns:
        Dict with keys: id, name, uri, success (bool).
        On error, returns a dict with success=False and a message field.
    """
    try:
        token = sp.auth_manager.get_access_token(as_dict=False)
        response = requests.post(
            "https://api.spotify.com/v1/me/playlists",
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
            },
            json={
                "name": name,
                "description": description,
                "public": True,
            },
        )
        response.raise_for_status()
        playlist = response.json()
        return {
            "id": playlist["id"],
            "name": playlist["name"],
            "uri": playlist["uri"],
            "success": True,
        }
    except Exception as e:
        return {"success": False, "message": str(e)}


def get_artist_top_tracks(artist_name: str, limit: int = 5) -> list[dict]:
    """Return the most popular tracks for a given artist.

    Args:
        artist_name: The name of the artist to look up.
        limit: Maximum number of top tracks to return (default 5).

    Returns:
        List of dicts, each with keys: id, name, artist, album, uri, popularity.
        Returns an empty list with a message if the artist is not found.
        On error, returns a dict with success=False and a message field.
    """
    try:
        results = sp.search(q=artist_name, type="track", limit=5)
        items = results.get("tracks", {}).get("items", [])

        items.sort(key=lambda t: t["popularity"], reverse=True)

        return [
            {
                "id": item["id"],
                "name": item["name"],
                "artist": ", ".join(a["name"] for a in item["artists"]),
                "album": item["album"]["name"],
                "uri": item["uri"],
                "popularity": item["popularity"],
            }
            for item in items[:limit]
        ]
    except spotipy.exceptions.SpotifyException as e:
        return {"success": False, "message": str(e)}


def add_to_playlist(playlist_id: str, track_uris: list[str]) -> dict:
    """Add one or more tracks to an existing playlist.

    Args:
        playlist_id: The Spotify playlist ID to add tracks to.
        track_uris: List of Spotify track URIs to add.

    Returns:
        Dict with keys: success (bool), message (str), tracks_added (int).
        On error, returns a dict with success=False and a message field.
    """
    try:
        sp.playlist_add_items(playlist_id, track_uris)
        return {
            "success": True,
            "message": f"Added {len(track_uris)} track(s) to playlist {playlist_id}.",
            "tracks_added": len(track_uris),
        }
    except spotipy.exceptions.SpotifyException as e:
        return {"success": False, "message": str(e)}


def get_user_top_tracks(limit: int = 5, time_range: str = "medium_term") -> list[dict]:
    try:
        token = sp.auth_manager.get_access_token(as_dict=False)
        response = requests.get(
            "https://api.spotify.com/v1/me/top/tracks",
            headers={"Authorization": f"Bearer {token}"},
            params={"limit": min(limit, 5), "time_range": time_range}
        )
        response.raise_for_status()
        data = response.json()
        return [
            {
                "id": t["id"],
                "name": t["name"],
                "artist": ", ".join(a["name"] for a in t["artists"]),
                "album": t["album"]["name"],
                "uri": t["uri"]
            }
            for t in data.get("items", [])
        ]
    except Exception as e:
        return {"success": False, "message": str(e)}


def get_recently_played(limit=5) -> list[dict]:
    try:
        token = sp.auth_manager.get_access_token(as_dict=False)
        response = requests.get(
            "https://api.spotify.com/v1/me/player/recently-played",
            headers={"Authorization": f"Bearer {token}"},
            params={"limit": min(limit, 5)}
        )
        response.raise_for_status()
        data = response.json()

        return [
            {
                "id": item["track"]["id"],
                "name": item["track"]["name"],
                "artist": ", ".join(a["name"] for a in item["track"]["artists"]),
                "album": item["track"]["album"]["name"],
                "uri": item["track"]["uri"]
            }
            for item in data.get("items", [])
        ]
    except Exception as e:
        return {"success": False, "message": str(e)}


def get_saved_tracks(limit: int = 10) -> list[dict]:
    try:
        results = sp.current_user_saved_tracks(limit=limit)
        tracks = []
        for item in results["items"]:
            track = item["track"]
            tracks.append({
                "id": track["id"],
                "name": track["name"],
                "artist": ", ".join(a["name"] for a in track["artists"]),
                "album": track["album"]["name"],
                "uri": track["uri"],
            })
        return tracks
    except Exception as e:
        return {"success": False, "message": str(e)}


def pause_playback() -> dict:
    try:
        sp.pause_playback()
        return {"success": True, "message": "Playback paused"}
    except Exception as e:
        return {"success": False, "message": str(e)}


def skip_track() -> dict:
    try:
        sp.next_track()
        return {"success": True, "message": "Skipped to next track"}
    except Exception as e:
        return {"success": False, "message": str(e)}


def previous_track() -> dict:
    """Skip to the previous track on Spotify.

    Returns:
        Dict with keys: success (bool), message (str).
    """
    try:
        sp.previous_track()
        return {"success": True, "message": "Skipped to previous track."}
    except spotipy.exceptions.SpotifyException as e:
        return {"success": False, "message": str(e)}


def resume_playback() -> dict:
    """Resume Spotify playback.

    Returns:
        Dict with keys: success (bool), message (str).
    """
    try:
        sp.start_playback()
        return {"success": True, "message": "Playback resumed."}
    except spotipy.exceptions.SpotifyException as e:
        return {"success": False, "message": str(e)}


def save_track(uri: str) -> dict:
    """Save/like a track to the user's Spotify library.

    Args:
        uri: The Spotify track URI to save.

    Returns:
        Dict with keys: success (bool), message (str).
    """
    try:
        token = sp.auth_manager.get_access_token(as_dict=False)
        response = requests.put(
            "https://api.spotify.com/v1/me/library",
            headers={"Authorization": f"Bearer {token}"},
            params={"uris": uri}
        )
        response.raise_for_status()
        return {"success": True, "message": f"Track saved to your library."}
    except Exception as e:
        return {"success": False, "message": str(e)}


def remove_saved_track(uri: str) -> dict:
    """Remove/unlike a track from the user's Spotify library.

    Args:
        uri: The Spotify track URI to remove.

    Returns:
        Dict with keys: success (bool), message (str).
    """
    try:
        token = sp.auth_manager.get_access_token(as_dict=False)
        response = requests.delete(
            "https://api.spotify.com/v1/me/library",
            headers={"Authorization": f"Bearer {token}"},
            params={"uris": uri}
        )
        response.raise_for_status()
        return {"success": True, "message": f"Track removed from your library."}
    except Exception as e:
        return {"success": False, "message": str(e)}


def set_shuffle(state: bool) -> dict:
    """Toggle shuffle mode on or off for Spotify playback.

    Args:
        state: True to enable shuffle, False to disable.

    Returns:
        Dict with keys: success (bool), message (str).
    """
    try:
        sp.shuffle(state)
        status = "enabled" if state else "disabled"
        return {"success": True, "message": f"Shuffle {status}."}
    except spotipy.exceptions.SpotifyException as e:
        return {"success": False, "message": str(e)}


def set_repeat(state: str) -> dict:
    """Set the repeat mode for Spotify playback.

    Args:
        state: Repeat mode - "off", "track" (repeat current song), or "context" (repeat playlist/album).

    Returns:
        Dict with keys: success (bool), message (str).
    """
    try:
        if state not in ("off", "track", "context"):
            return {"success": False, "message": "state must be 'off', 'track', or 'context'."}
        sp.repeat(state)
        return {"success": True, "message": f"Repeat mode set to {state}."}
    except spotipy.exceptions.SpotifyException as e:
        return {"success": False, "message": str(e)}


def seek_to_position(position_ms: int) -> dict:
    """Seek to a specific position in the currently playing track.

    Args:
        position_ms: Position in milliseconds to seek to.

    Returns:
        Dict with keys: success (bool), message (str).
    """
    try:
        if position_ms < 0:
            return {"success": False, "message": "Position must be 0 or greater."}
        sp.seek_track(position_ms)
        seconds = position_ms // 1000
        minutes = seconds // 60
        remaining_seconds = seconds % 60
        return {"success": True, "message": f"Seeked to {minutes}:{remaining_seconds:02d}."}
    except spotipy.exceptions.SpotifyException as e:
        return {"success": False, "message": str(e)}


def set_volume(volume: int) -> dict:
    """Set the playback volume on Spotify.

    Args:
        volume: Volume level from 0 to 100.

    Returns:
        Dict with keys: success (bool), message (str).
    """
    try:
        if volume < 0 or volume > 100:
            return {"success": False, "message": "Volume must be between 0 and 100."}
        sp.volume(volume)
        return {"success": True, "message": f"Volume set to {volume}."}
    except spotipy.exceptions.SpotifyException as e:
        return {"success": False, "message": str(e)}


def get_artist_albums(artist_name: str) -> list[dict]:
    """Get a list of albums by a specific artist.

    Args:
        artist_name: The name of the artist to look up.

    Returns:
        List of dicts with keys: id, name, release_date, total_tracks, uri.
        On error, returns a dict with success=False and a message field.
    """
    try:
        results = sp.search(q=artist_name, type="artist", limit=1)
        items = results.get("artists", {}).get("items", [])
        if not items:
            return {"success": False, "message": f"No artist found for '{artist_name}'"}

        artist_id = items[0]["id"]
        token = sp.auth_manager.get_access_token(as_dict=False)
        response = requests.get(
            f"https://api.spotify.com/v1/artists/{artist_id}/albums",
            headers={"Authorization": f"Bearer {token}"},
            params={"limit": 10, "include_groups": "album"}
        )
        response.raise_for_status()
        data = response.json()

        return [
            {
                "id": album["id"],
                "name": album["name"],
                "release_date": album.get("release_date", "Unknown"),
                "total_tracks": album.get("total_tracks", 0),
                "uri": album["uri"]
            }
            for album in data.get("items", [])
        ]
    except Exception as e:
        return {"success": False, "message": str(e)}


def get_album_tracks(album_name: str, artist_name: str = "") -> list[dict]:
    """Get all tracks from a specific album.

    Args:
        album_name: The name of the album to look up.
        artist_name: Optional artist name to narrow down the search.

    Returns:
        List of dicts with keys: id, name, artist, uri, duration_ms, track_number.
        On error, returns a dict with success=False and a message field.
    """
    try:
        query = f"album:{album_name}"
        if artist_name:
            query += f" artist:{artist_name}"

        results = sp.search(q=query, type="album", limit=1)
        items = results.get("albums", {}).get("items", [])
        if not items:
            return {"success": False, "message": f"No album found for '{album_name}'"}

        album_id = items[0]["id"]
        token = sp.auth_manager.get_access_token(as_dict=False)
        response = requests.get(
            f"https://api.spotify.com/v1/albums/{album_id}/tracks",
            headers={"Authorization": f"Bearer {token}"},
            params={"limit": 5}
        )
        response.raise_for_status()
        data = response.json()

        return [
            {
                "id": track["id"],
                "name": track["name"],
                "artist": ", ".join(a["name"] for a in track["artists"]),
                "uri": track["uri"],
                "duration_ms": track["duration_ms"],
                "track_number": track["track_number"]
            }
            for track in data.get("items", [])
        ]
    except Exception as e:
        return {"success": False, "message": str(e)}


if __name__ == "__main__":
    print("=== search_tracks('Lana Del Rey ', limit=3) ===")
    results = search_tracks("Lana Del Rey ", limit=3)
    for track in results:
        print(f"  {track['name']} — {track['artist']} ({track['album']})")
        print(f"    URI: {track['uri']}  |  Duration: {track['duration_ms']}ms")

    print("\n=== get_current_track() ===")
    current = get_current_track()
    if current is None:
        print("  Nothing is currently playing.")
    elif not current.get("success", True):
        print(f"  Error: {current['message']}")
    else:
        status = "playing" if current["is_playing"] else "paused"
        print(f"  {current['name']} — {current['artist']} ({current['album']})")
        print(f"    Status: {status}  |  Progress: {current['progress_ms']}ms")

    print("\n=== get_user_playlists(limit=5) ===")
    playlists = get_user_playlists(limit=5)
    for pl in playlists:
        print(f"  {pl['name']}  ({pl['track_count']} tracks)")
        print(f"    URI: {pl['uri']}")
