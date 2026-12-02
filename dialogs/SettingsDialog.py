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

from typing import Any, Dict, List, Set, Optional, cast
import json, os, sys
from PySide6.QtCore import Qt, QRect, QSize, Signal, Slot, QModelIndex, QPersistentModelIndex, QObject
from PySide6.QtGui import QFont, QPixmap, QStandardItemModel, QStandardItem, QPainter
from PySide6.QtWidgets import QApplication, QStyledItemDelegate, QStyleOptionViewItem, QStyle, QDialog, QMessageBox, QWidget, QCheckBox, QListView
from fulltextindex.IndexConfiguration import IndexConfiguration, indexTypeInfo, IndexMode
from tools.Config import Config
import tools.FileTools as FileTools
from dialogs import StackTraceMessageBox
from dialogs.UserHintDialog import ButtonType,showUserHint
from ai_agent.dialogs.AgentInstructionsDialog import AgentInstructionsDialog
from .Ui_SettingsDialog import Ui_SettingsDialog
from .SettingsItem import SettingsItem
import AppConfig
from ai_agent.SetupHints import piAgentInstructions, mcpAgentInstructions, otherAgentInstructions, agentMdHints


userHintUpdateIndex = """
<p align='justify'>You added or changed indexed search locations:
%(locations)s
</p>
<p align='justify'>Do you want me to update the indexes now?</p>
<p align='jusitfy'> The update runs in the background and continues even if you close the program. During the update the index cannot be used.
To manually start the index update press the 'Update Index' button in the toolbar. See the help for more details.</p>
"""

class SettingsEditorDelegate(QStyledItemDelegate):
    itemHeight = 70
    tilePaddingHeight = 2
    tileMargin = 3
    tileRadius = 4

    def __init__(self, parent: Optional[QWidget]=None) -> None:
        super().__init__(parent)
        if parent:
            self.boldFont = QFont(parent.font())
        else:
            self.boldFont = QFont(QApplication.font())
        self.boldFont.setBold(True)
        self.infoFont = QFont(self.boldFont)
        self.infoFont.setBold(False)
        self.defaultLocationRow = -1
        self.defaultPixmap = QPixmap("resources/Default.png")
        self.agentPixmap = QPixmap("resources/Agent.png")
        self.defaultPixmapSize = 20

    def setDefaultLocationRow(self, row: int) -> None:
        self.defaultLocationRow = row

    def paint(self, painter: Optional[QPainter], option: QStyleOptionViewItem, index: QModelIndex | QPersistentModelIndex) -> None:
        if not painter:
            return
        
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        tileRect = QRect(option.rect)
        tileRect.setHeight(self.itemHeight)
        tileRect.adjust(self.tileMargin, self.tileMargin, -self.tileMargin, -self.tileMargin)

        # Draw a tile like background so that consecutive locations can be told apart
        palette = option.palette
        borderColor = palette.text().color()
        borderColor.setAlpha(50)
        if option.state & QStyle.StateFlag.State_Selected:
            background = palette.highlight()
            borderColor = palette.highlight().color()
            textColor = palette.highlightedText().color()
        elif option.state & QStyle.StateFlag.State_MouseOver:
            background = palette.midlight()
            textColor = palette.text().color()
        else:
            background = palette.alternateBase()
            textColor = palette.text().color()

        painter.setPen(borderColor)
        painter.setBrush(background)
        painter.drawRoundedRect(tileRect, self.tileRadius, self.tileRadius)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(textColor)

        contentRect = QRect(tileRect)
        contentRect.adjust(10, 0, -8, 0)
        lineHeight = (contentRect.height() - self.tilePaddingHeight*2) // 3
        nameRect = QRect(contentRect.left(), contentRect.top(), contentRect.width(), lineHeight)
        dirsRect = QRect(contentRect.left(), contentRect.top() + lineHeight, contentRect.width(), lineHeight)
        extRect = QRect(contentRect.left(), contentRect.top() + lineHeight * 2, contentRect.width(), lineHeight)

        location = index.data(Qt.ItemDataRole.UserRole+1)
        showAgent = bool(location.apiAccess)
        showDefault = index.row() == self.defaultLocationRow

        # Reserve room for the status icons (agent access / default marker) at the end of the name line
        iconsCount = (1 if showAgent else 0) + (1 if showDefault else 0)
        nameRect.setWidth(max(0, nameRect.width() - iconsCount * (self.defaultPixmapSize + 4)))

        # First line: the location name (bold) plus the status icons
        painter.setFont(self.boldFont)
        locationName = location.displayName()
        if showDefault:
            locationName = locationName + self.tr(" (Default)")
        painter.drawText(nameRect, Qt.AlignmentFlag.AlignVCenter, painter.fontMetrics().elidedText(locationName, Qt.TextElideMode.ElideRight, nameRect.width()))

        # Status icons are right aligned on the name line. The agent icon is placed
        # to the left of the default marker.
        iconY = nameRect.center().y() - self.defaultPixmapSize // 2 + 4
        iconRight = contentRect.left() + contentRect.width()
        if showDefault:
            iconRight -= self.defaultPixmapSize
            painter.drawPixmap(iconRight, iconY, self.defaultPixmapSize, self.defaultPixmapSize, self.defaultPixmap)
            iconRight -= 4
        if showAgent:
            iconRight -= self.defaultPixmapSize
            painter.drawPixmap(iconRight, iconY, self.defaultPixmapSize, self.defaultPixmapSize, self.agentPixmap)

        # Second line: directories
        if location.directories:
            painter.setFont(self.infoFont)
            dirs = self.tr("Directories: ") + location.directoriesAsString()
            painter.drawText(dirsRect, Qt.AlignmentFlag.AlignVCenter, painter.fontMetrics().elidedText(dirs, Qt.TextElideMode.ElideRight, dirsRect.width()))

        # Third line: extensions
        if location.extensions:
            painter.setFont(self.infoFont)
            exts = self.tr("Extensions: ") + location.extensionsAsString()
            painter.drawText(extRect, Qt.AlignmentFlag.AlignVCenter, painter.fontMetrics().elidedText(exts, Qt.TextElideMode.ElideRight, extRect.width()))

        painter.restore()

    def sizeHint(self, option: QStyleOptionViewItem, index: QModelIndex | QPersistentModelIndex) -> QSize:
        baseHint = super().sizeHint(option, index)
        return QSize(baseHint.width(), self.itemHeight)

