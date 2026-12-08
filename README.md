# NukeAssistant — MCP server for Foundry Nuke

Lets an AI assistant (Claude Code, Claude Desktop or any MCP client) drive Nuke:
build and edit node graphs, set knobs, keyframes and expressions, build Groups/gizmos,
render previews it can look at, render Write nodes, and run Python/TCL.

```
MCP client ──stdio──▶ nuke_mcp_server.py (src/nuke_mcp, runs on Nuke's own Python)
                          │  newline-delimited JSON over TCP 127.0.0.1:54321
                          ▼
              Nuke ─ nuke_mcp_bridge (nuke_plugin/)
                     runs every command on Nuke's main thread
```

Nothing to install: both sides use only the Python standard library, and the MCP
server runs on the `python.exe` that ships with Nuke 15+.

Tested with Nuke 15.1v3 (Python 3.10, PySide2) in GUI and terminal (`-t`) mode.
The bridge also targets PySide6 for Nuke 16.

## Setup (VS Code / Claude Code)

1. **Double-click [install.bat](install.bat).** A small window opens. Pick your Nuke
   (15 or newer: the installs in `C:\Program Files` are listed, **Browse...** for others),
   tick what to set up, and click **Install**. Each option shows what's set now.
   - **Claude Code** writes the `nuke` server into [.mcp.json](.mcp.json) with that
     Nuke's `python.exe` and this folder's paths (other servers in `.mcp.json` are kept).
   - **Load the bridge in the Nuke you open yourself** adds one `nuke.pluginAddPath(...)`
     line to `~/.nuke/init.py`. After restarting Nuke the bridge starts automatically and
     a **NukeAssistant** menu appears (Start / Stop / Status; `NUKE_MCP_AUTOSTART=0`
     turns autostart off). Untick it if Claude should only use Nuke sessions it starts
     itself with `launch_nuke`, which loads the bridge on its own.

   **Uninstall** removes the ticked parts again. Run it again after moving this folder
   or installing a newer Nuke.

   Without the window (scripts, macOS/Linux via `install.py` with Nuke's Python):
   ```
   install.bat --plugin | --no-plugin    # newest Nuke 15+ in Program Files
   install.bat "D:\Apps\Nuke16.0v2"      # a Nuke somewhere else (folder, exe or python.exe)
   install.bat --uninstall               # --no-mcp / --no-plugin keep that part
   ```
2. **Open this folder in Claude Code** (VS Code extension, desktop app or CLI) and
   approve the `nuke` server when asked. If it's already open, run `/mcp` or reload
   the window.

Other MCP clients (e.g. Claude Desktop) use the same `command`, `args` and `env` as
the `nuke` entry in `.mcp.json`.

## Tools (57)

| Area | Tools |
|---|---|
| Session | `get_session_info`, `list_nuke_sessions`, `connect_to_nuke`, `launch_nuke`, `shutdown_headless_nuke`, `undo`, `redo` |
| Script | `new_script`, `open_script`, `import_script`, `save_script`, `set_project_settings`, `set_current_frame`, `list_formats` |
| Nodes | `list_nodes`, `get_node_info`, `create_node`, `create_nodes` (whole trees, one undo step), `delete_nodes`, `rename_node`, `duplicate_nodes`, `set_node_positions`, `select_nodes`, `get_selected_nodes` |
| Knobs | `set_knobs` (values, expressions, keys; single node or batch), `get_knobs`, `set_expression`, `set_keyframes`, `get_animation`, `clear_animation`, `add_knob`, `remove_knob`, `describe_node` (knob schema incl. enum options) |
| Graph | `connect_nodes`, `disconnect_inputs`, `insert_node`, `get_node_tree`, `find_errors`, `layout_nodes`, `create_backdrop`, `create_group`, `collapse_to_group`, `expand_group`, `paste_nk`, `export_nk` |
| Images | `render_preview` (returns the image), `render`, `sample_pixel`, `get_image_info`, `list_sequences`, `import_footage` |
| Code | `execute_python`, `execute_tcl` |
| Discovery / UI | `list_node_classes`, `view_node`, `zoom_to_nodes`, `capture_screen` |

Design notes:

- Every state-changing call is one named undo step (`NukeAssistant: <command>`), so an artist can Ctrl+Z it.
- Knob dumps show only non-default knobs unless asked, to keep responses small.
- `render_preview` uses temporary Reformat/Write nodes that are kept out of undo and the
modified flag.
- `capture_screen` reads screen pixels (Nuke's Viewer/DAG are OpenGL), so it refuses
unless Nuke is the foreground window — it can never capture other applications.
- Tools don't pull Nuke to the front, and the app you're working in keeps focus. While a
tool runs with Nuke in the background (and for 2 s after, for Nuke's delayed UI
updates), the bridge locks the foreground (`LockSetForegroundWindow`), so Nuke's own
activations (render progress, `view_node`, opening a script) are refused. The app in
front can still switch between its own windows, and Windows drops the lock as soon as
you click or press Alt. If Nuke gets in front anyway, the bridge hands the foreground
straight back and restores Nuke's place in the window stack. Clicking Nuke or its
taskbar button, or Alt+Tab, counts as switching to Nuke yourself; typing elsewhere
doesn't. When you're working in Nuke, nothing changes. `focus.history` in Nuke's
Script Editor lists the bridge's recent focus decisions.
- `collapse_to_group` uses its own implementation everywhere: Nuke's `collapseToGroup`
is GUI-only and can open a modal "Group Output" question. `expand_group` has a
terminal-mode implementation.
- `launch_nuke` starts Nuke with a hidden console, so Frame Server workers don't open console windows.
- "Restore autosave?" questions never block Claude. Sessions started by `launch_nuke` skip
autosaves at startup and keep their own untitled autosave in a separate file
(`.nukeassistant.autosave`), so the crash recovery of your own Nuke is never overwritten.
`open_script` skips a newer autosave in any session and names it in its result (the file
is kept). Your own Nuke still asks at startup as usual.

## Configuration

| Variable | Where | Default | Purpose |
|---|---|---|---|
| `NUKE_MCP_PORT` | both | `54321` | Base port; Nuke uses the next free one up to +9 when several sessions run |
| `NUKE_MCP_HOST` | both | `127.0.0.1` | Bind/connect address |
| `NUKE_MCP_TOKEN` | both | – | Shared secret required on every request when set |
| `NUKE_MCP_AUTOSTART` | Nuke | `1` | Start the bridge when the GUI starts |
| `NUKE_EXE` | server | auto-detected | Nuke executable for `launch_nuke` |
| `NUKE_MCP_PLUGIN_DIR` | server | `./nuke_plugin` | Plugin folder injected by `launch_nuke` |

**Security:** the bridge executes arbitrary Python inside Nuke for anything that can
reach its port. It binds to localhost only; set `NUKE_MCP_TOKEN` on shared machines.

## Headless use

```
Nuke15.1.exe -t nuke_plugin/start_headless.py [script.nk]
```

Serves until `shutdown_headless_nuke` (or Ctrl+C). Needs a render or interactive licence.

## Tests (development only)

The tests need [uv](https://docs.astral.sh/uv/), which installs pytest and the
official MCP SDK (used as an independent client to check the server).

```
uv run pytest                                            # offline: stdio MCP + protocol
$env:NUKE_MCP_E2E=1;     uv run pytest tests/test_e2e_headless.py   # real Nuke, terminal mode
$env:NUKE_MCP_E2E_GUI=1; uv run pytest tests/test_e2e_gui.py        # opens a Nuke window
```

## Layout

```
nuke_plugin/                 # goes on NUKE_PATH
  init.py, menu.py           # menu + autostart
  start_headless.py          # nuke -t entry point
  nuke_mcp_bridge/
    server.py                # socket server + main-thread executors
    registry.py, utils.py    # command registry, knob/node helpers
    commands/                # session, script, nodes, knobs, graph, render, code, catalog, ui
install.bat, install.py      # writes .mcp.json, optionally ~/.nuke/init.py
nuke_mcp_server.py           # MCP server entry point (what .mcp.json runs)
src/nuke_mcp/
  server.py                  # the 57 tools
  mcp_lite.py                # minimal stdio MCP implementation (tools only, stdlib)
  connection.py, launcher.py # bridge client, Nuke launcher
tests/
```
