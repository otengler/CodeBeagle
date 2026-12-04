# -*- coding: utf-8 -*-
"""
Copyright (C) 2012 Oliver Tengler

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
from PySide6.QtWidgets import QDialog, QApplication, QWidget, QMessageBox
from PySide6 import QtCore
import AppConfig
from typing import Optional
from .Ui_AboutDialog import Ui_AboutDialog
from UpdateCheck import UpdateCheck
from MsiUpdate import isMsiInstall, downloadMsi, launchInstaller, DownloadCancelled
from tools.AsynchronousTask import execute
from tools.ExceptionTools import exceptionAsString

class AboutDialog(QDialog):
    def __init__(self, parent: Optional[QWidget], knownVersion: Optional[str] = None) -> None:
        super().__init__(parent)
        # True once an update was started and the application should terminate.
        self.updateStarted = False
        self.__newerVersion: Optional[str] = None
        self.updateCheck: Optional[UpdateCheck] = None
        self.ui = Ui_AboutDialog()
        self.ui.setupUi(self)  # type: ignore[no-untyped-call]
        self.ui.frameUpdate.hide()
        self.ui.updateNowButton.clicked.connect(self.__updateNow)
        version = sys.version_info
        pythonAndQt = " (Python %u.%u.%u, Qt %s)" % (version.major, version.minor, version.micro, QtCore.qVersion())
        self.ui.labelVersion.setText(self.tr("Version") + " " + AppConfig.appVersion + pythonAndQt)
        self.ui.labelGitHub.setText(self.ui.labelGitHub.text().replace("{linkColor}", self.__linkColor()))
        self.setProperty("shadeBackground", True) # fill background with gradient as defined in style sheet
        if knownVersion:
            self.__newerVersionFound(knownVersion)
        self.__checkForUpdate()

    @staticmethod
    def __linkColor() -> str:
        return "#8888FF" if AppConfig.appConfig().theme == AppConfig.darkTheme else "#2222FF"

    def __checkForUpdate(self) -> None:
        self.updateCheck = UpdateCheck(self)
        self.updateCheck.newerVersionFound.connect(self.__newerVersionFound)
        self.updateCheck.checkForUpdates(forceCheck=True)

    def done(self, result: int) -> None:
        # Stop the update check thread before the dialog goes away (covers accept,
        # reject and the window close button).
        if self.updateCheck:
            self.updateCheck.shutdownUpdateCheck()
        super().done(result)

    def __newerVersionFound(self, version: str) -> None:
        self.__newerVersion = version
        self.ui.labelUpdateAvailable.setText(self.tr("Update to version %s available") % version)
        self.ui.labelReleaseLink.setText(
            self.ui.labelReleaseLink.text().replace("{linkColor}", self.__linkColor()))
        # Only an MSI installation can download and install the update itself.
        self.ui.updateNowButton.setVisible(isMsiInstall())
        self.ui.frameUpdate.show()

    def __updateNow(self) -> None:
        logging.info("Update: 'Update now' clicked (version=%s)", self.__newerVersion)
        if not self.__newerVersion:
            logging.warning("Update: no newer version known, ignoring")
            return
        msiPath: Optional[str] = None
        try:
            msiPath = execute(self, downloadMsi, self.__newerVersion, bEnableCancel=True, hasProgress=True)
        except DownloadCancelled:
            logging.info("Update: download cancelled by the user")
            return
        except Exception:
            logging.error("Update: failed to download: " + exceptionAsString())
        if not msiPath:
            logging.error("Update: no MSI available for version %s", self.__newerVersion)
            QMessageBox.warning(self, self.tr("Update failed"),
                                self.tr("The update could not be downloaded. "
                                        "Please visit the download page."))
            return
        logging.info("Update: MSI ready at %s, starting installer", msiPath)
        try:
            launchInstaller(msiPath)
        except Exception:
            logging.error("Update: failed to start the installer: " + exceptionAsString())
            QMessageBox.warning(self, self.tr("Update failed"),
                                self.tr("The update installer could not be started."))
            return
        logging.info("Update: installer started, closing CodeBeagle")
        # The application must terminate so the installer can replace the files.
        # The close is handled by the caller of exec().
        self.updateStarted = True
        self.accept()

def main() -> None:
    app = QApplication(sys.argv)
    wnd = AboutDialog(None)
    wnd.show()
    sys.exit(app.exec())

if __name__ == "__main__":
    main()
