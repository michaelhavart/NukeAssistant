"""Keep Nuke's "Restore autosave?" questions from blocking NukeAssistant.

Nuke asks with a modal dialog when it starts and finds the untitled script's
autosave, and when a script is opened whose autosave is newer. The question
stops a session started by launch_nuke until someone clicks, and makes an
open_script call hang. Nuke's autosave restore filter can answer No silently
(returning None skips the autosave without deleting it); returning the filename
still asks, so restoring stays a manual choice.

- Sessions started by NukeAssistant (NUKE_MCP_LAUNCHED=1, set by the MCP server's
  launcher) always skip autosaves. Their own untitled autosave goes to a separate
  file, so they never overwrite or delete the one an artist's crashed Nuke left.
- Other sessions keep Nuke's behaviour, except inside ``skipping_autosave()``,
  which open_script uses.
"""

import contextlib
import os

import nuke

LAUNCHED = os.environ.get("NUKE_MCP_LAUNCHED") == "1"
_UNTITLED = ".autosave"  # default AutoSaveName for an unnamed script: <NUKE_TEMP_DIR>/.autosave
_OWN_PREFIX = ".nukeassistant"

_skip_depth = 0
_skipped = []


def _restore_filter(filename):
    if filename and (LAUNCHED or _skip_depth):
        _skipped.append(filename)
        nuke.tprint("[NukeAssistant] not restoring autosave %s" % filename)
        return None
    return filename


def _own_untitled(filename):
    """In launched sessions, move the untitled autosave out of the artist's way."""
    if LAUNCHED and filename and os.path.basename(filename).startswith(_UNTITLED):
        head, tail = os.path.split(filename)
        return os.path.join(head, _OWN_PREFIX + tail).replace("\\", "/")
    return filename


@contextlib.contextmanager
def skipping_autosave():
    """Within the block, scripts open without looking at their autosave.

    Yields the list of autosave files that were skipped.
    """
    global _skip_depth
    start = len(_skipped)
    found = []
    _skip_depth += 1
    try:
        yield found
    finally:
        _skip_depth -= 1
        found.extend(_skipped[start:])


def install():
    """Register the filters once per session."""
    if getattr(nuke, "_nukeassistant_autosave_filters", False):
        return
    nuke._nukeassistant_autosave_filters = True
    nuke.addAutoSaveRestoreFilter(_restore_filter)
    nuke.addAutoSaveFilter(_own_untitled)
    nuke.addAutoSaveDeleteFilter(_own_untitled)
