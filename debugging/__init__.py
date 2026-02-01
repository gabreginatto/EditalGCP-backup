"""
Debugging utilities for tender automation handlers.

This module provides:
- Playwright tracing configuration
- Traced handler runner for debugging
- Failure analysis utilities
"""

from .trace_config import TraceConfig, enable_tracing
from .traced_runner import run_handler_with_tracing

__all__ = [
    "TraceConfig",
    "enable_tracing",
    "run_handler_with_tracing",
]
