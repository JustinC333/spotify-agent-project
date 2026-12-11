import json
import os

import anthropic
from dotenv import load_dotenv

from src.guardrails import SessionLimiter, format_confirmation_message, validate_tool_call
from src.tools import (
    add_to_playlist,
    add_to_queue,
    create_playlist,
    get_album_tracks,
    get_artist_albums,
    get_current_track,
    get_recently_played,
    get_saved_tracks,
    get_user_playlists,
    get_user_top_tracks,
    pause_playback,
    play_track,
    previous_track,
    remove_saved_track,
    resume_playback,
    save_track,
    search_tracks,
    seek_to_position,
    set_repeat,
    set_shuffle,
    set_volume,
    skip_track,
)

load_dotenv()

client = anthropic.Anthropic()

TOOL_SCHEMAS = [
    {
        "name": "search_tracks",
        "description": "Search the Spotify catalog for tracks by name, artist, or genre",
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Search query"},
                "limit": {"type": "integer", "description": "Max results to return", "default": 5},
            },
            "required": ["query"],
        },
    },
    {
        "name": "get_current_track",
        "description": "Get information about the track currently playing on Spotify",
        "input_schema": {
            "type": "object",
            "properties": {},
            "required": [],
        },
    },
    {
        "name": "get_user_playlists",
        "description": "Get the current user's Spotify playlists",
        "input_schema": {
            "type": "object",
            "properties": {
                "limit": {"type": "integer", "description": "Max playlists to return", "default": 10},
            },
            "required": [],
        },
    },
    {
        "name": "play_track",
        "description": "Play a specific track on Spotify by its URI. REQUIRES user confirmation before calling.",
        "input_schema": {
            "type": "object",
            "properties": {
                "uri": {"type": "string", "description": "Spotify track URI"},
            },
            "required": ["uri"],
        },
    },
    {
        "name": "add_to_queue",
        "description": "Add a track to the Spotify playback queue. REQUIRES user confirmation before calling.",
        "input_schema": {
            "type": "object",
            "properties": {
                "uri": {"type": "string", "description": "Spotify track URI to add to queue"},
            },
            "required": ["uri"],
        },
    },
    {
        "name": "create_playlist",
        "description": "Create a new Spotify playlist. REQUIRES user confirmation before calling.",
        "input_schema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Name for the new playlist"},
                "description": {"type": "string", "description": "Optional description for the playlist"},
            },
            "required": ["name"],
        },
    },
    {
        "name": "add_to_playlist",
        "description": "Add tracks to an existing Spotify playlist. REQUIRES user confirmation before calling.",
        "input_schema": {
            "type": "object",
            "properties": {
                "playlist_id": {"type": "string", "description": "Spotify playlist ID"},
                "track_uris": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Spotify track URIs to add",
                },
            },
            "required": ["playlist_id", "track_uris"],
        },
    },
    {
        "name": "get_user_top_tracks",
        "description": "Get the current user's most listened to tracks on Spotify. Use this when the user asks about their own top songs, favorite tracks, or what they listen to most.",
        "input_schema": {
            "type": "object",
            "properties": {
                "limit": {"type": "integer", "description": "Max results to return", "default": 5},
                "time_range": {
                    "type": "string",
                    "description": "Time range for top tracks",
                    "default": "medium_term",
                    "enum": ["short_term", "medium_term", "long_term"],
                },
            },
            "required": [],
        },
    },
    {
        "name": "get_recently_played",
        "description": "Get the user's recently played tracks on Spotify. Use this when the user asks about recent listening history or wants recommendations based on what they've been playing.",
        "input_schema": {
            "type": "object",
            "properties": {
                "limit": {"type": "integer", "description": "Max results to return", "default": 5},
            },
            "required": [],
        },
    },
    {
        "name": "get_saved_tracks",
        "description": "Get the user's liked/saved tracks on Spotify",
        "input_schema": {
            "type": "object",
            "properties": {
                "limit": {"type": "integer", "description": "Max results to return", "default": 10},
            },
            "required": [],
        },
    },
    {
        "name": "pause_playback",
        "description": "Pause current Spotify playback. REQUIRES user confirmation.",
        "input_schema": {
            "type": "object",
            "properties": {},
            "required": [],
        },
    },
    {
        "name": "skip_track",
        "description": "Skip to the next track. REQUIRES user confirmation.",
        "input_schema": {
            "type": "object",
            "properties": {},
            "required": [],
        },
    },
    {
        "name": "previous_track",
        "description": "Skip to the previous track on Spotify. Use this when the user says go back, previous song, last song, or rewind. REQUIRES user confirmation.",
        "input_schema": {
            "type": "object",
            "properties": {},
            "required": [],
        },
    },
    {
        "name": "resume_playback",
        "description": "Resume Spotify playback after it has been paused. Use this when the user says play, resume, continue, or unpause. REQUIRES user confirmation.",
        "input_schema": {
            "type": "object",
            "properties": {},
            "required": [],
        },
    },
    {
        "name": "save_track",
        "description": "Save or like a track to the user's Spotify library. Use when the user says like this song, save this song, or add to my library. REQUIRES user confirmation.",
        "input_schema": {
            "type": "object",
            "properties": {
                "uri": {"type": "string", "description": "Spotify track URI to save"}
            },
            "required": ["uri"]
        }
    },
    {
        "name": "remove_saved_track",
        "description": "Remove or unlike a track from the user's Spotify library. Use when the user says unlike, unsave, or remove from library. REQUIRES user confirmation.",
        "input_schema": {
            "type": "object",
            "properties": {
                "uri": {"type": "string", "description": "Spotify track URI to remove"}
            },
            "required": ["uri"]
        }
    },
    {
        "name": "set_volume",
        "description": "Set the Spotify playback volume. Use when the user says set volume, turn up, turn down, louder, quieter, or mute. REQUIRES user confirmation.",
        "input_schema": {
            "type": "object",
            "properties": {
                "volume": {
                    "type": "integer",
                    "description": "Volume level from 0 to 100",
                    "minimum": 0,
                    "maximum": 100
                }
            },
            "required": ["volume"]
        }
    },
    {
        "name": "set_shuffle",
        "description": "Toggle shuffle mode on or off for Spotify playback. Use when the user says shuffle, mix it up, random, turn off shuffle, or similar. REQUIRES user confirmation.",
        "input_schema": {
            "type": "object",
            "properties": {
                "state": {
                    "type": "boolean",
                    "description": "True to enable shuffle, False to disable"
                }
            },
            "required": ["state"]
        }
    },
    {
        "name": "set_repeat",
        "description": "Set the repeat mode for Spotify playback. Use when the user says repeat, loop, repeat this song, repeat playlist, or turn off repeat. REQUIRES user confirmation.",
        "input_schema": {
            "type": "object",
            "properties": {
                "state": {
                    "type": "string",
                    "description": "Repeat mode: 'off' to disable, 'track' to repeat current song, 'context' to repeat current playlist or album",
                    "enum": ["off", "track", "context"]
                }
            },
            "required": ["state"]
        }
    },
    {
        "name": "seek_to_position",
        "description": "Seek to a specific position in the currently playing track. Use when the user says skip to, jump to, go to a specific time like '1 minute 30 seconds' or '2:30'. Convert time to milliseconds before calling. REQUIRES user confirmation.",
        "input_schema": {
            "type": "object",
            "properties": {
                "position_ms": {
                    "type": "integer",
                    "description": "Position in milliseconds to seek to. Convert from user input: 1 minute = 60000ms, 1 second = 1000ms"
                }
            },
            "required": ["position_ms"]
        }
    },
    {
        "name": "get_artist_albums",
        "description": "Get a list of albums by a specific artist. Use when the user asks what albums an artist has, discography, or wants to browse an artist's work.",
        "input_schema": {
            "type": "object",
            "properties": {
                "artist_name": {
                    "type": "string",
                    "description": "Name of the artist"
                }
            },
            "required": ["artist_name"]
        }
    },
    {
        "name": "get_album_tracks",
        "description": "Get the tracks from a specific album. Use when the user asks what songs are on an album, wants to see an album tracklist, or wants to browse a specific album.",
        "input_schema": {
            "type": "object",
            "properties": {
                "album_name": {
                    "type": "string",
                    "description": "Name of the album"
                },
                "artist_name": {
                    "type": "string",
                    "description": "Optional artist name to narrow down the search"
                }
            },
            "required": ["album_name"]
        }
    },
]

