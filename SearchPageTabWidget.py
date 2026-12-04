# -*- coding: utf-8 -*-
"""
Copyright (C) 2011 Oliver Tengler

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

import os
import sys
from typing import List, Optional, cast
from PySide6.QtCore import Qt, Signal, Slot, QTimer
from PySide6.QtGui import QKeySequence, QAction
from PySide6.QtWidgets import QApplication, QWidget, QHBoxLayout, QLabel, QToolTip, QPushButton
from widgets.LeaveLastTabWidget import LeaveLastTabWidget
from widgets.AnimatedProgressWidget import AnimatedProgressWidget
from tools import FileTools
from dialogs import StackTraceMessageBox
from dialogs.UserHintDialog import ButtonType,hintWouldBeShown,showUserHint
from dialogs.SettingsDialog import SettingsDialog
from SearchPage import NewSearchRequest, SearchPage
import AppConfig
from fulltextindex import IndexConfiguration
from tools.QHelper import createQAction
import UpdateIndex

userHintInitialSetup= """
<p align='justify'>There are no search locations defined so far. </p>
<p align='justify'>Would you like to open the settings dialog and create a first search location now?</p>
"""

userHintDarkTheme="""
<p align='justify'>There is a dark theme available now. It can be selected from the options dialog.</p>
<p align='justify'>Would you like to give it a try?</p>
"""

userHintAiSearch = """
<p align='justify'>CodeBeagle now supports agentic AI search! 🎉</p>
<p align='justify'>You can connect AI agents such as PI, Claude Code, ChatGPT, Cursor and more
to search code directly through CodeBeagle's REST API.</p>
<p align='justify'>Would you like to open the <b>Agentic AI search</b> settings page to configure the connection?</p>
"""

class SearchPageTabWidget (LeaveLastTabWidget):
    configChanged = Signal(list)
    requestWindowTitleChange = Signal(str)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        self.buttonSettings: QPushButton
        self.buttonUpdate: QPushButton
        self.indexOfUpdateButton:int
        self.buttonHelp: QPushButton
        self.buttonAbout: QPushButton
        self.labelUpdate: Optional[AnimatedProgressWidget]

        super().__init__(parent)

        self.setNewTabButtonText(self.tr("New search"))
        self.setPrototypeForNewTab(SearchPage, self.tr("Search"))
        self.addNewTab()

        # Add new tab (QKeySequence.AddTab is the same as Qt.CTRL + Qt.Key_T)
        self.actionNewTab = createQAction(self, shortcut=QKeySequence.StandardKey.AddTab, triggered = self.addNewTab)
        self.addAction(self.actionNewTab)
        # Close current tab
        self.actionRemoveCurrentTab = createQAction(self, shortcut=QKeySequence(Qt.KeyboardModifier.ControlModifier | Qt.Key.Key_W), triggered= self.removeCurrentTab)
        self.addAction(self.actionRemoveCurrentTab)

        # Open settings
        self.actionOpenSettings = createQAction(self, shortcut=QKeySequence(Qt.KeyboardModifier.ControlModifier | Qt.Key.Key_S), triggered= self.openSettings)
        self.addAction(self.actionOpenSettings)

        self.actionTab1 = createQAction(self, shortcut=QKeySequence(Qt.KeyboardModifier.AltModifier | Qt.Key.Key_1), triggered= self.activateTab1)
        self.addAction(self.actionTab1)
        self.actionTab2 = createQAction(self, shortcut=QKeySequence(Qt.KeyboardModifier.AltModifier | Qt.Key.Key_2), triggered= self.activateTab2)
        self.addAction(self.actionTab2)
        self.actionTab3 = createQAction(self, shortcut=QKeySequence(Qt.KeyboardModifier.AltModifier | Qt.Key.Key_3), triggered= self.activateTab3)
        self.addAction(self.actionTab3)
        self.actionTab4 = createQAction(self, shortcut=QKeySequence(Qt.KeyboardModifier.AltModifier | Qt.Key.Key_4), triggered= self.activateTab4)
        self.addAction(self.actionTab4)
        self.actionTab5 = createQAction(self, shortcut=QKeySequence(Qt.KeyboardModifier.AltModifier | Qt.Key.Key_5), triggered= self.activateTab5)
        self.addAction(self.actionTab5)
        self.actionTab6 = createQAction(self, shortcut=QKeySequence(Qt.KeyboardModifier.AltModifier | Qt.Key.Key_6), triggered= self.activateTab6)
        self.addAction(self.actionTab6)

        self.indexUpdateTimer: Optional[QTimer] = None
        self.indexTriggerPath = os.path.join (AppConfig.userDataPath (),  "TriggerUpdate")

        self.handleUncleanShutdown()

        # A list of index names which are currently disabled because the update is running
        self.disabledIndexes: List[str] = []
        # If the index update is still running this will start the timer which watches for it to finish
        self.__watchForIndexUpdate()

        # Wait a little for the main window to display, then ask user for initial setup
        QTimer.singleShot (500,  self.initialSetup)

    def handleUncleanShutdown(self) -> None:
        """
        If UpdateIndex.exe crashes or is terminated by the user some files are
        left behind which cause CodeBeagle to think that there is an update index running.
        Clean this up.
        """
        UpdateIndex.handleUncleanShutdown(self.indexTriggerPath, removeTriggerFiles = True)

    @Slot()
    def activateTab1(self) -> None:
        self.setCurrentIndex(0)
    @Slot()
    def activateTab2(self) -> None:
        self.setCurrentIndex(1)
    @Slot()
    def activateTab3(self) -> None:
        self.setCurrentIndex(2)
    @Slot()
    def activateTab4(self) -> None:
        self.setCurrentIndex(3)
    @Slot()
    def activateTab5(self) -> None:
        self.setCurrentIndex(4)
    @Slot()
    def activateTab6(self) -> None:
        self.setCurrentIndex(5)

    # Register a button in the corner widget to open the settings dialog. This function is called by the base class.
    def addWidgetsToCornerWidget (self,  hbox: QHBoxLayout) -> None:
        super ().addWidgetsToCornerWidget(hbox)
        self.buttonSettings = self.addButtonToCornerWidget (hbox,  self.tr("Settings"),  "Settings.png",  self.openSettings)
        self.buttonUpdate = self.addButtonToCornerWidget (hbox,  self.tr("Update index"),  "Update.png",  self.updateIndex)
        self.indexOfUpdateButton = hbox.count()-1
        self.buttonHelp = self.addButtonToCornerWidget (hbox,  self.tr("Help"),  "Help.png",  self.openHelp)
        self.buttonAbout = self.addButtonToCornerWidget (hbox,  self.tr("About"),  "CodeBeagle.png",  self.openAbout)
        self.labelUpdate = None

    # The settings allow to configure search locations.
    @Slot()
    def openSettings(self, createInitialLocation: bool=False, locationToAdd: Optional[IndexConfiguration.IndexConfiguration] = None,
                     showAgentTab: bool = False) -> None:
        try:
            config = AppConfig.userConfig()
            globalConfig = AppConfig.globalConfig()
        except:
            self.userConfigFailedToLoadMessage()
        else:
            try:
                searchLocations = IndexConfiguration.readConfig(config)
                globalSearchLocations = IndexConfiguration.readConfig(globalConfig)
                settingsDlg = SettingsDialog(self, searchLocations,  globalSearchLocations, config)
                settingsDlg.updateChangedIndexes.connect(self.triggerIndexUpdate)

                if createInitialLocation:
                    settingsDlg.addLocation()
                if locationToAdd:
                    settingsDlg.addExistingLocation(locationToAdd)
                if showAgentTab:
                    settingsDlg.showAgentTab()
                if settingsDlg.exec():
                    # Refresh config
                    AppConfig.refreshConfig()
                    searchLocations = IndexConfiguration.readConfig(AppConfig.appConfig())
                    self.configChanged.emit(searchLocations)
                    # If the API server runs inside CodeBeagle it must pick up
                    # the new configuration as well. An external server
                    # (CodeBeagleAgentServer) needs a restart instead.
                    from ai_agent.AgentState import agentServer, externalServerRunning
                    if not externalServerRunning():
                        server = agentServer()
                        if server:
                            server.provider.refreshConfig()
            except:
                StackTraceMessageBox.show(self,
                                      self.tr("Error in settings dialog"),
                                      self.tr("""Please report the stack trace"""))

    @Slot(str)
    def addSearchLocationFromPath (self, directory: str) -> None:
        """This is called when a directory is dropped on the application. This is a shortcut to create a search location."""
        ext = FileTools.getMostCommonExtensionInDirectory (directory)
        location = IndexConfiguration.IndexConfiguration(self.tr("Search") + " '" + directory + "'", ext,  directory, "", "", IndexConfiguration.IndexMode.NoIndexWanted)

        self.openSettings (locationToAdd=location)

    @Slot()
    def updateIndex(self) -> None:
        try:
            config = AppConfig.userConfig()
        except:
            self.userConfigFailedToLoadMessage()
        else:
            searchLocations = IndexConfiguration.readConfig(config)
            displayNames = [conf.displayName() for conf in searchLocations if conf.generatesIndex()]
            from dialogs.CheckableItemsDialog import CheckableItemsDialog
            updateDialog = CheckableItemsDialog(self.tr("Choose indexes to update"),  True, self)
            for name in displayNames:
                updateDialog.addItem(name)
            updateDialog.checkAll(True)
            if updateDialog.exec():
                # The items returned are touples: (index,value)
                updateDisplayNames = [name for i, name in updateDialog.checkedItems()]
                self.triggerIndexUpdate (updateDisplayNames)

    @Slot()
    def openHelp(self) -> None:
        from dialogs.HelpViewerDialog import HelpViewerDialog
        helpDialog = HelpViewerDialog(self)
        helpDialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        helpDialog.showFile("help.html")
        helpDialog.show()

    @Slot()
    def openAbout(self) -> None:
        self.__showAbout(None)

    def showAboutForUpdate(self, version: str) -> None:
        """Open the About dialog with a known newer version (shown as an update)."""
        self.__showAbout(version)

    def __showAbout(self, version: Optional[str]) -> None:
        from dialogs.AboutDialog import AboutDialog
        aboutDialog = AboutDialog(self, version)
        aboutDialog.exec()
        if aboutDialog.updateStarted:
            # The update was started. Terminate CodeBeagle so the installer can
            # replace the files (the main window skips its close prompts then).
            QApplication.closeAllWindows()
            QApplication.quit()

    @Slot(list)
    def triggerIndexUpdate (self,  updateDisplayNames: List[str]) -> None:
        try:
            self.__triggerIndexUpdate (updateDisplayNames)
        except:
            self.failedToUpdateIndexesMessage()

    def __triggerIndexUpdate (self,  updateDisplayNames: List[str]) -> None:
        r"""
        Check which indexes should be updated and trigger an asynchronous update
        This works by putting an file with the name of the index config group into %APPDATA%\CodeBeagle\IndexUpdate.
        It is picked up by UpdateIndex.py which has a special mode for this task.
        """
        if not os.path.isdir(self.indexTriggerPath):
            os.makedirs(self.indexTriggerPath)
        for name in updateDisplayNames:
            open(os.path.join(self.indexTriggerPath, FileTools.removeInvalidFileChars(name)), "w").close()

        # Now start UpdateIndex.py as a subprocess. If we are running as "CodeBeagle.exe" then start "UpdateIndex.exe" instead
        import subprocess
        runningInInterpreter = os.path.basename(sys.executable).lower().startswith("python")
        args = ["--jobmode",  self.indexTriggerPath, "--config",  AppConfig.userConfigFileName()]
        if runningInInterpreter:
            subprocess.Popen ([sys.executable, "UpdateIndex.py"] + args)
        else:
            if sys.platform == "win32":
                si = subprocess.STARTUPINFO()
                si.dwFlags = subprocess.STARTF_USESHOWWINDOW
                si.wShowWindow = subprocess.SW_HIDE
                updateIndex = os.path.join(os.path.dirname(sys.executable), "UpdateIndex.exe")
                subprocess.Popen ([updateIndex] + args,  startupinfo=si)
            else:
                updateIndex = os.path.join(os.path.dirname(sys.executable), "UpdateIndex")
                subprocess.Popen ([updateIndex] + args)

        self.__watchForIndexUpdate()

    def __watchForIndexUpdate(self) -> None:
        """Check regularily if the update finished."""
        running = self.__indexUpdateRunning()
        self.__maintainRunningIndexUpdates(running)
        if running:
            self.__showIndexUpdateInProgress(True)
            if not self.indexUpdateTimer:
                self.indexUpdateTimer = QTimer(self)
                self.indexUpdateTimer.timeout.connect(self.__checkIndexUpdateProgress)
            self.indexUpdateTimer.start(2000)

    def __checkIndexUpdateProgress (self) -> None:
        running = self.__indexUpdateRunning()
        self.__maintainRunningIndexUpdates(running)
        if not running and self.indexUpdateTimer:
            self.indexUpdateTimer.stop()
            self.__showIndexUpdateInProgress(False)
            self.__informAboutIndexUpdate("Index update finshed")

    def __indexUpdateRunning (self) -> List[str]:
        try:
            files = os.listdir(self.indexTriggerPath)
            return files
        except:
            return []

    def __maintainRunningIndexUpdates(self,  running: List[str]) -> None:
        """Informs all search pages which search locations are currently not available."""
        if len(running) != len(self.disabledIndexes):
            self.disabledIndexes = running
            searchLocations = IndexConfiguration.readConfig(AppConfig.appConfig())
            availableLocations = []
            for location in searchLocations:
                if not FileTools.removeInvalidFileChars(location.displayName()) in self.disabledIndexes:
                    availableLocations.append (location)
            self.configChanged.emit(availableLocations)
        else:
            self.disabledIndexes = running

    def __informAboutIndexUpdate(self,  text: str) -> None:
        if labelUpdate := self.labelUpdate:
            if parent := labelUpdate.parent():
                if isinstance(parent, QWidget):
                    pos = parent.mapToGlobal(self.labelUpdate.pos())
                    pos.setX(pos.x())
                    QToolTip.showText (pos, text,  self)

    def __addAnimatedUpdateLabel (self,  hbox: QHBoxLayout,  text: str) -> AnimatedProgressWidget:
        widget = AnimatedProgressWidget (self, text)
        widget.hide()
        hbox.insertWidget(self.indexOfUpdateButton,  widget)
        return widget

    def __showIndexUpdateInProgress (self, bInProgress: bool) -> None:
        if not self.labelUpdate:
            self.labelUpdate = self.__addAnimatedUpdateLabel (self.cornerWidgetLayout(),  self.tr("Update running..."))
        if bInProgress:
            self.buttonUpdate.hide()
            self.labelUpdate.show()
            self.buttonSettings.setEnabled(False)
            self.labelUpdate.start()
        else:
            self.labelUpdate.stop()
            self.buttonUpdate.show()
            self.labelUpdate.hide()
            self.buttonSettings.setEnabled(True)

    def newTabAdded(self, prevTabWidget: Optional[QWidget], newTabWidget: QWidget) -> None:
        """
        This is called by the base class when a new tab is added. We use this to connect the request for a new search
        to open up in a new tab.
        """
        newTab = cast(SearchPage, newTabWidget)
        newTab.newSearchRequested.connect (self.searchInNewTab)
        newTab.searchFinished.connect (self.changeTabName)
        newTab.documentShown.connect (self.requestWindowTitleChange)
        self.requestWindowTitleChange.emit("")
        newTab.ui.sourceViewer.directoryDropped.connect(self.addSearchLocationFromPath)
        self.configChanged.connect (newTab.reloadConfig)
        # Initially reload the config to pass the current search locations to the search page
        newTab.reloadConfig(IndexConfiguration.readConfig(AppConfig.appConfig()))

        # Copy search location from previous search page
        if prevTabWidget:
            prevTab = cast(SearchPage, prevTabWidget)
            newTab.setCurrentSearchLocation(prevTab.currentConfigName)

    @Slot(NewSearchRequest)
    def searchInNewTab (self, newSearchRequest: NewSearchRequest) -> None:
        widget = self.addNewTab ()
        if widget:
            searchPage = cast(SearchPage, widget)
            searchPage.setCurrentSearchLocation(newSearchRequest.searchLocationName)
            searchPage.setSearchParams(newSearchRequest.strFolderFilter, newSearchRequest.strExtensionFilter,
                                       newSearchRequest.bCaseSensitive, newSearchRequest.bExcludeComments)
            searchPage.searchForText(newSearchRequest.text)

    @Slot(QWidget, str)
    def changeTabName (self,  searchPage: SearchPage,  text: str) -> None:
        index = self.indexOf(searchPage)
        if -1 != index:
            if text:
                self.setTabText(index, text)
            else:
                self.setTabText(index, self.tr("Search"))

    @Slot()
    def initialSetup(self) -> None:
        if hintWouldBeShown("noLocations"):
            locations = IndexConfiguration.readConfig(AppConfig.appConfig())
            if not locations:
                text = self.tr(userHintInitialSetup)
                res = showUserHint (self, "noLocations",  self.tr("Initial setup"), text,  ButtonType.Yes,  True,  ButtonType.No)
                if res == ButtonType.Yes:
                    self.openSettings(createInitialLocation=True)
        if not AppConfig.appConfig().agent.enabled:
            self.__showAiSearchHint()
        if AppConfig.appConfig().theme != AppConfig.darkTheme:
            text = self.tr(userHintDarkTheme)
            if showUserHint (self, "darkTheme",  self.tr("Dark theme"), text,  ButtonType.Yes, True, ButtonType.No) == ButtonType.Yes:
                AppConfig.appConfig().theme = AppConfig.darkTheme
                AppConfig.saveUserConfig(AppConfig.appConfig())
                self.__restartCodeBeagle()
                sys.exit(0)

    def __showAiSearchHint(self) -> None:
        """Notifies new users that agentic AI search is supported."""
        result = showUserHint(self, "aiSearch", self.tr("Agentic AI search is now supported"), userHintAiSearch,
                              ButtonType.Yes, True, ButtonType.No, False, bShowHintAgain=True)
        if result == ButtonType.Yes:
            self.openSettings(showAgentTab=True)

    def __restartCodeBeagle(self) -> None:
        import subprocess
        runningInInterpreter = os.path.basename(sys.executable).lower().startswith("python")
        if runningInInterpreter:
            subprocess.Popen ([sys.executable, "CodeBeagle.pyw"])
        else:
            if sys.platform == "win32":
                si = subprocess.STARTUPINFO()
                si.dwFlags = subprocess.STARTF_USESHOWWINDOW
                si.wShowWindow = subprocess.SW_HIDE
                codeBeagle = os.path.join(os.path.dirname(sys.executable), "CodeBeagle.exe")
                subprocess.Popen ([codeBeagle], startupinfo=si)
            else:
                codeBeagle = os.path.join(os.path.dirname(sys.executable), "CodeBeagle")
                subprocess.Popen ([codeBeagle])

    def userConfigFailedToLoadMessage(self) -> None:
        StackTraceMessageBox.show(self,
                                  self.tr("Failed to load user config"),
                                  self.tr("The user config file could not be loaded from the user profile"))

    def failedToUpdateIndexesMessage(self) -> None:
        StackTraceMessageBox.show(self,
                                  self.tr("Error during index update"),
                                  self.tr("The update process failed to update the desired indexes"))