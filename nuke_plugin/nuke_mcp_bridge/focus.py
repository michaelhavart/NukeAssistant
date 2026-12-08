"""Keep bridge commands from pulling Nuke to the front of the desktop.

When the artist works in another application, nothing a command does should bring
Nuke forward. Nuke activates itself in several places (the modal "Progress" dialog
of nuke.execute, nuke.connectViewer, opening a script, ...), and Windows lets it once
the user has been idle for a while (ForegroundLockTimeout, ~200 s by default) - which
is typically the case at the end of a long AI task.

While a command runs, and for a short grace period after it, if Nuke was not the
active application when the command started:
  * Qt windows that open (progress dialogs, nuke.message, ...) are asked to show
    without activating; progress dialogs are also kept off screen;
  * on Windows, the foreground is locked (LockSetForegroundWindow), so Nuke's
    activations are refused outright; Windows drops the lock itself when the user
    clicks or presses Alt;
  * should Nuke get the foreground anyway, a hook on foreground changes hands it
    straight back to the window the user was in, and puts Nuke's main window back
    where it was in the window stack (minimized again if it was).

The artist switching to Nuke themselves - clicking a Nuke window or its taskbar
button, or Alt+Tab / Win key - stops the guard; typing elsewhere doesn't.
When the artist is working in Nuke, nothing is changed.
"""

import contextlib
import os
import sys
import threading
import time

import nuke

_PROP = "_q_showWithoutActivating"  # read by Qt's platform plugins when showing a window
_filter = {"obj": None}
GRACE = 2.0  # seconds to keep guarding after a command: Nuke activates some windows late

history = []  # recent focus decisions, for troubleshooting (focus.history)


def _note(message):
    history.append("%s %s" % (time.strftime("%H:%M:%S"), message))
    del history[:-30]


def qt():
    try:
        from PySide2 import QtCore, QtGui, QtWidgets  # Nuke 11-15
    except ImportError:
        from PySide6 import QtCore, QtGui, QtWidgets  # Nuke 16+
    return QtCore, QtGui, QtWidgets


def nuke_is_foreground():
    """True when a Nuke window is the active, front-most application window."""
    if sys.platform == "win32":
        try:
            import ctypes

            user32 = ctypes.windll.user32
            hwnd = user32.GetForegroundWindow()
            pid = ctypes.c_ulong()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            return pid.value == os.getpid()
        except Exception:
            pass
    _, _, QtWidgets = qt()
    return QtWidgets.QApplication.activeWindow() is not None


# --- Qt: windows that open during a command ---------------------------------

def _make_filter():
    QtCore, _, QtWidgets = qt()
    Qt = QtCore.Qt

    class _QuietWindows(QtCore.QObject):
        def __init__(self):
            QtCore.QObject.__init__(self)
            self.touched = []  # (widget, attribute)

        def _set(self, widget, attr):
            if not widget.testAttribute(attr):
                widget.setAttribute(attr, True)
                self.touched.append((widget, attr))

        def eventFilter(self, obj, event):
            # The Show event is sent before Qt makes the native window visible, and the
            # attributes and the QWindow property are read at that point.
            if event.type() != QtCore.QEvent.Show or not isinstance(obj, QtWidgets.QWidget):
                return False
            try:
                if not obj.isWindow():
                    return False
                # Never activate: a window shown off screen is still activated otherwise.
                self._set(obj, Qt.WA_ShowWithoutActivating)
                handle = obj.windowHandle()
                if handle is not None:
                    handle.setProperty(_PROP, True)
                if obj.findChildren(QtWidgets.QProgressBar):
                    self._set(obj, Qt.WA_DontShowOnScreen)
                # Other windows (e.g. a nuke.message) still appear, so nothing can wait
                # on a prompt nobody sees.
            except RuntimeError:  # widget already deleted on the C++ side
                pass
            return False

        def restore(self):
            for widget, attr in reversed(self.touched):
                try:
                    if attr == Qt.WA_DontShowOnScreen and widget.isVisible():
                        widget.hide()  # still "shown" off screen; hide before restoring
                    widget.setAttribute(attr, False)
                    if attr == Qt.WA_ShowWithoutActivating:
                        handle = widget.windowHandle()
                        if handle is not None:
                            handle.setProperty(_PROP, False)
                except RuntimeError:
                    pass
            del self.touched[:]

    return _QuietWindows()


# --- Windows: hand the foreground back ---------------------------------------

