"""
salon_gap — Digital Gap Detection for Salons.

A multi-agent engine that analyses a salon's digital presence and produces
an actionable gap report:

  1. DigitalAuditAgent    — presence analysis, gap detection, digital health score
  2. SEOAEOGEOAgent       — hyperlocal discoverability, search / AI visibility,
                            competitor benchmarking
  3. GrowthStrategyAgent  — prioritised 30/60/90-day action plan synthesised
                            from the two analysis agents
"""

__version__ = "1.0.0"

from .engine import SalonGapEngine  # noqa: F401
from .models import Salon, SalonReport  # noqa: F401

__all__ = ["SalonGapEngine", "Salon", "SalonReport", "__version__"]
