from contextvars import ContextVar
from dataclasses import dataclass, KW_ONLY
from pathlib import Path

from .utils import singleton

ctx_app_config: ContextVar[AppConfig] = ContextVar("ctx_app_config")
app_config = singleton(ctx_app_config)


@dataclass
class AppConfig:
    _: KW_ONLY
    database_path: str | Path = "project.db"
    max_content_length: int | None = 25000000
