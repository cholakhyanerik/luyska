"""The app version, read once at import from the installed package metadata.

`pyproject.toml` is the only place the version is written; `uv sync` / `uv run` reinstall the
project when it changes, so the metadata follows it.
"""

from importlib.metadata import PackageNotFoundError, version
from typing import Final

DIST_NAME: Final = "luyska"
UNKNOWN: Final = "0+unknown"  # PEP 440 local version: sorts below every real release


def installed_version(dist: str = DIST_NAME) -> str:
    """Version of the installed distribution, or `UNKNOWN` for a source tree never installed."""
    try:
        return version(dist)
    except PackageNotFoundError:
        return UNKNOWN


VERSION: Final = installed_version()
