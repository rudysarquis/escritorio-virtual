# What this fork changes

This is a modified version of [My Virtual Office](https://github.com/eliautobot/my-virtual-office) by eliautobot, based on
0.21.0 and under the same license, AGPL-3.0-or-later. Everything not listed here works as in the original, and the other
documents in this folder describe it. If you offer a modified version to others over a network, the license asks you to
offer them its source code as well.

| Change | Where |
|---|---|
| [No demo limits](#no-demo-limits) | `app/license.py`, `app/setup.html` |
| [Each Claude Code desk sees only its own project](#each-claude-code-desk-sees-only-its-own-project) | `app/server.py` |
| [Old chats open with their messages](#old-chats-open-with-their-messages) | `app/server.py` |
| [Open any chat by its ID](#open-any-chat-by-its-id) | chat window, `app/office_chat_bridge.py` |
| [Open a chat in the terminal](#open-a-chat-in-the-terminal) | chat window, `app/server.py` |
| [The date on the desk bubble](#the-date-on-the-desk-bubble) | `app/game.js` |
| [A lo-fi soundtrack](#a-lo-fi-soundtrack) | `app/office-score.js`, `app/office-score/`, `tools/office-score/` |

The new buttons and messages are translated in the 11 language packs.

## No demo limits

The original shows at most three agents, and locks some features, until a license key is entered. This fork has no
license key: every feature is on and there is no limit on agents. The first setup step is a welcome page that names the
original project and links to the source code. The original author sells keys for the official version; to support the
project, see [myvirtualoffice.ai](https://myvirtualoffice.ai/).

## Each Claude Code desk sees only its own project

This concerns the Claude Code provider that runs the `claude` command (**Claude Code (Legacy CLI)** in Agent Providers).

Before, every desk listed, followed, resumed and could delete the sessions of all the projects on the computer, and
followed the newest one, so a chat of one project could appear at the desk of another. Now a desk works only with the
sessions started in its own folder. A desk left on another project's chat lets it go by itself. Only **Main** still sees
every session.

### One office, one desk for each project

Each folder directly inside `VO_CLAUDE_CODE_WORKSPACE_ROOT` is a desk. A link works too, so projects can stay where they are:

```bash
mkdir -p ~/office
ln -s ~/projects/my-shop ~/office/my-shop      # adds a desk named "my-shop"
rm ~/office/my-shop                            # removes the desk; the project is not touched
```

```bash
VO_CLAUDE_CODE_ENABLED=true
VO_CLAUDE_CODE_WORKSPACE_ROOT=$HOME/office
VO_CLAUDE_CODE_PERMISSION_MODE=default        # the desks ask before they change anything
VO_CLAUDE_CODE_INCLUDE_MAIN=0                 # only your projects, without the Main desk
VO_CLAUDE_CODE_INCLUDE_NATIVE_AGENTS=0
VO_HTTP_BIND_HOST=127.0.0.1                   # this computer only
```

## Old chats open with their messages

- A Claude Code chat started in a terminal or an editor used to open empty, because the office read only its own copy. It
  now reads Claude Code's own transcript when it has no copy, or when the chat went on elsewhere since. **Load older**
  goes back to the first message.
- Transcripts also hold undated copies of what was sent to the model (`api-request-blob`), context that Claude Code adds
  by itself and its summaries of long chats. These are no longer shown as messages.
- A chat that went on outside the office moves up the list.

What is read from a transcript is its text. The steps and tools of those turns are not shown.

## Open any chat by its ID

- **Open by ID**, in the chat window's sidebar, takes a session ID or a pasted resume command, such as
  `claude --resume <id>` or `codex resume <id>`.
- **Copy ID** is in the **⋯** menu of each chat, for every provider that has one.
- If a Claude Code chat belongs to another desk, the office says which one and offers to open it there.

Claude Code and Codex look up the exact ID. The other providers find a chat only if it is in the list they return (200 to
500 chats). Only Claude Code was tested with a real account.

## Open a chat in the terminal

**Open in the terminal**, in the **⋯** menu of a Claude Code chat, continues that chat in a terminal window, in the
project's folder. It is off by default and needs an office running directly on a Linux desktop, not in Docker:

| Setting | Meaning |
|---|---|
| `VO_TERMINAL_ENABLED=1` | Shows the option. It needs `gnome-terminal` or `x-terminal-emulator`, and `DISPLAY` or `WAYLAND_DISPLAY` in the office's environment |

- The window opens on the computer the office runs on, even when you use the office from another device.
- Only the office's owner can use it, and not while the chat is still working.
- It starts your own `claude` command with your own permissions. The office's permission mode does not apply there.
- Avoid using one chat in both places at the same time: the answers can get mixed.

## The date on the desk bubble

The bubble over a desk shows when its chat was last used, before its name: `18/12 21:56 · Current chat`. It follows the
office's language, and shows the year when it is not this year.

## A lo-fi soundtrack

The 18 piano tracks are replaced by 18 lo-fi loops, still three for each part of the day, one of them with quiet rain. The music is
synthesized by a script in this repository. The rain is a CC0 recording. The track list, the credits and how to make the
tracks again are in [Office sound and music](OFFICE-SOUND.md#soundtrack).

## Tests

```bash
python -m pytest tests/test_no_demo_limits.py tests/test_claude_sessions_per_project.py
node tests/test_open_chat_by_id.mjs
node tests/office-score/transport.cjs app/office-score.js
python3 tools/office-score/verify_audio.py
```
