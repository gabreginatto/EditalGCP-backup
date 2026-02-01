"""
Playwright tracing configuration for debugging tender automation handlers.

Enables comprehensive tracing including:
- Screenshots at each step
- DOM snapshots
- Console logs
- Network requests
"""

import os
from dataclasses import dataclass, field
from pathlib import Path
from datetime import datetime
from typing import Optional


@dataclass
class TraceConfig:
    """Configuration for Playwright tracing."""

    # Enable screenshots in trace
    screenshots: bool = True

    # Enable DOM snapshots in trace
    snapshots: bool = True

    # Include source code in trace (for stack traces)
    sources: bool = True

    # Output directory for traces
    output_dir: Path = field(default_factory=lambda: Path("./traces"))

    # Screenshot on failure
    screenshot_on_failure: bool = True

    # Full page screenshots
    full_page_screenshots: bool = True

    # Capture console messages
    capture_console: bool = True

    # Capture network requests
    capture_network: bool = True

    def get_trace_path(self, company_id: str, success: bool = True) -> Path:
        """Generate trace file path with timestamp."""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        status = "success" if success else "failure"
        filename = f"trace_{company_id}_{timestamp}_{status}.zip"
        return self.output_dir / company_id / filename

    def get_screenshot_path(self, company_id: str, step_name: str) -> Path:
        """Generate screenshot path for a specific step."""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"screenshot_{company_id}_{step_name}_{timestamp}.png"
        return self.output_dir / company_id / "screenshots" / filename


# Default configuration
DEFAULT_TRACE_CONFIG = TraceConfig()


def enable_tracing(output_dir: Optional[str] = None) -> TraceConfig:
    """
    Create a trace configuration with optional custom output directory.

    Args:
        output_dir: Custom output directory for traces. Defaults to ./traces

    Returns:
        TraceConfig instance
    """
    config = TraceConfig()

    if output_dir:
        config.output_dir = Path(output_dir) / "traces"

    # Ensure output directory exists
    config.output_dir.mkdir(parents=True, exist_ok=True)

    return config


async def setup_context_tracing(context, config: TraceConfig):
    """
    Set up tracing on a Playwright browser context.

    Args:
        context: Playwright BrowserContext
        config: TraceConfig instance
    """
    await context.tracing.start(
        screenshots=config.screenshots,
        snapshots=config.snapshots,
        sources=config.sources,
    )


async def stop_and_save_trace(context, config: TraceConfig, company_id: str, success: bool = True):
    """
    Stop tracing and save the trace file.

    Args:
        context: Playwright BrowserContext
        config: TraceConfig instance
        company_id: Company identifier for the trace file name
        success: Whether the operation was successful

    Returns:
        Path to the saved trace file
    """
    trace_path = config.get_trace_path(company_id, success)
    trace_path.parent.mkdir(parents=True, exist_ok=True)

    await context.tracing.stop(path=str(trace_path))

    return trace_path


async def capture_failure_screenshot(page, config: TraceConfig, company_id: str):
    """
    Capture a screenshot on failure.

    Args:
        page: Playwright Page
        config: TraceConfig instance
        company_id: Company identifier

    Returns:
        Path to the saved screenshot
    """
    if not config.screenshot_on_failure:
        return None

    screenshot_path = config.get_screenshot_path(company_id, "failure")
    screenshot_path.parent.mkdir(parents=True, exist_ok=True)

    await page.screenshot(
        path=str(screenshot_path),
        full_page=config.full_page_screenshots,
    )

    return screenshot_path
