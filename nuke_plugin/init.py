# NukeAssistant plugin path entry point.
#
# Add this folder to NUKE_PATH, or in ~/.nuke/init.py:
#     nuke.pluginAddPath(r"C:/git/nuke/NukeAssistant/nuke_plugin")
#
# The bridge itself is started from menu.py (interactive sessions) or by
# start_headless.py (terminal sessions: nuke -t start_headless.py).
#
# Registered here, before Nuke looks for the untitled script's autosave at
# startup: the filters that keep "Restore autosave?" questions from blocking
# sessions started by NukeAssistant (see nuke_mcp_bridge/autosave.py).

try:
    from nuke_mcp_bridge import autosave as _nukeassistant_autosave

    _nukeassistant_autosave.install()
except Exception as _exc:  # never break Nuke startup
    import nuke

    nuke.tprint("[NukeAssistant] could not register the autosave filters: %s" % _exc)