def setCheckBox(check: QCheckBox, value: bool) -> None:
    if value:
        check.setCheckState(Qt.CheckState.Checked)
    else:
        check.setCheckState(Qt.CheckState.Unchecked)

class LocationControl (QObject):
    def __init__(self, settingsItem: SettingsItem, listView: QListView, searchLocations: List[IndexConfiguration], readOnly: bool) -> None:
        super().__init__(None)
        self.settingsItem = settingsItem
        self.listView = listView
        self.readOnly = readOnly

        self.model = QStandardItemModel()
        self.listView.setModel(self.model)
        self.listView.setItemDelegate(SettingsEditorDelegate(self.listView))

        if selectionModel := self.listView.selectionModel():
            selectionModel.currentChanged.connect(self.selectionChanged)
        self.settingsItem.dataChanged.connect(self.updateDisplayRole)

        for location in searchLocations:
            self.addLocation(location)

        index = self.model.index(0, 0)
        if index.isValid():
            self.listView.setCurrentIndex(index)
        else:
            self.settingsItem.resetAndDisable()
            self.__updateShowExcludedButtonVisibility(None)

    @Slot()
    def updateDisplayRole(self) -> None:
        index = self.listView.currentIndex()
        if index.isValid():
            self.saveDataForItem(index)

    @Slot(QModelIndex, QModelIndex)
    def selectionChanged(self, current: QModelIndex, previous: QModelIndex) -> None:
        self.saveDataForItem(previous)
        self.loadDataFromItem(current)

        # Update button visibility based on new selection
        location = current.data(Qt.ItemDataRole.UserRole+1) if current.isValid() else None
        self.__updateShowExcludedButtonVisibility(location)

    def saveDataForItem(self, index: QModelIndex) -> None:
        if not index.isValid():
            return
        editor = self.settingsItem
        location = IndexConfiguration(editor.name(),
                                      editor.extensions(),
                                      editor.directories(),
                                      editor.dirExcludes(),
                                      editor.indexDB(),
                                      editor.indexUpdateMode(),
                                      editor.indexType(),
                                      editor.apiAccess(),
                                      editor.fileExcludes())
        self.model.setData(index, location, Qt.ItemDataRole.UserRole+1)

    def loadDataFromItem(self, index: QModelIndex) -> None:
        editor = self.settingsItem
        if not index.isValid():
            editor.resetAndDisable()
            return
        location = index.data(Qt.ItemDataRole.UserRole+1)
        editor.setData(location.displayName(),
                       location.directoriesAsString(),
                       location.extensionsAsString(),
                       location.dirExcludesAsString(),
                       location.indexUpdateMode,
                       location.indexdb,
                       location.indexType,
                       location.apiAccess,
                       location.fileExcludesAsString())
        editor.enable(not self.readOnly)

    def __updateShowExcludedButtonVisibility(self, location: Optional[IndexConfiguration]) -> None:
        """Update visibility of Show Excluded Extensions button based on index mode."""
        # Button should be visible only if location generates an index (has a database)
        if location and location.generatesIndex():
            if location.indexdb and os.path.exists(location.indexdb):
                self.settingsItem.ui.buttonShowExcluded.setVisible(True)
                return
        self.settingsItem.ui.buttonShowExcluded.setVisible(False)

    def addLocation(self, location: IndexConfiguration, activateLocation:bool=False) -> None:
        rows = self.model.rowCount()
        if self.model.insertRow(rows):
            item = QStandardItem(location.displayName())
            item.setData(location)
            self.model.setItem(rows, item)
            index = self.model.index(rows, 0)
            if activateLocation and index.isValid():
                self.listView.setCurrentIndex(index)
                self.settingsItem.setFocus(Qt.FocusReason.ActiveWindowFocusReason)
                self.settingsItem.nameSelectAll()

    def locations(self) -> List[IndexConfiguration]:
        locs = []
        for row in range(self.model.rowCount()):
            index = self.model.index(row, 0)
            locs.append(index.data(Qt.ItemDataRole.UserRole+1))
        return locs