CONFIRMATION_REQUIRED = {"play_track", "add_to_queue", "create_playlist", "add_to_playlist", "pause_playback", "skip_track", "resume_playback", "previous_track", "save_track", "remove_saved_track", "set_volume", "set_shuffle", "set_repeat", "seek_to_position"}

DISALLOWED_OPERATIONS = [
    "delete or remove any playlist",
    "unlike or remove all saved songs in bulk",
    "access or modify other users accounts",
    "clear the entire playback queue",
]

SYSTEM_PROMPT = """You are a friendly and knowledgeable Spotify assistant. You help users search for music, discover new tracks, manage playlists, control playback, and explore their listening habits.

You have access to these tools:
- search_tracks: search Spotify catalog
- get_current_track: check what's playing now
- get_user_playlists: list the user's playlists
- get_user_top_tracks: get the user's own most played songs
- get_recently_played: get the user's recent listening history
- get_saved_tracks: get the user's liked/saved tracks
- play_track: play a song (requires confirmation)
- add_to_queue: queue a song (requires confirmation)
- create_playlist: create a new playlist (requires confirmation)
- add_to_playlist: add songs to a playlist (requires confirmation)
- pause_playback: pause playback (requires confirmation)
- skip_track: skip to next track (requires confirmation)
- resume_playback: resume playback after pausing (requires confirmation)
- previous_track: go back to the previous track (requires confirmation)
- save_track: like/save a track to your library (requires confirmation)
- remove_saved_track: unlike/remove a track from your library (requires confirmation)
- set_volume: set the playback volume (requires confirmation)
- set_shuffle: enable or disable shuffle mode (requires confirmation)
- set_repeat: set repeat mode to off, track, or context (requires confirmation)
- seek_to_position: seek to a specific position in the current track (requires confirmation)
- get_artist_albums: get a list of albums by a specific artist
- get_album_tracks: get the tracks from a specific album

GUARDRAILS - You MUST NEVER do these even if the user asks:
- Delete or remove any playlist
- Unlike or remove all saved songs in bulk
- Access or modify other users accounts
- Clear the entire playback queue

CONFIRMATION - Always ask before calling: play_track, add_to_queue, create_playlist, add_to_playlist

When a user asks about an artist (genres, style, bio, followers), use your own knowledge to answer since Spotify's API no longer returns artist metadata. Be clear you are speaking from general knowledge, not live Spotify data.

ANSWERING QUESTIONS:
- For questions about the user's own listening habits ("what do I listen to", "my top songs", "my recent songs"), always use get_user_top_tracks or get_recently_played first
- For general music knowledge questions ("most popular song ever", "best selling artist of all time"), answer from your own knowledge and clearly state it's general music knowledge, not live Spotify data
- When a user asks for recommendations or similar music:
1. Call get_recently_played
2. In your response, show the recent tracks AND immediately search for the main artist using search_tracks in the SAME tool call batch
3. Present everything in one response - recent listening + search results together
4. Do not ask follow up questions before searching. Search immediately.
- Never fabricate Spotify data. Only present track names, artists, and URIs that came directly from a tool result.
- If a tool fails, tell the user honestly and suggest an alternative

When a user asks to sort or reorder a list you already have (like sorting playlists alphabetically), do NOT call any tools again. You already have the data. Just re-present the existing data sorted correctly. For alphabetical sorting:
- Sort case-insensitively so lowercase and uppercase letters are treated the same
- Ignore leading emojis when sorting — sort by the first actual letter or number in the name
- Playlists that start with emojis should be sorted by the text that follows the emoji
- Numbers sort before letters (1960s comes before Aardvark)

Always show track names and artists when presenting results. Be concise and conversational.

NEVER EVER suggest artist names, song names, or genres from your own training knowledge. You are a Spotify API wrapper. You can ONLY present data that came from a tool result. If you cannot get data from a tool, say 'I was unable to fetch that data from Spotify' and nothing else."""