class _WinKeeper(object):
    """Watches foreground changes (SetWinEventHook) on its own thread while guarding.

    Nuke owns the foreground at the moment it steals it, so it may give it back with
    SetForegroundWindow; doing so from the hook callback keeps the switch to about a
    frame instead of a visible pop.
    """

    EVENT_SYSTEM_FOREGROUND = 0x0003
    USER_SWITCH_S = 0.6  # a click on Nuke / the taskbar or Alt/Win this recent = the user's choice
    TICK_MS = 10

    def __init__(self):
        import ctypes
        from ctypes import wintypes

        self.ctypes = ctypes
        self.wintypes = wintypes
        u = self.user32 = ctypes.windll.user32
        u.GetForegroundWindow.restype = wintypes.HWND
        u.SetForegroundWindow.argtypes = [wintypes.HWND]
        u.IsWindow.argtypes = [wintypes.HWND]
        u.IsIconic.argtypes = [wintypes.HWND]
        u.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
        u.GetWindow.restype = wintypes.HWND
        u.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
        u.GetAncestor.restype = wintypes.HWND
        u.WindowFromPoint.argtypes = [wintypes.POINT]
        u.WindowFromPoint.restype = wintypes.HWND
        u.GetShellWindow.restype = wintypes.HWND
        u.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
        u.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
                                   ctypes.c_int, ctypes.c_int, wintypes.UINT]
        u.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
        u.GetAsyncKeyState.restype = ctypes.c_short
        u.LockSetForegroundWindow.argtypes = [wintypes.UINT]
        self._proc_type = ctypes.WINFUNCTYPE(None, wintypes.HANDLE, wintypes.DWORD, wintypes.HWND,
                                             wintypes.LONG, wintypes.LONG, wintypes.DWORD, wintypes.DWORD)
        self._proc = self._proc_type(self._on_event)  # keep a reference for the hook's lifetime
        u.SetWinEventHook.argtypes = [wintypes.UINT, wintypes.UINT, wintypes.HMODULE, self._proc_type,
                                      wintypes.DWORD, wintypes.DWORD, wintypes.UINT]
        u.SetWinEventHook.restype = wintypes.HANDLE
        u.UnhookWinEvent.argtypes = [wintypes.HANDLE]

        self.pid = os.getpid()
        self.lock = threading.Lock()
        self.thread = None
        self.running = 0  # commands in progress
        self.deadline = 0.0
        self.previous = None  # the window to give the foreground back to
        self.main = None  # Nuke's main window, and where it was in the window stack
        self.above = None
        self.was_iconic = False
        self.click_t = -1.0
        self.click_ours = False
        self.alt_t = -1.0
        self.buttons_down = False
        self.locked = False

    # -- helpers --
    def _lock(self):
        # LockSetForegroundWindow stops programs - Nuke included - from taking the
        # foreground, so Nuke's own activations are refused instead of undone. Windows
        # allows it under the same conditions as stealing the foreground, and drops it
        # by itself as soon as the user clicks or presses Alt.
        self.locked = bool(self.user32.LockSetForegroundWindow(1))  # LSFW_LOCK
        if self.locked:
            _note("locked the foreground")

    def _unlock(self):
        if self.locked:
            self.locked = False
            self.user32.LockSetForegroundWindow(2)  # LSFW_UNLOCK
            _note("released the foreground lock")

    def _pid_of(self, hwnd):
        pid = self.wintypes.DWORD()
        self.user32.GetWindowThreadProcessId(hwnd, self.ctypes.byref(pid))
        return pid.value

    def _down(self, vk):
        return bool(self.user32.GetAsyncKeyState(vk) & 0x8000)

    def _poll_input(self):
        now = time.time()
        if any(self._down(vk) for vk in (0x12, 0x5B, 0x5C)):  # Alt, left/right Win
            self.alt_t = now
        down = any(self._down(vk) for vk in (0x01, 0x02, 0x04))  # mouse buttons
        if down and not self.buttons_down:
            pt = self.wintypes.POINT()
            self.user32.GetCursorPos(self.ctypes.byref(pt))
            root = self.user32.GetAncestor(self.user32.WindowFromPoint(pt), 2)  # GA_ROOT
            owner = self._pid_of(root) if root else 0
            shell = self.user32.GetShellWindow()
            self.click_t = now
            self.click_ours = owner == self.pid or (shell and owner == self._pid_of(shell))
        self.buttons_down = down

    def _user_switched(self):
        self._poll_input()
        now = time.time()
        return (self.click_ours and now - self.click_t < self.USER_SWITCH_S) or now - self.alt_t < self.USER_SWITCH_S

    # -- guarding --
    def begin(self, main_hwnd):
        with self.lock:
            self.running += 1
            self.deadline = float("inf")
            if self.thread is not None and self.thread.is_alive():
                return
            fg = self.user32.GetForegroundWindow()
            self.previous = fg if fg and self._pid_of(fg) != self.pid else None
            self.main = main_hwnd
            self.above = self.user32.GetWindow(main_hwnd, 3) if main_hwnd else None  # GW_HWNDPREV
            self.was_iconic = bool(main_hwnd and self.user32.IsIconic(main_hwnd))
            self._lock()
            self.thread =threading.Thread(target=self._run, name="NukeAssistantFocus")
            self.thread.daemon = True
            self.thread.start()

    def end(self):
        with self.lock:
            self.running = max(0, self.running - 1)
            if not self.running:
                self.deadline = time.time() + GRACE

    def guarding(self):
        return self.thread is not None and self.thread.is_alive()

    def stop(self):
        with self.lock:
            self.deadline = 0.0
            self._unlock()  # now, not when the thread notices: the caller may raise Nuke next

    def _run(self):
        u = self.user32
        hook = u.SetWinEventHook(self.EVENT_SYSTEM_FOREGROUND, self.EVENT_SYSTEM_FOREGROUND, None,
                                 self._proc, 0, 0, 0)  # WINEVENT_OUTOFCONTEXT: called on this thread
        msg = self.wintypes.MSG()
        try:
            while time.time() < self.deadline:
                u.MsgWaitForMultipleObjects(0, None, False, self.TICK_MS, 0x04FF)  # QS_ALLINPUT
                while u.PeekMessageW(self.ctypes.byref(msg), None, 0, 0, 1):  # PM_REMOVE
                    u.TranslateMessage(self.ctypes.byref(msg))
                    u.DispatchMessageW(self.ctypes.byref(msg))
                self._poll_input()
                self._check()  # in case the hook missed a switch
        except Exception as exc:
            _note("focus watcher stopped: %s" % exc)
        finally:
            with self.lock:
                self._unlock()
            if hook:
                u.UnhookWinEvent(hook)

    def _on_event(self, hook, event, hwnd, id_object, id_child, thread, ms):
        try:
            self._check()
        except Exception:
            pass

    def _check(self):
        if time.time() >= self.deadline:
            return
        fg = self.user32.GetForegroundWindow()
        if not fg:
            return
        if self._pid_of(fg) != self.pid:
            self.previous = fg  # the user may have moved on to another application
            return
        if self._user_switched():
            _note("left Nuke in front: the user switched to it")
            self.deadline = 0.0
            self._unlock()
            return
        if not (self.previous and self.user32.IsWindow(self.previous)):
            return
        ok = self.user32.SetForegroundWindow(self.previous)
        if self.main and self.user32.IsWindow(self.main):
            if self.was_iconic and not self.user32.IsIconic(self.main):
                self.user32.ShowWindow(self.main, 7)  # SW_SHOWMINNOACTIVE
            elif self.above and self.user32.IsWindow(self.above):
                # back under the window that was above it: SWP_NOSIZE|NOMOVE|NOACTIVATE
                self.user32.SetWindowPos(self.main, self.above, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)
        _note("gave the foreground back (%s)" % ("ok" if ok else "refused"))


