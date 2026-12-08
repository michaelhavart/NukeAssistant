import pytest


@pytest.fixture(autouse=True)
def _fresh_nuke_connection():
    """Each test runs its own event loop (asyncio.run): don't reuse a connection bound to
    a previous test's closed loop (the real server has a single loop for its lifetime)."""
    from nuke_mcp import server
    from nuke_mcp.connection import NukeConnection

    server._state["conn"] = NukeConnection()
    yield