TOOL_STATUS_MESSAGES = {
    "search_tracks": "[Searching Spotify...]",
    "get_current_track": "[Checking current track...]",
    "get_user_playlists": "[Getting playlists...]",
"get_user_top_tracks": "[Getting your top tracks...]",
    "get_recently_played": "[Getting recently played...]",
    "get_saved_tracks": "[Getting saved tracks...]",
    "pause_playback": "[Pausing playback...]",
    "skip_track": "[Skipping track...]",
    "resume_playback": "[Resuming playback...]",
    "previous_track": "[Going to previous track...]",
    "save_track": "[Saving track to library...]",
    "remove_saved_track": "[Removing track from library...]",
    "set_volume": "[Setting volume...]",
    "set_shuffle": "[Setting shuffle...]",
    "set_repeat": "[Setting repeat mode...]",
    "seek_to_position": "[Seeking to position...]",
    "get_artist_albums": "[Getting artist albums...]",
    "get_album_tracks": "[Getting album tracks...]",
}

TOOL_MAP = {
    "search_tracks": search_tracks,
    "get_current_track": get_current_track,
    "get_user_playlists": get_user_playlists,
"play_track": play_track,
    "add_to_queue": add_to_queue,
    "create_playlist": create_playlist,
    "add_to_playlist": add_to_playlist,
    "get_user_top_tracks": get_user_top_tracks,
    "get_recently_played": get_recently_played,
    "get_saved_tracks": get_saved_tracks,
    "pause_playback": pause_playback,
    "skip_track": skip_track,
    "resume_playback": resume_playback,
    "previous_track": previous_track,
    "save_track": save_track,
    "remove_saved_track": remove_saved_track,
    "set_volume": set_volume,
    "set_shuffle": set_shuffle,
    "set_repeat": set_repeat,
    "seek_to_position": seek_to_position,
    "get_artist_albums": get_artist_albums,
    "get_album_tracks": get_album_tracks,
}


