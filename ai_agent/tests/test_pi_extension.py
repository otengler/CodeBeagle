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

Tests for the generated PI extension (codebeagle.ts).
"""

import json
import os
import tempfile
import unittest
from ..PiExtension import PI_EXTENSION_VERSION_MARKER, resolvePiExtension
from ..ToolDescription import loadAgenticTools, toolVersion

_RESOURCE_DIR = os.path.normpath(
    os.path.join(os.path.dirname(__file__), "..", "resources", "ai_agent"))


class TestPiExtension(unittest.TestCase):
    def test_versionMarkerReplaced(self) -> None:
        content = resolvePiExtension(_RESOURCE_DIR)
        self.assertNotIn(PI_EXTENSION_VERSION_MARKER, content)
        self.assertIn(f'const PI_VERSION = "{toolVersion()}";', content)

    def test_sendsAgentHeader(self) -> None:
        content = resolvePiExtension(_RESOURCE_DIR)
        self.assertIn('const AGENT_NAME = "pi";', content)
        self.assertIn('"x-agent": AGENT_NAME', content)

    def test_healthSendsVersion(self) -> None:
        content = resolvePiExtension(_RESOURCE_DIR)
        self.assertIn("pi-version=${encodeURIComponent(PI_VERSION)}", content)

    def test_backslashInDescriptionsEscaped(self) -> None:
        # The query parameter example contains a regex \d. Inside the generated
        # TypeScript string literal the backslash must be doubled, otherwise the
        # TS parser reports an invalid escape sequence and the regex is lost.
        content = resolvePiExtension(_RESOURCE_DIR)
        self.assertIn(r"code <!\\d+!>", content)
        self.assertNotIn(r"code <!\d+!>", content)

    def test_updateFileIsDeletionParam(self) -> None:
        content = resolvePiExtension(_RESOURCE_DIR)
        self.assertIn("isDeletion", content)
        self.assertNotIn("__PARAM_DESC_UPDATE_FILE_ISDELETION__", content)

    def test_missingVersionDefaultsToOne(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "tool_desc.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump({"tools": {}}, f)
            tools = loadAgenticTools(path)
            self.assertEqual(tools.version, 1)
