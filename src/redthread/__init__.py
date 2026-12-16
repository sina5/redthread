"""Redthread: portable, cross-phase managed memory for agentic workflows."""

from importlib.metadata import PackageNotFoundError, version

# pyproject.toml is the only place the version is written; the release job
# checks it against the tag.
try:
    __version__ = version("redthread")
except PackageNotFoundError:  # running from a source tree that is not installed
    __version__ = "0.0.0+unknown"
