"""verifymeasured: find data values that come from a known random number generator stream."""

__version__ = "0.1.0"

from .matcher import Match, Series, StreamIndex, scan_series  # noqa: E402,F401
from .streams import BUILTIN, DEFAULT_SEEDS, Stream, builtin_streams  # noqa: E402,F401