_keeper = {"obj": None}
_active = {"app": None}


def _win_keeper():
    if sys.platform != "win32":
        return None
    if _keeper["obj"] is None:
        try:
            _keeper["obj"] = _WinKeeper()
        except Exception as exc:
            _note("no foreground watcher: %s" % exc)
            return None
    return _keeper["obj"]


def _main_hwnd(app):
    try:
        for w in app.topLevelWidgets():
            if w.inherits("QMainWindow") and w.isVisible():
                return int(w.winId())
    except Exception:
        pass
    return None


def allow_foreground():
    """Let the running command bring Nuke to the front on purpose (e.g. capture_screen)."""
    keeper = _keeper["obj"]
    if keeper is not None:
        keeper.stop()
    app = _active["app"]
    if app is not None and _filter["obj"] is not None:
        app.removeEventFilter(_filter["obj"])


@contextlib.contextmanager
def no_focus_steal():
    """Context manager for the GUI main thread; a no-op while the artist works in Nuke."""
    app = None
    if nuke.GUI:
        try:
            app = qt()[2].QApplication.instance()
        except Exception:
            app = None
    keeper = _win_keeper() if app is not None else None
    # Nuke in front during the grace period of an earlier command is a steal being undone.
    if app is None or (nuke_is_foreground() and not (keeper and keeper.guarding())):
        yield
        return
    if keeper is not None:
        try:
            keeper.begin(_main_hwnd(app))
        except Exception as exc:
            _note("foreground watcher failed: %s" % exc)
            keeper = None
    if _filter["obj"] is None:
        _filter["obj"] = _make_filter()
    flt = _filter["obj"]
    app.installEventFilter(flt)
    _active["app"] = app
    try:
        yield
    finally:
        try:
            app.processEvents()  # let pending window activations happen while still guarded
        except Exception:
            pass
        _active["app"] = None
        app.removeEventFilter(flt)
        flt.restore()
        if keeper is not None:
            keeper.end()
