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

Shared type definitions for the CodeBeagle MCP server.

The input models double as JSON Schemas for the MCP tool definitions
(pydantic model_json_schema()) and as validators for tool arguments.
Field names use snake_case; toHttpParams() translates them to the
camelCase field names expected by the CodeBeagle HTTP API.
"""

from typing import Any, Dict, List, Optional, Union
from pydantic import BaseModel, Field
from ..ToolDescription import toolDesc

# ---- Location parameter union -----------------------------------------------
#
# Matches the PI extension pattern (codebeagle.ts): exactly one of ``folder``
# or ``index`` must be provided.  The union of two sub-models makes this
# constraint explicit in the JSON Schema (rendered as ``anyOf``).

class _FolderRequired(BaseModel):
    """Requires ``folder``; optionally accepts ``index``."""

    folder: str = Field(
        description=toolDesc("codebeagle_content_search").param("folder")
    )
    index: Optional[str] = Field(
        default=None,
        description=toolDesc("codebeagle_content_search").param("index")
    )


class _IndexRequired(BaseModel):
    """Requires ``index``; optionally accepts ``folder``."""

    folder: Optional[str] = Field(
        default=None,
        description=toolDesc("codebeagle_content_search").param("folder")
    )
    index: str = Field(
        description=toolDesc("codebeagle_content_search").param("index")
    )


SearchLocation = Union[_FolderRequired, _IndexRequired]
"""Either ``folder`` (required) + ``index`` (optional) or vice versa."""


class ContentSearchInput(BaseModel):
    """Parameters for a full-text content search (search_content tool)."""

    query: Union[str, List[str]] = Field(
        description=toolDesc("codebeagle_content_search").param("query")
    )
    location: SearchLocation = Field(
        description="Search location: either a ``folder`` path or a named ``index``. "
        "Exactly one of the two must be provided."
    )
    path_filter: Optional[str] = Field(
        default=None,
        description=toolDesc("codebeagle_content_search").param("pathFilter"),
    )
    extension_filter: Optional[str] = Field(
        default=None,
        description=toolDesc("codebeagle_content_search").param("extensionFilter"),
    )
    case_sensitive: bool = Field(
        default=False,
        description=toolDesc("codebeagle_content_search").param("caseSensitive"),
    )
    exclude_comments: bool = Field(
        default=True,
        description=toolDesc("codebeagle_content_search").param("excludeComments"),
    )
    context_lines: int = Field(
        default=2,
        ge=0,
        le=20,
        description=toolDesc("codebeagle_content_search").param("contextLines"),
    )
    limit: int = Field(
        default=100,
        ge=1,
        le=10000,
        description=toolDesc("codebeagle_content_search").param("limit"),
    )
    page_offset: Optional[Dict[str, int]] = Field(
        default=None,
        description=toolDesc("codebeagle_content_search").param("pageOffset"),
    )

    def toHttpParams(self) -> Dict[str, Any]:
        """Translate to the field names used by the HTTP API, dropping None values."""
        return _dropNone({
            "query": self.query,
            "folder": self.location.folder,
            "index": self.location.index,
            "pathFilter": self.path_filter,
            "extensionFilter": self.extension_filter,
            "caseSensitive": self.case_sensitive,
            "excludeComments": self.exclude_comments,
            "contextLines": self.context_lines,
            "limit": self.limit,
            "pageOffset": self.page_offset,
        })


class FileNameSearchInput(BaseModel):
    """Parameters for a file name search (search_filename tool)."""

    query: Union[str, List[str]] = Field(
        description=toolDesc("codebeagle_file_search").param("query")
    )
    location: SearchLocation = Field(
        description="Search location: either a ``folder`` path or a named ``index``. "
        "Exactly one of the two must be provided."
    )
    path_filter: Optional[str] = Field(
        default=None,
        description=toolDesc("codebeagle_file_search").param("pathFilter"),
    )
    case_sensitive: bool = Field(
        default=False,
        description=toolDesc("codebeagle_file_search").param("caseSensitive"),
    )
    limit: int = Field(
        default=100,
        ge=1,
        le=10000,
        description=toolDesc("codebeagle_file_search").param("limit"),
    )
    page_offset: Optional[Dict[str, int]] = Field(
        default=None,
        description=toolDesc("codebeagle_file_search").param("pageOffset"),
    )

    def toHttpParams(self) -> Dict[str, Any]:
        """Translate to the field names used by the HTTP API, dropping None values."""
        return _dropNone({
            "query": self.query,
            "folder": self.location.folder,
            "index": self.location.index,
            "pathFilter": self.path_filter,
            "caseSensitive": self.case_sensitive,
            "limit": self.limit,
            "pageOffset": self.page_offset,
        })


class FileUpdateInput(BaseModel):
    """Parameters for the update_file tool (codebeagle_update_file)."""

    file: str = Field(
        description=toolDesc("codebeagle_update_file").param("file")
    )
    is_deletion: bool = Field(
        default=False,
        description=toolDesc("codebeagle_update_file").param("isDeletion"),
    )


def _dropNone(data: Dict[str, Any]) -> Dict[str, Any]:
    """Return a copy of the dict without entries whose value is None."""
    return {key: value for key, value in data.items() if value is not None}