"""Request models for the GameBanana import endpoints (release 54).

Unknown fields are refused, the same way the publishing panel refuses them, so the bridge
can only send what the page it builds understands. Every limit matches the listing rules
in ``app.services.downloads`` (title 3..120, tags ≤12, images ≤12, body ≤20000).
"""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ModImportFileIn(BaseModel):
    """One downloadable file of an imported mod."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(default="", max_length=200)
    size: int | None = Field(default=None, ge=0)
    url: str = Field(min_length=1, max_length=1024)


class ModImportIn(BaseModel):
    """The record one GameBanana mod (or launcher) posts to /api/admin/import/mod."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    title: str = Field(min_length=3, max_length=120)
    description_en: str = Field(default="", max_length=20000)
    description_fa: str = Field(default="", max_length=20000)
    game_title: str = Field(default="", max_length=120)
    game_slug: str = Field(default="", max_length=160)
    source: str = Field(default="gamebanana", max_length=32)
    source_url: str = Field(min_length=8, max_length=1024)
    source_id: str = Field(default="", max_length=64)
    author: str = Field(default="", max_length=120)
    images: list[str] = Field(default_factory=list, max_length=12)
    files: list[ModImportFileIn] = Field(default_factory=list, max_length=40)
    likes: int = Field(default=0, ge=0)
    downloads: int = Field(default=0, ge=0)
    updated_at: str | None = Field(default=None, max_length=40)
    version: str = Field(default="", max_length=40)
    tags: list[str] = Field(default_factory=list, max_length=12)
    kind: Literal["mod", "tool"] = "mod"
    publish: bool = False


class ImportRunIn(BaseModel):
    """The end-of-batch summary the pipeline posts to /api/admin/import/run."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    source: str = Field(default="gamebanana", max_length=32)
    total: int = Field(default=0, ge=0)
    created: int = Field(default=0, ge=0)
    updated: int = Field(default=0, ge=0)
    failed: int = Field(default=0, ge=0)
    published: int = Field(default=0, ge=0)
    started_at: str | None = Field(default=None, max_length=40)
    note: str = Field(default="", max_length=500)
