"""verifymeasured: check research data for signs that values were not really measured."""

__version__ = "0.2.0"

from .matcher import Match, Series, StreamIndex, scan_series  # noqa: E402,F401
from .streams import BUILTIN, DEFAULT_SEEDS, Stream, builtin_streams  # noqa: E402,F401