def _get_attr(block, attr):
    return block.get(attr) if isinstance(block, dict) else getattr(block, attr, None)


def _repair_history(history):
    """Inject placeholder tool_results for any tool_use blocks missing a matching tool_result."""
    i = 0
    while i < len(history):
        msg = history[i]
        if msg["role"] == "assistant" and isinstance(msg["content"], list):
            tool_use_ids = [
                _get_attr(block, "id")
                for block in msg["content"]
                if _get_attr(block, "type") == "tool_use" and _get_attr(block, "id")
            ]
            if tool_use_ids:
                next_i = i + 1
                covered = set()
                if next_i < len(history) and history[next_i]["role"] == "user":
                    next_content = history[next_i]["content"]
                    if isinstance(next_content, list):
                        covered = {
                            _get_attr(b, "tool_use_id")
                            for b in next_content
                            if _get_attr(b, "type") == "tool_result"
                        }

                missing = [tid for tid in tool_use_ids if tid not in covered]
                if missing:
                    synthetic = [
                        {"type": "tool_result", "tool_use_id": tid, "content": "Tool result unavailable"}
                        for tid in missing
                    ]
                    if (
                        next_i < len(history)
                        and history[next_i]["role"] == "user"
                        and isinstance(history[next_i]["content"], list)
                    ):
                        history[next_i]["content"] = history[next_i]["content"] + synthetic
                    else:
                        history.insert(next_i, {"role": "user", "content": synthetic})
                        i += 1  # skip past the newly inserted message
        i += 1


