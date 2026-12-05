"""Set up NukeAssistant for Claude Code (VS Code extension, desktop app or CLI).

install.bat without arguments opens a window that runs this script. From a terminal:

    install.bat --plugin / --no-plugin # or: <Nuke's python.exe> install.py ...
    install.bat "D:/Apps/Nuke16.0v2"   # use this Nuke (folder, Nuke exe or its python.exe)
    install.bat --no-mcp --plugin      # only the bridge, leave .mcp.json alone
    install.bat --uninstall            # --no-mcp / --no-plugin keep that part

What it does:
1. Writes the "nuke" server into .mcp.json next to this file, using Nuke's own
   python.exe (Nuke 15+, Python 3.10+) and this folder's nuke_mcp_server.py.
   Other servers in .mcp.json are kept.
2. Optionally adds one nuke.pluginAddPath(...) line to ~/.nuke/init.py, so the Nuke
   you open yourself starts the bridge. Not needed if Claude only uses Nukes it
   starts with launch_nuke.
"""

import argparse
import glob
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
MCP_JSON = os.path.join(ROOT, ".mcp.json")
SERVER_SCRIPT = os.path.join(ROOT, "nuke_mcp_server.py")
PLUGIN_DIR = os.path.join(ROOT, "nuke_plugin")
MARKER = "# NukeAssistant MCP bridge"
EXE_NAME = re.compile(r"^Nuke(\d+)\.(\d+)(\.exe)?$", re.IGNORECASE)


def slashes(path):
    drive, rest = os.path.splitdrive(os.path.abspath(path))
    return (drive.upper() + rest).replace("\\", "/")


# --- finding Nuke -----------------------------------------------------------

def _version(path):
    m = re.search(r"Nuke(\d+)\.(\d+)v(\d+)", path)
    return tuple(int(x) for x in m.groups()) if m else (0, 0, 0)


def _python_in(folder):
    for name in ("python.exe", "python3", "python"):
        path = os.path.join(folder, name)
        if os.path.isfile(path):
            return path
    return None


def _nuke_exe_in(folder):
    for name in sorted(os.listdir(folder)):
        if EXE_NAME.match(name) and os.path.isfile(os.path.join(folder, name)):
            return os.path.join(folder, name)
    return None


def _python_ok(python):
    try:
        out = subprocess.run([python, "-c", "import sys; print(sys.version_info[:2] >= (3, 10))"],
                             capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return False
    return out.stdout.strip() == "True"


def _install_folders():
    if sys.platform == "win32":
        pattern = os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "Nuke*")
    elif sys.platform == "darwin":
        pattern = "/Applications/Nuke*/Nuke*.app/Contents/MacOS"
    else:
        pattern = "/usr/local/Nuke*"
    folders = [f for f in glob.glob(pattern) if os.path.isdir(f)]
    return sorted(folders, key=_version, reverse=True)


def find_nuke(hint=None):
    """(nuke_exe or None, python) for the given Nuke, or the newest one with Python 3.10+."""
    if hint:
        hint = os.path.abspath(os.path.expanduser(hint))
        folder = hint if os.path.isdir(hint) else os.path.dirname(hint)
        python = hint if os.path.isfile(hint) and "python" in os.path.basename(hint).lower() \
            else _python_in(folder)
        if not python:
            sys.exit("No python executable in %s: NukeAssistant needs Nuke 15 or newer." % folder)
        if not _python_ok(python):
            sys.exit("%s is older than Python 3.10: NukeAssistant needs Nuke 15 or newer." % python)
        exe = hint if os.path.isfile(hint) and EXE_NAME.match(os.path.basename(hint)) else _nuke_exe_in(folder)
        return exe, python
    for folder in _install_folders():
        python = _python_in(folder)
        if python and _python_ok(python):
            return _nuke_exe_in(folder), python
    sys.exit("Could not find Nuke 15 or newer. Pass its folder: install.bat \"D:/Apps/Nuke16.0v2\"")


# --- .mcp.json --------------------------------------------------------------

