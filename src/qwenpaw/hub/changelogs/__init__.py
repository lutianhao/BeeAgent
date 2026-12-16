# -*- coding: utf-8 -*-
"""Product changelog (release notes) for Hub users."""

from .routes import changelogs_router
from .service import ChangelogsService

__all__ = [
    "ChangelogsService",
    "changelogs_router",
]