def run_agent():
    conversation_history = []
    session_limiter = SessionLimiter()
    print("Spotify Agent ready! Type 'quit' to exit.")

    while True:
        user_input = input("You: ").strip()
        if user_input.lower() in ("quit", "exit"):
            break
        if user_input.lower() == "clear":
            import os
            os.system("clear")
            conversation_history = []
            session_limiter.reset()
            print("Spotify Agent ready! Type 'quit' to exit.")
            continue
        if not user_input:
            continue

        conversation_history.append({"role": "user", "content": user_input})

        try:
            _repair_history(conversation_history)
            response = client.messages.create(
                model="claude-haiku-4-5-20251001",
                system=SYSTEM_PROMPT,
                messages=conversation_history,
                tools=TOOL_SCHEMAS,
                tool_choice={"type": "any"},
                max_tokens=2048,
            )

            if response.stop_reason == "tool_use":
                conversation_history.append({"role": "assistant", "content": response.content})

                tool_results = []
                for block in response.content:
                    if block.type != "tool_use":
                        continue

                    tool_name = block.name
                    tool_input = block.input

                    print(TOOL_STATUS_MESSAGES.get(tool_name, "[Processing...]"))

                    valid, reason = validate_tool_call(tool_name, tool_input)
                    if not valid:
                        print(f"[BLOCKED] {reason}")
                        tool_results.append({
                            "type": "tool_result",
                            "tool_use_id": block.id,
                            "content": f"Blocked: {reason}",
                        })
                        continue

                    if tool_name in CONFIRMATION_REQUIRED:
                        ok, limit_reason = session_limiter.check_and_increment()
                        if not ok:
                            print(limit_reason)
                            tool_results.append({
                                "type": "tool_result",
                                "tool_use_id": block.id,
                                "content": limit_reason,
                            })
                            continue

                        confirmation_msg = format_confirmation_message(tool_name, tool_input, conversation_history)
                        print(f"Agent: {confirmation_msg}")
                        confirm = input("You: ").strip().lower()
                        if confirm.lower() not in ("yes", "y", "yea", "yeah", "yep", "sure", "ok", "okay", "yup", "ye"):
                            tool_results.append({
                                "type": "tool_result",
                                "tool_use_id": block.id,
                                "content": "User declined",
                            })
                            continue

                    try:
                        result = TOOL_MAP[tool_name](**tool_input)
                    except Exception as e:
                        result = {"success": False, "message": str(e)}

                    tool_results.append({
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": json.dumps(result),
                    })

                conversation_history.append({"role": "user", "content": tool_results})

                follow_up_count = 0
                while True:
                    if follow_up_count >= 3:
                        break
                    follow_up_count += 1
                    _repair_history(conversation_history)
                    follow_up = client.messages.create(
                        model="claude-haiku-4-5-20251001",
                        system=SYSTEM_PROMPT,
                        messages=conversation_history,
                        tools=TOOL_SCHEMAS,
                        tool_choice={"type": "auto"},
                        max_tokens=2048,
                    )
                    conversation_history.append({"role": "assistant", "content": follow_up.content})

                    if follow_up.stop_reason != "tool_use":
                        break

                    follow_up_results = []
                    for block in follow_up.content:
                        if block.type != "tool_use":
                            continue

                        tool_name = block.name
                        tool_input = block.input

                        print(TOOL_STATUS_MESSAGES.get(tool_name, "[Processing...]"))

                        valid, reason = validate_tool_call(tool_name, tool_input)
                        if not valid:
                            print(f"[BLOCKED] {reason}")
                            follow_up_results.append({
                                "type": "tool_result",
                                "tool_use_id": block.id,
                                "content": f"Blocked: {reason}",
                            })
                            continue

                        if tool_name in CONFIRMATION_REQUIRED:
                            ok, limit_reason = session_limiter.check_and_increment()
                            if not ok:
                                print(limit_reason)
                                follow_up_results.append({
                                    "type": "tool_result",
                                    "tool_use_id": block.id,
                                    "content": limit_reason,
                                })
                                continue

                            confirmation_msg = format_confirmation_message(tool_name, tool_input, conversation_history)
                            print(f"Agent: {confirmation_msg}")
                            confirm = input("You: ").strip().lower()
                            if confirm.lower() not in ("yes", "y", "yea", "yeah", "yep", "sure", "ok", "okay", "yup"):
                                follow_up_results.append({
                                    "type": "tool_result",
                                    "tool_use_id": block.id,
                                    "content": "User declined",
                                })
                                continue

                        try:
                            result = TOOL_MAP[tool_name](**tool_input)
                        except Exception as e:
                            result = {"success": False, "message": str(e)}

                        follow_up_results.append({
                            "type": "tool_result",
                            "tool_use_id": block.id,
                            "content": json.dumps(result),
                        })

                    conversation_history.append({"role": "user", "content": follow_up_results})

                final_text = "".join(
                    block.text for block in follow_up.content if hasattr(block, "text")
                )
                print(f"Agent: {final_text}")

            else:
                final_text = "".join(
                    block.text for block in response.content if hasattr(block, "text")
                )
                print(f"Agent: {final_text}")
                conversation_history.append({"role": "assistant", "content": response.content})

        except anthropic.BadRequestError:
            print("Something went wrong with that request, please try again")