def _load_mcp_json():
    if not os.path.exists(MCP_JSON):
        return {}
    with open(MCP_JSON, encoding="utf-8") as fh:
        text = fh.read()
    try:
        return json.loads(text) if text.strip() else {}
    except ValueError as exc:
        sys.exit("%s is not valid JSON (%s). Fix or delete it and run again." % (MCP_JSON, exc))


def _save_mcp_json(data):
    with open(MCP_JSON, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(data, fh, indent=2)
        fh.write("\n")


def write_mcp_json(python, nuke_exe):
    data = _load_mcp_json()
    server = {"type": "stdio", "command": slashes(python), "args": [slashes(SERVER_SCRIPT)]}
    if nuke_exe:
        # launch_nuke then starts the same Nuke whose Python runs the server.
        server["env"] = {"NUKE_EXE": slashes(nuke_exe)}
    data.setdefault("mcpServers", {})["nuke"] = server
    _save_mcp_json(data)
    print("Wrote the \"nuke\" server to %s" % MCP_JSON)
    print("  command: %s" % server["command"])
    print("  args:    %s" % server["args"][0])


def remove_from_mcp_json():
    data = _load_mcp_json()
    if data.get("mcpServers", {}).pop("nuke", None) is not None:
        _save_mcp_json(data)
        print("Removed the \"nuke\" server from %s" % MCP_JSON)


# --- ~/.nuke/init.py --------------------------------------------------------

def _init_py():
    return os.path.join(os.path.expanduser("~"), ".nuke", "init.py")


def _init_lines():
    path = _init_py()
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as fh:
        return [line for line in fh.read().splitlines(True) if MARKER not in line]


def install_plugin():
    path = _init_py()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    body = "".join(_init_lines())
    if body and not body.endswith("\n"):
        body += "\n"
    if "import nuke" not in body:
        body = "import nuke\n" + body
    line = 'nuke.pluginAddPath(r"%s")  %s\n' % (slashes(PLUGIN_DIR), MARKER)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(body + line)
    print("Added the bridge to %s (restart Nuke to load it)" % path)


def uninstall_plugin():
    path = _init_py()
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as fh:
        before = fh.read()
    after = "".join(_init_lines())
    if after != before:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(after)
        print("Removed the bridge from %s" % path)


def _ask_plugin():
    if not sys.stdin or not sys.stdin.isatty():
        return False
    print()
    print("Load the bridge in the Nuke you open yourself, so Claude can work in it?")
    print("(Not needed if Claude only uses Nuke sessions it starts with launch_nuke.)")
    try:
        answer = input("Add it to ~/.nuke/init.py? [Y/n] ").strip().lower()
    except EOFError:
        return False
    return answer in ("", "y", "yes")


def main():
    parser = argparse.ArgumentParser(description="Set up NukeAssistant for Claude Code.")
    parser.add_argument("nuke", nargs="?", help="Nuke folder, Nuke executable or Nuke's python.exe")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--plugin", dest="plugin", action="store_true", default=None,
                       help="also load the bridge in your own Nuke (~/.nuke/init.py)")
    group.add_argument("--no-plugin", dest="plugin", action="store_false", default=None)
    parser.add_argument("--no-mcp", dest="mcp", action="store_false",
                        help="leave .mcp.json alone")
    parser.add_argument("--uninstall", action="store_true",
                        help="remove the server from .mcp.json and the bridge from ~/.nuke/init.py "
                             "(--no-mcp / --no-plugin keep that part)")
    args = parser.parse_args()

    if args.uninstall:
        if args.mcp:
            remove_from_mcp_json()
        if args.plugin is not False:
            uninstall_plugin()
        print("Uninstall done.")
        return

    if args.mcp:
        nuke_exe, python = find_nuke(args.nuke)
        print("Using %s" % (nuke_exe or python))
        write_mcp_json(python, nuke_exe)
    if args.plugin if args.plugin is not None else _ask_plugin():
        install_plugin()
    print()
    print("Done. Open this folder in Claude Code and approve the \"nuke\" server")
    print("(already open: run /mcp, or reload the VS Code window).")


if __name__ == "__main__":
    main()
