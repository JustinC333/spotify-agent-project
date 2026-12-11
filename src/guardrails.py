import json

# clear_queue is kept as a prompt injection defense even though no such tool exists —
# a malicious prompt could attempt to simulate bulk queue clearing through repeated tool calls
DISALLOWED_TOOLS = {
    "clear_queue",
}


def validate_tool_call(tool_name: str, tool_input: dict) -> tuple[bool, str]:
    if tool_name in DISALLOWED_TOOLS:
        return (False, f"Tool '{tool_name}' is not allowed.")

    if tool_name == "set_volume":
        volume = tool_input.get("volume")
        if volume is None or not (0 <= volume <= 100):
            return (False, f"Volume must be between 0 and 100, got {volume}.")

    elif tool_name == "seek_to_position":
        position_ms = tool_input.get("position_ms")
        if position_ms is None or position_ms < 0:
            return (False, f"position_ms must be non-negative, got {position_ms}.")

    elif tool_name == "add_to_playlist":
        if not tool_input.get("track_uris"):
            return (False, "track_uris cannot be empty.")

    elif tool_name == "create_playlist":
        name = tool_input.get("name", "")
        if not name or not name.strip():
            return (False, "Playlist name cannot be empty or blank.")

    elif tool_name in ("play_track", "add_to_queue", "save_track", "remove_saved_track"):
        uri = tool_input.get("uri", "")
        if not uri.startswith("spotify:track:"):
            return (False, f"URI must start with 'spotify:track:', got '{uri}'.")

    return (True, "")


class SessionLimiter:
    def __init__(self, max_write_ops=10):
        self.max_write_ops = max_write_ops
        self.write_ops_count = 0

    def check_and_increment(self) -> tuple[bool, str]:
        if self.write_ops_count >= self.max_write_ops:
            return (False, "Session write limit reached. Too many operations in one session.")
        self.write_ops_count += 1
        return (True, "")

    def reset(self):
        self.write_ops_count = 0


def _search_for_uri_name(data, uri):
    if isinstance(data, dict):
        if data.get("uri") == uri:
            return data.get("name") or data.get("track_name")
        for v in data.values():
            result = _search_for_uri_name(v, uri)
            if result:
                return result
    elif isinstance(data, list):
        for item in data:
            result = _search_for_uri_name(item, uri)
            if result:
                return result
    return None


def _find_track_name(uri: str, conversation_history: list) -> str:
    for msg in reversed(conversation_history):
        content = msg.get("content", "")
        if not isinstance(content, list):
            continue
        for block in content:
            block_type = block.get("type") if isinstance(block, dict) else getattr(block, "type", None)
            if block_type != "tool_result":
                continue
            raw = block.get("content", "") if isinstance(block, dict) else getattr(block, "content", "")
            try:
                result = json.loads(raw) if isinstance(raw, str) else raw
                name = _search_for_uri_name(result, uri)
                if name:
                    return name
            except (json.JSONDecodeError, TypeError):
                pass
    return uri


def format_confirmation_message(tool_name: str, tool_input: dict, conversation_history: list) -> str:
    if tool_name == "play_track":
        uri = tool_input.get("uri", "")
        track_name = _find_track_name(uri, conversation_history)
        return f"Play {track_name}?"

    elif tool_name == "add_to_queue":
        uri = tool_input.get("uri", "")
        track_name = _find_track_name(uri, conversation_history)
        return f"Add {track_name} to queue?"

    elif tool_name == "create_playlist":
        name = tool_input.get("name", "")
        return f"Create a new playlist called '{name}'?"

    elif tool_name == "add_to_playlist":
        track_uris = tool_input.get("track_uris", [])
        return f"Add {len(track_uris)} track(s) to playlist?"

    elif tool_name == "pause_playback":
        return "Pause playback?"

    elif tool_name == "resume_playback":
        return "Resume playback?"

    elif tool_name == "skip_track":
        return "Skip to next track?"

    elif tool_name == "previous_track":
        return "Go to previous track?"

    elif tool_name == "save_track":
        return "Like/save this track to your library?"

    elif tool_name == "remove_saved_track":
        return "Unlike/remove this track from your library?"

    elif tool_name == "set_volume":
        volume = tool_input.get("volume", 0)
        return f"Set volume to {volume}%?"

    elif tool_name == "set_shuffle":
        state = tool_input.get("state", False)
        return "Enable shuffle?" if state else "Disable shuffle?"

    elif tool_name == "set_repeat":
        state = tool_input.get("state", "off")
        messages = {
            "off": "Turn off repeat?",
            "track": "Repeat current track?",
            "context": "Repeat current playlist/album?",
        }
        return messages.get(state, "Confirm this action?")

    elif tool_name == "seek_to_position":
        position_ms = tool_input.get("position_ms", 0)
        total_seconds = position_ms // 1000
        minutes = total_seconds // 60
        seconds = total_seconds % 60
        return f"Seek to {minutes}:{seconds:02d}?"

    return "Confirm this action?"
