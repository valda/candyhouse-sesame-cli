"""CLI for CANDY HOUSE Sesame smart locks via the public Web API."""

__version__ = "0.1.0"

from .client import SesameClient, SesameError

__all__ = ["SesameClient", "SesameError", "__version__"]