class SettingsDialog (QDialog):
    updateChangedIndexes = Signal(list)

    def __init__ (self, parent: Optional[QWidget], searchLocations: List[IndexConfiguration], globalSearchLocations: List[IndexConfiguration], config: Config) -> None:
        super ().__init__(parent)
        self.ui = Ui_SettingsDialog()
        self.ui.setupUi(self)  # type: ignore[no-untyped-call]
        self.setProperty("shadeBackground", True) # fill background with gradient as defined in style sheet

        self.searchLocations = searchLocations

        self.ui.editAppFontSize.setText(str(config.fontSize))
        self.ui.editFontSize.setText(str(config.SourceViewer.fontSize))
        self.ui.fontComboBox.setCurrentFont(QFont(config.SourceViewer.fontFamily))
        self.ui.editFontSize.setText(str(config.SourceViewer.fontSize))
        self.ui.editTabWidth.setText(str(config.SourceViewer.tabWidth))
        self.ui.editPreviewLines.setText(str(config.previewLines))
        setCheckBox (self.ui.checkDarkTheme, config.theme == AppConfig.darkTheme)
        setCheckBox (self.ui.checkShowLineNumbers, config.SourceViewer.showLineNumbers)
        setCheckBox (self.ui.checkExpandFilterPanel, config.expandFilterPanelByDefault)
        setCheckBox (self.ui.checkActivateFirstMatch, config.activateFirstMatch)
        setCheckBox (self.ui.checkMatchOverFiles,  config.matchOverFiles)
        setCheckBox (self.ui.checkShowMatchList, config.showMatchList)
        setCheckBox (self.ui.checkRegexDialog, config.showRegexDialog)
        setCheckBox (self.ui.checkConfirmClose,  config.showCloseConfirmation)
        
        self.myLocations = LocationControl(self.ui.settingsItem,  self.ui.listViewLocations,  searchLocations, False)
        self.globalLocations = LocationControl(self.ui.globalSettingsItem,  self.ui.listViewGlobalLocations,  globalSearchLocations, True)

        # The location list and the editor are separated by a splitter so that the
        # user can resize the list. The editor keeps the larger share when the
        # dialog is resized.
        for splitter in (self.ui.splitterLocations, self.ui.splitterGlobalLocations):
            splitter.setStretchFactor(0, 0)
            splitter.setStretchFactor(1, 1)
            splitter.setSizes([400, 480])

        # Connect the show excluded extensions button signal from settingsItem
        self.ui.settingsItem.showExcludedExtensionsClicked.connect(self.showExcludedExtensions)

        # Check which location is the current default location
        defaultLocation = config.defaultLocation
        for row, location in enumerate(searchLocations):
            if defaultLocation == location.displayName():
                self.__defaultLocationChanged (self.ui.listViewLocations,  self.ui.listViewGlobalLocations,  row)
        for row, location in enumerate(globalSearchLocations):
            if defaultLocation == location.displayName():
                self.__defaultLocationChanged (self.ui.listViewGlobalLocations, self.ui.listViewLocations,  row)

        # If there are no search locations from the global config.txt then remove the corresponding tab
        if not globalSearchLocations:
            self.ui.tabWidget.removeTab(1)
            del self.ui.tabGlobalSearchLocations

        self.ui.settingsItem.setFocus(Qt.FocusReason.ActiveWindowFocusReason)

        # Load AI agent settings from config
        agent = AppConfig.appConfig().agent
        setCheckBox(self.ui.checkAgentEnabled, bool(agent.enabled))
        self.ui.editAgentPort.setText(str(int(agent.port)))
        self.__updateAgentStatus()

        # If an external server (e.g. CodeBeagleAgentServer.exe) is already
        # running, the enable checkbox must be disabled: the UI cannot start
        # or stop a server that belongs to a different process.
        from ai_agent.AgentState import externalServerRunning
        if externalServerRunning():
            self.ui.checkAgentEnabled.setEnabled(False)
            self.ui.checkAgentEnabled.setToolTip(
                self.tr("A server is already running externally (CodeBeagleAgentServer). "
                         "It cannot be started or stopped from the UI."))
            self.ui.editAgentPort.setEnabled(False)
            self.ui.editAgentPort.setToolTip(
                self.tr("The port is managed by the external server."))

        # Start or stop the server immediately when the user toggles the checkbox
        # (no wait for the dialog to be closed, no cancel handling required)
        self.ui.checkAgentEnabled.toggled.connect(self.__agentEnabledToggled)

        # Wire up connection agents buttons (kept in code, not in .ui)
        self.ui.buttonPiAgentInstructions.clicked.connect(self.showPiAgentInstructions)
        self.ui.buttonMcpAgentInstructions.clicked.connect(self.showMcpAgentInstructions)
        self.ui.buttonOtherAgentInstructions.clicked.connect(self.showOtherAgentInstructions)

        # Show setup hints in a read-only text field
        self.ui.editAgentMdHints.setPlainText(agentMdHints)

        # Wire up the agent enable checkbox to show a hint about per-location API access
        self.ui.checkAgentEnabled.toggled.connect(self.__agentEnabledHint)

    @Slot(bool)
    def __agentEnabledToggled(self, checked: bool) -> None:
        """Start or stop the AI agent server immediately - no restart required."""
        try:
            port = int(self.ui.editAgentPort.text())
        except ValueError:
            pass  # invalid port in the edit box: keep the configured port
        self.__applyAgentServerChanges(checked, port)
        self.__updateAgentStatus()

    @Slot(bool)
    def __agentEnabledHint(self, checked: bool) -> None:
        """Show hint about per-location API access when agentic AI search is enabled."""
        if not checked:
            return

        showUserHint(
            self,
            "agentApiAccess",
            self.tr("AI agent API access"),
            self.tr(
                "<p align='justify'>To allow the AI agent to access a search location, "
                "go to the '<b>My search locations</b>' tab "
                "and check the '<b>Allow AI agent API access</b>' checkbox for each location the AI agent shall use.</p>"
            ),
            ButtonType.OK, True,
            None, False,
            bShowHintAgain=True)

    def __updateAgentStatus(self) -> None:
        """Show a green check mark when the AI agent server is running, otherwise
        show the hint that the server is started automatically."""
        from ai_agent.AgentState import agentServer, externalServerRunning
        if externalServerRunning():
            agent = AppConfig.appConfig().agent
            self.ui.labelAgentStatus.setText(
                self.tr("\u2714 AI agent server is running externally on port %d (CodeBeagleAgentServer)") % int(agent.port))
            self.ui.labelAgentStatus.setStyleSheet("color: green; font-size: 11px; padding-left: 20px;")
            self.ui.labelAgentRestartHint.hide()
        else:
            server = agentServer()
            if server is not None:
                port = int(server.config.port)
                self.ui.labelAgentStatus.setText(self.tr("\u2714 AI agent server is running on port %d") % port)
                self.ui.labelAgentStatus.setStyleSheet("color: green; font-size: 11px; padding-left: 20px;")
                self.ui.labelAgentRestartHint.hide()
            else:
                self.ui.labelAgentStatus.setText(self.tr("\u2716 AI agent server is not running"))
                self.ui.labelAgentStatus.setStyleSheet("color: gray; font-size: 11px; padding-left: 20px;")
                self.ui.labelAgentRestartHint.show()

    def showAgentTab(self) -> None:
        """Select the AI agent page of the settings dialog."""
        self.ui.tabWidget.setCurrentWidget(self.ui.tabAgent)

    @Slot()
    def showPiAgentInstructions(self) -> None:
        port = self.ui.editAgentPort.text()
        dialog = AgentInstructionsDialog(self, self.tr("PI agent instructions"), piAgentInstructions.format(port=port))
        dialog.exec()

    @Slot()
    def showMcpAgentInstructions(self) -> None:
        runningInInterpreter = os.path.basename(sys.executable).lower().startswith("python")
        if runningInInterpreter:
            script = os.path.join(FileTools.getAppDir(), "CodeBeagleMCP.py")
            mcp_command = f'"{sys.executable}" "{script}"'
            mcp_server: Dict[str, Any] = {"command": sys.executable, "args": [script]}
        else:
            executable = os.path.join(os.path.dirname(sys.executable), "CodeBeagleMCP")
            if sys.platform == "win32":
                executable += ".exe"
            mcp_command = f'"{executable}"'
            mcp_server = {"command": executable}
        mcp_json = json.dumps({"mcpServers": {"CodeBeagle": mcp_server}}, indent=2)
        dialog = AgentInstructionsDialog(self, self.tr("MCP compatible agents"),
                                         mcpAgentInstructions.format(mcp_command=mcp_command, mcp_json=mcp_json),
                                         "Find the instructions for your Coding agent below:")
        dialog.exec()

    @Slot()
    def showOtherAgentInstructions(self) -> None:
        port = self.ui.editAgentPort.text()
        dialog = AgentInstructionsDialog(self, self.tr("Other agents"), otherAgentInstructions.format(port=port))
        dialog.exec()

    def defaultLocation(self) -> str:
        index = None
        row = cast(SettingsEditorDelegate, self.ui.listViewLocations.itemDelegate()).defaultLocationRow  
        if row != -1:
            model = self.ui.listViewLocations.model()
            index = model.index(row, 0)
        row = cast(SettingsEditorDelegate, self.ui.listViewGlobalLocations.itemDelegate()).defaultLocationRow
        if row != -1:
            model = self.ui.listViewGlobalLocations.model()
            index = model.index(row, 0)

        if index and index.isValid():
            location: IndexConfiguration = index.data(Qt.ItemDataRole.UserRole+1)
            return location.displayName()
        return ""

    def locations(self) -> List[IndexConfiguration]:
        return self.myLocations.locations()

    def addExistingLocation(self, location: IndexConfiguration, activateLocation:bool=True) -> None:
        self.myLocations.addLocation(location, activateLocation)

    @Slot()
    def addLocation (self) -> None:
        location = IndexConfiguration(self.tr("New location"))
        self.addExistingLocation(location, True)

    @Slot()
    def setDefaultLocation (self) -> None:
        index = self.ui.listViewLocations.currentIndex ()
        if index.isValid():
            self.__defaultLocationChanged (self.ui.listViewLocations,  self.ui.listViewGlobalLocations,  index.row())
        else:
            self.__defaultLocationChanged (self.ui.listViewLocations,  self.ui.listViewGlobalLocations,  -1)

    @Slot()
    def setDefaultLocationGlobal (self) -> None:
        index = self.ui.listViewGlobalLocations.currentIndex ()
        if index.isValid():
            self.__defaultLocationChanged (self.ui.listViewGlobalLocations, self.ui.listViewLocations, index.row())
        else:
            self.__defaultLocationChanged (self.ui.listViewGlobalLocations, self.ui.listViewLocations,  -1)

    @Slot()
    def showExcludedExtensions(self) -> None:
        """Show dialog with excluded extensions analysis."""
        index = self.ui.listViewLocations.currentIndex()
        if not index.isValid():
            return

        location: IndexConfiguration = index.data(Qt.ItemDataRole.UserRole+1)
        
        try:
            from dialogs.ExcludedExtensionsDialog import ExcludedExtensionsDialog
            dialog = ExcludedExtensionsDialog(self, location)
            if dialog.exec():
                selectedExts = dialog.getSelectedExtensions()
                if selectedExts:
                    self.__addExtensionsToLocation(selectedExts)
        except Exception as e:
            StackTraceMessageBox.show(self,
                self.tr("Error showing excluded extensions"),
                str(e))

    def __addExtensionsToLocation(self, extensions: List[str]) -> None:
        """Add selected extensions to current location configuration."""
        currentExts = self.ui.settingsItem.extensions()
        extSet = set(ext.strip() for ext in currentExts.split(",") if ext.strip())
        extSet.update(extensions)
        le = self.ui.settingsItem.ui.comboExtensions.lineEdit()
        assert le
        le.setText(",".join(sorted(extSet)))
        self.ui.settingsItem.dataChanged.emit()

    def __defaultLocationChanged(self, listviewCurrent: QListView, listviewOther: QListView, newDefaultRow: int) -> None:
        if itemDelegate := cast(Optional[SettingsEditorDelegate], listviewCurrent.itemDelegate()):
            itemDelegate.setDefaultLocationRow(newDefaultRow)
        if itemDelegateOther := cast(Optional[SettingsEditorDelegate], listviewOther.itemDelegate()):
            itemDelegateOther.setDefaultLocationRow(-1)
        # Refresh the listview
        model = listviewCurrent.model()
        if model:
            firstIndex = model.index(0, 0)
            lastIndex = model.index(model.rowCount()-1, 0)
            if firstIndex.isValid() and lastIndex.isValid():
                model.dataChanged.emit(firstIndex, lastIndex)

    @Slot()
    def duplicateLocation(self) -> None:
        index = self.ui.listViewLocations.currentIndex ()
        if index.isValid():
            location = index.data(Qt.ItemDataRole.UserRole+1)
            duplicated = IndexConfiguration (self.tr("Duplicated ") + location.displayName(),
                                             location.extensionsAsString(),
                                             location.directoriesAsString(),
                                             location.dirExcludesAsString(),
                                             "",
                                             location.indexUpdateMode,
                                             location.indexType,
                                             location.apiAccess,
                                             location.fileExcludesAsString())
            self.myLocations.addLocation(duplicated, True)

    @Slot()
    def removeLocation (self) -> None:
        index = self.ui.listViewLocations.currentIndex ()
        if index.isValid():
            self.myLocations.model.removeRow(index.row())

    @Slot()
    def okClicked(self) -> None:
        index = self.ui.listViewLocations.currentIndex()
        if index.isValid():
            self.myLocations.saveDataForItem (index)

        # Check if there are search location with the same name and reject this
        names: Set[str] = set()
        for location in self.locations():
            name = location.displayName().lower()
            if name in names:
                QMessageBox.warning(self,
                                    self.tr("Duplicate search location names"),
                                    self.tr("Please choose a unique name for each search location.") + " '" + location.displayName() + "' " +   self.tr("is used more than once."),
                                    QMessageBox.StandardButton(QMessageBox.StandardButton.Ok))
                return
            names.add(name)
        if self.__saveUserConfig():
            self.accept()
        else:
            self.reject()

    @Slot()
    def reject(self) -> None:
        config = AppConfig.appConfig()
        self.__applyAgentServerChanges(config.agent.enabled, config.agent.port)
        super().reject()

    def __saveUserConfig (self) -> bool:
        locations = self.locations()
        config = Config (typeInfoFunc=AppConfig.configTypeInfo)
        for location in locations:
            locConf = Config(typeInfoFunc=indexTypeInfo)
            locConf.indexName = location.indexName
            locConf.extensions = location.extensionsAsString()
            locConf.directories =  location.directoriesAsString()
            locConf.dirExcludes = location.dirExcludesAsString()
            locConf.fileExcludes = location.fileExcludesAsString()
            locConf.indexUpdateMode = location.indexUpdateMode
            locConf.indexType = location.indexType
            locConf.apiAccess = location.apiAccess
            locConf.indexdb = location.indexdb
            setattr(config,  "Index_" + FileTools.removeInvalidFileChars(location.indexName),  locConf)
        config.fontSize = self.ui.editAppFontSize.text()
        config.sourceViewer.fontFamily = self.ui.fontComboBox.currentFont().family()
        config.sourceViewer.fontSize = self.ui.editFontSize.text()
        config.sourceViewer.tabWidth = self.ui.editTabWidth.text()
        config.previewLines = int(self.ui.editPreviewLines.text())
        config.theme = AppConfig.darkTheme if self.ui.checkDarkTheme.checkState() == Qt.CheckState.Checked else ""
        config.sourceViewer.showLineNumbers = self.ui.checkShowLineNumbers.checkState() == Qt.CheckState.Checked
        config.expandFilterPanelByDefault = self.ui.checkExpandFilterPanel.checkState() == Qt.CheckState.Checked
        config.activateFirstMatch = self.ui.checkActivateFirstMatch.checkState() == Qt.CheckState.Checked
        config.matchOverFiles = self.ui.checkMatchOverFiles.checkState() == Qt.CheckState.Checked
        config.showMatchList = self.ui.checkShowMatchList.checkState() == Qt.CheckState.Checked
        config.showRegexDialog = self.ui.checkRegexDialog.checkState() == Qt.CheckState.Checked
        config.showCloseConfirmation = self.ui.checkConfirmClose.checkState() == Qt.CheckState.Checked
        config.defaultLocation = self.defaultLocation()
        config.agent.enabled = self.ui.checkAgentEnabled.isChecked()
        config.agent.port = int(self.ui.editAgentPort.text())
                
        try:
            AppConfig.saveUserConfig (config)
        except:
            self.failedToSaveUserConfigMessage()
            return False
        else:
            # Apply the agent server changes immediately - no restart required
            AppConfig.refreshConfig()
            self.__applyAgentServerChanges(config.agent.enabled, config.agent.port)

            updateDisplayNames = self.__getAddedOrChangedIndexedSearchLocations (self.searchLocations,  locations)
            if updateDisplayNames:
                # Show a user hint which allows to update added or changed indexes<ul>
                locationsHtml = "<ul>"
                for displayName in updateDisplayNames:
                    locationsHtml += "<li>" + displayName + "</li>"
                locationsHtml += "</ul>"
                text = self.tr(userHintUpdateIndex) % {"locations" : locationsHtml}
                result = showUserHint (self, "updateIndexes",  self.tr("Update indexes"), text, ButtonType.Yes, False, ButtonType.No,  True,  bShowHintAgain=True)
                if result == ButtonType.Yes:
                    self.updateChangedIndexes.emit(updateDisplayNames)

            return True

    def __applyAgentServerChanges(self, enabled: bool, port: int) -> None:
        """Start or stop the AI agent server according to the new settings.

        If the server is already running but the port changed it is restarted so
        that the new settings take effect immediately.
        """
        from ai_agent.AgentState import applyAgentServerChanges
        if not applyAgentServerChanges(enabled, port):
            if enabled:
                QMessageBox.warning(self,
                                    self.tr("AI agent server"),
                                    self.tr("The AI agent server could not be started. Please check the configured port and the log file."))
            else:
                QMessageBox.warning(self,
                                    self.tr("AI agent server"),
                                    self.tr("The AI agent server could not be stopped."))

    def __getAddedOrChangedIndexedSearchLocations (self,  currentSearchLocations: List[IndexConfiguration],
                                                   newSearchLocations: List[IndexConfiguration]) -> List[str]:
        """Returns a list of display names of added or changed indexed search locations."""
        changedLocations: List[str] = []
        for location in newSearchLocations:
            if location.indexUpdateMode == IndexMode.ManualIndexUpdate or location.indexUpdateMode == IndexMode.TriggeredIndexUpdate:
                bFound = False
                for oldLocation in currentSearchLocations:
                    if location == oldLocation:
                        bFound = True
                        break
                if not bFound:
                    changedLocations.append(location.displayName())
        return changedLocations

    def failedToSaveUserConfigMessage(self) -> None:
        StackTraceMessageBox.show(self,
                                  self.tr("Failed to save user config"),
                                  self.tr("The user config file could not be saved to the user profile"))

def main() -> None:
    import sys
    app = QApplication(sys.argv)
    locations = [IndexConfiguration("Qt Source",  "h,cpp", "D:\\qt", "","D:\\index.dat"), IndexConfiguration("Linux", "", "", "", "")]
    conf = Config()
    conf.sourceViewer = Config()
    conf.sourceViewer.tabwidth = 4
    conf.sourceViewer.fontfamily = "Courier"
    conf.sourceViewer.fontsize = 10
    conf.matchOverFiles=True
    conf.showCloseConfirmation=True
    w = SettingsDialog(None, locations, locations, conf)
    w.show()
    sys.exit(app.exec())

if __name__ == "__main__":
    main()