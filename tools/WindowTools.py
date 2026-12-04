# -*- coding: utf-8 -*-
"""
Copyright (C) 2026 Oliver Tengler

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.

This program is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
GNU General Public License for more details.

You should have received a copy of the GNU General Public License
along with this program.  If not, see <http://www.gnu.org/licenses/>.
"""

import sys
import logging
from PySide6.QtWidgets import QWidget
from tools.ExceptionTools import exceptionAsString

def bringWindowToForeground(wnd: QWidget) -> None:
    """
    Bring a window to the front even though another process owns the foreground.
    Windows does not let a process that was started in the background (e.g. by the
    installer) take the foreground on its own, so attach to the foreground thread
    to bypass the foreground lock.
    """
    try:
        wnd.raise_()
        wnd.activateWindow()
        if sys.platform != "win32":
            return
        import ctypes
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        hwnd = int(wnd.winId())
        user32.ShowWindow(hwnd, 9) # SW_RESTORE
        foreground = user32.GetForegroundWindow()
        foregroundThread = user32.GetWindowThreadProcessId(foreground, None)
        currentThread = kernel32.GetCurrentThreadId()
        if foregroundThread and foregroundThread != currentThread:
            user32.AttachThreadInput(foregroundThread, currentThread, True)
            user32.SetForegroundWindow(hwnd)
            user32.AttachThreadInput(foregroundThread, currentThread, False)
        else:
            user32.SetForegroundWindow(hwnd)
        user32.BringWindowToTop(hwnd)
    except Exception:
        logging.error("Failed to bring the window to the foreground: " + exceptionAsString())
