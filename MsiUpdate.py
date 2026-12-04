# -*- coding: utf-8 -*-
"""
Copyright (C) 2024 Oliver Tengler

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

# Windows only: downloading and installing a newer MSI version. This is a no-op
# on other platforms. The MSI (see build-scripts/CodeBeagle.wxs) writes the
# installation directory to the registry so that a running CodeBeagle can detect
# whether it was installed by the MSI or whether it is a portable copy.

import os
import sys
import shutil
import threading
import logging
import subprocess
import unittest
from typing import Optional, Callable, Any
from urllib.request import urlopen
from urllib.error import HTTPError
from tools import FileTools

# Registry key written by the MSI (see build-scripts/CodeBeagle.wxs).
MSI_REGISTRY_KEY = r"SOFTWARE\OTE\CodeBeagle"

# OLE compound file signature, every MSI starts with it.
MSI_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"

RELEASE_DOWNLOAD_URL = "https://github.com/otengler/CodeBeagle/releases/download/v%(version)s/CodeBeagle.Windows.%(version)s.msi"
RELEASE_PAGE_URL = "https://github.com/otengler/CodeBeagle/releases/latest"

# Test hook: when this environment variable points to a directory, the MSI is not
# downloaded from GitHub but copied from that directory. The file must be named
# "CodeBeagle.Windows.<version>.msi". Used to exercise the update offline.
LOCAL_UPDATE_DIR_ENV = "CODEBEAGLE_MSI_UPDATE_DIR"

class DownloadCancelled(Exception):
    """Raised when the user cancelled the download."""

# Set once an installation has been started. The main window checks this in its
# closeEvent so it terminates without showing the close prompts.
_updateInProgress = False

def isUpdating() -> bool:
    """True while an MSI update is being installed."""
    return _updateInProgress

def _normalizePath(path: str) -> str:
    return os.path.normcase(os.path.normpath(path))

def msiInstallDir() -> Optional[str]:
    """Return the directory the MSI installed CodeBeagle into or None."""
    if sys.platform != "win32":
        return None
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, MSI_REGISTRY_KEY, 0,
                            winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as key:
            value, _ = winreg.QueryValueEx(key, "InstallDir")
    except OSError as e:
        logging.info("Update: no MSI registry value HKLM\\%s\\InstallDir (%s)", MSI_REGISTRY_KEY, e)
        return None
    logging.info("Update: MSI registry InstallDir = %r", value)
    return str(value)

def isMsiInstall() -> bool:
    """True if the running CodeBeagle is the copy installed by the MSI."""
    installDir = msiInstallDir()
    appDir = FileTools.getAppDir()
    if not installDir:
        logging.info("Update: isMsiInstall=False (no install directory), appDir=%r", appDir)
        return False
    result = _normalizePath(installDir) == _normalizePath(appDir)
    logging.info("Update: isMsiInstall=%s (installDir=%r, appDir=%r)", result, installDir, appDir)
    return result

def msiDownloadUrl(version: str) -> str:
    return RELEASE_DOWNLOAD_URL % {"version": version}

def updateTempDir() -> str:
    """Directory used to stage the downloaded MSI and the install helper script."""
    base = FileTools.getTempPath() or FileTools.getAppDataPath("CodeBeagle")
    return os.path.join(base, "CodeBeagle-Update")

def cleanUpdateDir() -> None:
    """
    Remove leftovers from a previous update attempt (stale MSIs, the helper script
    and its logs) so an update always starts from a clean directory.
    """
    targetDir = updateTempDir()
    if not os.path.isdir(targetDir):
        return
    for name in os.listdir(targetDir):
        path = os.path.join(targetDir, name)
        try:
            if os.path.isdir(path):
                shutil.rmtree(path)
            else:
                os.remove(path)
            logging.info("Update: removed leftover %s", path)
        except OSError as e:
            logging.warning("Update: could not remove leftover %s (%s)", path, e)

def _openUrl(url: str) -> Any:
    if sys.platform != "win32":
        # MAC and Linux: use the certificates provided by the certifi package
        import ssl, certifi
        return urlopen(url, context=ssl.create_default_context(cafile=certifi.where()))
    # Under Windows Python seems to use the certificate store
    return urlopen(url)

def downloadMsi(version: str, reportProgress: Optional[Callable[[int], None]] = None,
                cancelEvent: Optional[threading.Event] = None) -> Optional[str]:
    """
    Download the MSI of the given version from the GitHub release to a temporary
    directory. Returns the path of the downloaded file, or None if the asset does
    not exist on GitHub (HTTP 404). Raises DownloadCancelled when cancelled and
    other exceptions on network errors.
    """
    targetDir = updateTempDir()
    os.makedirs(targetDir, exist_ok=True)
    # Drop any MSI/helper/log left over from an earlier update attempt.
    cleanUpdateDir()
    target = os.path.join(targetDir, "CodeBeagle.Windows.%s.msi" % version)
    logging.info("Update: downloadMsi(version=%s) target=%r %s=%r", version, target,
                 LOCAL_UPDATE_DIR_ENV, os.environ.get(LOCAL_UPDATE_DIR_ENV, ""))

    localDir = os.environ.get(LOCAL_UPDATE_DIR_ENV, "")
    if localDir:
        source = os.path.join(localDir, "CodeBeagle.Windows.%s.msi" % version)
        if not os.path.isfile(source):
            logging.warning("Update: %s points to '%s' but %s does not exist",
                            LOCAL_UPDATE_DIR_ENV, localDir, source)
            return None
        logging.info("Update: using local update source %s", source)
        shutil.copyfile(source, target)
        logging.info("Update: copied %s (%u bytes)", target, os.path.getsize(target))
        if reportProgress:
            reportProgress(100)
        return target

    url = msiDownloadUrl(version)
    logging.info("Update: downloading %s", url)
    try:
        response = _openUrl(url)
    except HTTPError as e:
        if e.code == 404:
            logging.warning("Update: no MSI for version %s found at %s", version, url)
            return None
        logging.error("Update: download of %s failed with HTTP %s", url, e.code)
        raise
    except Exception:
        logging.error("Update: download of %s failed", url)
        raise
    logging.info("Update: HTTP %s, Content-Length=%s", getattr(response, "status", "?"),
                 response.headers.get("Content-Length"))

    with response:
        total = int(response.headers.get("Content-Length") or 0)
        first = response.read(len(MSI_MAGIC))
        if first != MSI_MAGIC:
            logging.error("Update: the file downloaded from %s is not an MSI", url)
            return None
        downloaded = len(first)
        with open(target, "wb") as output:
            output.write(first)
            while True:
                if cancelEvent is not None and cancelEvent.is_set():
                    output.close()
                    _removeQuietly(target)
                    raise DownloadCancelled()
                chunk = response.read(64 * 1024)
                if not chunk:
                    break
                output.write(chunk)
                downloaded += len(chunk)
                if total and reportProgress:
                    reportProgress(min(99, downloaded * 100 // total))
    if reportProgress:
        reportProgress(100)
    logging.info("Update: downloaded %s (%u bytes)", target, os.path.getsize(target))
    return target

def _removeQuietly(name: str) -> None:
    try:
        os.remove(name)
    except OSError:
        pass

def _powershellLiteral(value: str) -> str:
    """Escape a string for a single quoted PowerShell literal."""
    return value.replace("'", "''")

def installerScript(msiPath: str, exePath: str) -> str:
    """
    PowerShell helper that waits for this process to exit, installs the MSI and
    restarts CodeBeagle. The app is restarted even when the installation fails (the
    MSI rolls back) or the UAC prompt is cancelled, so the user is not left without
    a running application.
    """
    logDir = os.path.dirname(msiPath)
    logPath = os.path.join(logDir, "install-update.log")
    msiLogPath = os.path.join(logDir, "install-update-msi.log")
    return (
        "$ErrorActionPreference = 'Continue'\n"
        "$targetPid = %u\n"
        "$msi = '%s'\n"
        "$exe = '%s'\n"
        "$log = '%s'\n"
        "$msiLog = '%s'\n"
        "function Write-Log($message) { \"$(Get-Date -Format o) $message\" | Out-File -Append -Encoding utf8 -FilePath $log }\n"
        "Write-Log \"helper started, targetPid=$targetPid\"\n"
        "Write-Log \"msi=$msi exe=$exe\"\n"
        "# Wait for CodeBeagle to exit, but give up after one minute so the\n"
        "# installation still runs if the process refuses to terminate.\n"
        "$deadline = (Get-Date).AddMinutes(1)\n"
        "while ((Get-Date) -lt $deadline -and (Get-Process -Id $targetPid -ErrorAction SilentlyContinue)) {\n"
        "    Start-Sleep -Milliseconds 500\n"
        "}\n"
        "if (Get-Process -Id $targetPid -ErrorAction SilentlyContinue) {\n"
        "    Write-Log 'CodeBeagle still running after the timeout, continuing anyway'\n"
        "} else {\n"
        "    Write-Log 'CodeBeagle has terminated'\n"
        "}\n"
        "# Continuing even if CodeBeagle is still running is intentional: the install\n"
        "# must not hang forever and the Windows Installer Restart Manager closes the\n"
        "# remaining process when needed.\n"
        "try {\n"
        "    $msiArgs = '/i \"{0}\" /passive /norestart /l*v \"{1}\"' -f $msi, $msiLog\n"
        "    Write-Log \"starting msiexec $msiArgs\"\n"
        "    $process = Start-Process -FilePath 'msiexec.exe' -ArgumentList $msiArgs -Verb RunAs -Wait -PassThru\n"
        "    Write-Log \"msiexec finished, exit code $($process.ExitCode)\"\n"
        "} catch {\n"
        "    Write-Log \"msiexec failed: $_\"\n"
        "} finally {\n"
        "    if (Test-Path -LiteralPath $exe) {\n"
        "        Write-Log 'restarting CodeBeagle'\n"
        "        Start-Process -FilePath $exe\n"
        "    } else {\n"
        "        Write-Log \"cannot restart, executable not found: $exe\"\n"
        "    }\n"
        "}\n"
        "Remove-Item -LiteralPath $MyInvocation.MyCommand.Path -Force -ErrorAction SilentlyContinue\n"
    ) % (os.getpid(), _powershellLiteral(msiPath), _powershellLiteral(exePath),
         _powershellLiteral(logPath), _powershellLiteral(msiLogPath))

def launchInstaller(msiPath: str) -> None:
    """
    Start the MSI installation and return immediately. A small helper script waits
    until this process has terminated so that the running CodeBeagle.exe does not
    block the file replacement, then runs msiexec. The caller is responsible for
    terminating the application right after this call.
    """
    global _updateInProgress
    if sys.platform != "win32":
        raise RuntimeError("Installing an MSI is only supported on Windows")

    script = os.path.join(updateTempDir(), "install-update.ps1")
    # The MSI installs CodeBeagle.exe into the application directory. For a source
    # run this file does not exist and the helper simply skips the restart.
    exePath = os.path.join(FileTools.getAppDir(), "CodeBeagle.exe")
    scriptContent = installerScript(msiPath, exePath)
    with open(script, "w", encoding="utf-8") as output:
        output.write(scriptContent)
    logging.info("Update: installer helper %s:\n%s", script, scriptContent)

    creationFlags = 0
    if sys.platform == "win32":
        # Only CREATE_NO_WINDOW. Adding DETACHED_PROCESS makes powershell.exe exit
        # immediately without running the script (it then has no console/handles).
        creationFlags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    process = subprocess.Popen(["powershell", "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden",
                                "-ExecutionPolicy", "Bypass", "-File", script],
                               creationflags=creationFlags, close_fds=True)
    _updateInProgress = True
    logging.info("Update: started installer helper pid=%u for %s", process.pid, msiPath)
    logging.info("Update: helper log %s, msiexec log %s",
                 os.path.join(updateTempDir(), "install-update.log"),
                 os.path.join(updateTempDir(), "install-update-msi.log"))

class TestMsiUpdate(unittest.TestCase):
    def testDownloadUrl(self) -> None:
        self.assertEqual(
            msiDownloadUrl("1.4.4"),
            "https://github.com/otengler/CodeBeagle/releases/download/v1.4.4/CodeBeagle.Windows.1.4.4.msi")

    def testPowerShellLiteral(self) -> None:
        self.assertEqual(_powershellLiteral("plain"), "plain")
        self.assertEqual(_powershellLiteral("o'brien"), "o''brien")

    def testCleanUpdateDir(self) -> None:
        import tempfile
        from unittest import mock
        with tempfile.TemporaryDirectory() as tmp:
            open(os.path.join(tmp, "CodeBeagle.Windows.1.4.3.msi"), "w").close()
            open(os.path.join(tmp, "install-update.ps1"), "w").close()
            os.makedirs(os.path.join(tmp, "sub"))
            with mock.patch.object(sys.modules[__name__], "updateTempDir", return_value=tmp):
                cleanUpdateDir()
            self.assertEqual([], os.listdir(tmp))

    def testInstallerScript(self) -> None:
        script = installerScript("C:\\Temp\\o'brien\\update.msi", "C:\\Program Files\\CodeBeagle\\CodeBeagle.exe")
        self.assertIn("$targetPid = %u" % os.getpid(), script)
        self.assertIn("$msi = 'C:\\Temp\\o''brien\\update.msi'", script)
        self.assertIn("$exe = 'C:\\Program Files\\CodeBeagle\\CodeBeagle.exe'", script)
        self.assertIn("Get-Process -Id $targetPid", script)
        self.assertIn("$deadline = (Get-Date).AddMinutes(1)", script)
        self.assertIn("msiexec.exe", script)
        self.assertIn("Start-Process -FilePath $exe", script)

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print("isMsiInstall:", isMsiInstall())
    print("installDir:", msiInstallDir())
    if len(sys.argv) > 1:
        print("url:", msiDownloadUrl(sys.argv[1]))
        print("path:", downloadMsi(sys.argv[1], lambda p: print("  %u%%" % p)))
