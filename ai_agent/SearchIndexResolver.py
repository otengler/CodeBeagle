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

import os
from fnmatch import fnmatch
from typing import List, Optional
from tools import Config
from fulltextindex import IndexConfiguration
from fulltextindex.Query import createExtensionFilter

class SearchIndexResolver:
    """
    Resolves an IndexConfiguration for a search request.

    A search request either names a location explicitly or passes a folder.
    Only locations the user configured (with apiAccess=True) are valid: no
    ad-hoc configuration is invented for folders that are not covered. If
    several configurations qualify (e.g. multiple configurations cover the
    same folder), one with a matching index type is preferred over one
    without, and among those one whose indexed extensions cover the extension
    filter.
    """

    def __init__(self, config: Config.Config) -> None:
        self._config = config

    def resolveByFilePath(self, filePath: str, mustExist: bool = True) -> Optional[IndexConfiguration.IndexConfiguration]:
        """
        Find the index configuration that covers the given file path.

        This is a convenience wrapper around _resolve() that checks extension
        match and index generation. Only configurations with apiAccess=True
        and that actually generate an index are considered.

        Args:
            filePath: Full path of the file to resolve.
            mustExist: When True (default) the file must exist on disk. Set to
                False to resolve the configuration for a deleted file path.

        Returns:
            The matching IndexConfiguration, or None if no configuration covers the file.
        """
        if mustExist and not os.path.isfile(filePath):
            return None

        extension = os.path.splitext(filePath)[1].lower()
        fileDir = os.path.dirname(filePath)

        try:
            conf = self._resolve(folder=fileDir)
        except ValueError:
            return None

        if not conf.generatesIndex():
            return None

        # Check extension match
        if extension and extension not in conf.extensions:
            return None

        return conf

    def resolve(self, location: Optional[str] = None,
                folder: Optional[str] = None,
                searchType: str = "content",
                extensionFilter: str = "") -> IndexConfiguration.IndexConfiguration:
        """
        Resolve an IndexConfiguration from either a location name or a folder path.

        searchType is "content" or "filename" and controls which configurations
        are considered indexed: isContentIndexed() or isFileNameIndexed().
        If an extensionFilter is given, configurations whose indexed extensions
        cover the filter are preferred over configurations that do not.

        Only configured locations are valid. A ValueError is raised when:
          - neither location nor folder is specified,
          - the named location does not exist,
          - no configuration covers the folder, or
          - the resolved configuration does not index the requested extensions.

        The search engine never performs an ad-hoc (non-indexed) search for a
        folder the user did not configure.
        """
        indexConf = self._resolve(location, folder, searchType, extensionFilter)
        if not self.extensionsCovered(indexConf, extensionFilter):
            missing = self.missingExtensions(indexConf, extensionFilter)
            raise ValueError(
                f"The index '{indexConf.displayName()}' does not include the requested extensions: "
                + ",".join(missing)
                + ". Use codebeagle_list_indexes to see the indexed extensions or ask the user to add them."
            )
        return indexConf

    def _resolve(self, location: Optional[str] = None,
                folder: Optional[str] = None,
                searchType: str = "content",
                extensionFilter: str = "") -> IndexConfiguration.IndexConfiguration:
        
        if location and folder:
            raise ValueError("Specify either an index name or a folder, not both")

        indexConfigs = [c for c in (IndexConfiguration.readConfig(self._config) or []) if c.apiAccess]

        if location:
            for conf in indexConfigs:
                if conf.displayName() == location:
                    return conf

            raise ValueError(f"Search location '{location}' not found. Use codebeagle_list_indexes to see the available search locations.")

        if folder:
            # Resolve by folder: find all locations whose source directory
            # equals or is a parent of the requested folder and that do not
            # exclude the folder (or any directory on the path to it).
            candidates = [
                conf for conf in indexConfigs
                if self._folderCovered(conf, folder)
            ]
            if candidates:
                return self._preferIndexed(candidates, searchType, extensionFilter)

            raise ValueError(
                f"No search location found for folder '{folder}'. "
                "Use codebeagle_list_indexes to see the available search locations "
                "or ask the user to create an index for this folder."
            )
        
        raise ValueError("Provide root path in 'folder' or use 'codebeagle_list_indexes' first and provide 'index'.")

    def missingExtensions(self, indexConf: IndexConfiguration.IndexConfiguration,
                          extensionFilter: str) -> List[str]:
        """Return the positive extension patterns of the filter not indexed by the config."""
        missing: List[str] = []
        for ext, isPositive in createExtensionFilter(extensionFilter):
            if not isPositive:
                continue
            if not any(fnmatch(confExt, ext) for confExt in indexConf.extensions):
                missing.append(ext)
        return missing

    def _folderCovered(self, conf: IndexConfiguration.IndexConfiguration, folder: str) -> bool:
        """
        True if a walk from one of the config's source directories would reach folder.

        Mirrors IndexUpdater.genFind: the folder and each of its ancestor
        directories are checked against dirExcludes (since a matching ancestor
        causes the walk to prune the entire subtree). Matching uses fnmatch,
        case-insensitively, and supports wildcards (*, ?).
        """
        normFolder = os.path.normpath(folder).lower()
        excludes = [e.lower() for e in conf.dirExcludes]
        # Check if the folder or any ancestor directory matches an exclude pattern
        checkPath = normFolder
        while True:
            if any(fnmatch(checkPath, ex) for ex in excludes):
                return False
            parent = os.path.dirname(checkPath)
            if parent == checkPath:  # reached the root
                break
            checkPath = parent
        for srcDir in conf.directories:
            normalizedSrc = os.path.normpath(srcDir)
            if normFolder == normalizedSrc.lower() or normFolder.startswith(normalizedSrc.lower() + os.sep):
                return True
        return False

    def extensionsCovered(self, indexConf: IndexConfiguration.IndexConfiguration,
                           extensionFilter: str) -> bool:
        """True if all positive extension patterns of the filter are indexed by the config."""
        if not extensionFilter:
            return True
        parts = createExtensionFilter(extensionFilter)
        for ext, isPositive in parts:
            if not isPositive:
                continue
            if not any(fnmatch(confExt, ext) for confExt in indexConf.extensions):
                return False
        return True

    def _preferIndexed(self, configs: List[IndexConfiguration.IndexConfiguration],
                       searchType: str = "content",
                       extensionFilter: str = "") -> IndexConfiguration.IndexConfiguration:
        """
        Prefer a config with a matching index for the given search type.

        Among configs with a matching index type, prefer one whose indexed
        extensions cover the extensionFilter. Falls back to the first config
        if no config matches.
        """
        if searchType == "filename":
            indexed = [c for c in configs if c.isFileNameIndexed()]
        else:
            indexed = [c for c in configs if c.isContentIndexed()]
        for conf in indexed:
            if self.extensionsCovered(conf, extensionFilter):
                return conf
        return indexed[0] if indexed else configs[0]
