#!/usr/bin/env python3
"""
Traced handler runner for debugging tender automation.

Wraps handler execution with full Playwright tracing to capture:
- Screenshots at each step
- DOM snapshots
- Console logs
- Network requests

Usage:
    python -m debugging.traced_runner --company-id COPASA --output-dir ./test_output --keywords "teste"

    # Or with specific handler
    python -m debugging.traced_runner --handler handlers/dynamic_handler_copasa.py --output-dir ./test_output
"""

import argparse
import asyncio
import importlib.util
import json
import logging
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from playwright.async_api import async_playwright, BrowserContext, Page

from .trace_config import (
    TraceConfig,
    enable_tracing,
    setup_context_tracing,
    stop_and_save_trace,
    capture_failure_screenshot,
)


# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger("TracedRunner")


class TracedHandlerRunner:
    """Runs handlers with full Playwright tracing for debugging."""

    def __init__(
        self,
        company_id: str,
        output_dir: str,
        keywords: List[str],
        headless: bool = False,
        trace_config: Optional[TraceConfig] = None,
    ):
        self.company_id = company_id
        self.output_dir = Path(output_dir)
        self.keywords = keywords
        self.headless = headless
        self.trace_config = trace_config or enable_tracing(output_dir)

        # Console messages captured during run
        self.console_messages: List[Dict[str, Any]] = []

        # Network requests captured during run
        self.network_requests: List[Dict[str, Any]] = []

    async def run(self) -> Dict[str, Any]:
        """
        Run the handler with full tracing.

        Returns:
            Dictionary with results and debug info
        """
        playwright = None
        browser = None
        context = None

        result = {
            "success": False,
            "company_id": self.company_id,
            "tenders_processed": [],
            "error": None,
            "trace_path": None,
            "screenshot_path": None,
            "console_messages": [],
            "network_errors": [],
        }

        try:
            logger.info(f"Starting traced run for {self.company_id}")
            logger.info(f"Output directory: {self.output_dir}")
            logger.info(f"Keywords: {self.keywords}")

            # Initialize Playwright
            playwright = await async_playwright().start()
            browser = await playwright.chromium.launch(
                headless=self.headless,
                args=[
                    "--disable-blink-features=AutomationControlled",
                    "--disable-dev-shm-usage",
                    "--window-size=1920,1080",
                ],
            )

            context = await browser.new_context(
                viewport={"width": 1920, "height": 1080},
                user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
                ignore_https_errors=True,
            )

            # Set up tracing
            await setup_context_tracing(context, self.trace_config)
            logger.info("Tracing enabled")

            # Set up console message capture
            page = await context.new_page()
            page.on("console", lambda msg: self._capture_console(msg))
            page.on("pageerror", lambda err: self._capture_error(err))
            page.on("requestfailed", lambda req: self._capture_request_failure(req))

            # Import and run the appropriate handler
            handler_result = await self._run_handler(context, page)

            result["success"] = True
            result["tenders_processed"] = handler_result

            # Save success trace
            trace_path = await stop_and_save_trace(
                context, self.trace_config, self.company_id, success=True
            )
            result["trace_path"] = str(trace_path)
            logger.info(f"Trace saved to: {trace_path}")

        except Exception as e:
            logger.error(f"Handler failed: {e}", exc_info=True)
            result["error"] = str(e)

            # Capture failure screenshot
            if context and context.pages:
                page = context.pages[0]
                screenshot_path = await capture_failure_screenshot(
                    page, self.trace_config, self.company_id
                )
                if screenshot_path:
                    result["screenshot_path"] = str(screenshot_path)
                    logger.info(f"Failure screenshot saved to: {screenshot_path}")

            # Save failure trace
            if context:
                trace_path = await stop_and_save_trace(
                    context, self.trace_config, self.company_id, success=False
                )
                result["trace_path"] = str(trace_path)
                logger.info(f"Failure trace saved to: {trace_path}")

        finally:
            # Clean up
            if context:
                await context.close()
            if browser:
                await browser.close()
            if playwright:
                await playwright.stop()

            # Add captured debug info
            result["console_messages"] = self.console_messages
            result["network_errors"] = [
                r for r in self.network_requests if r.get("failed")
            ]

        return result

    async def _run_handler(self, context: BrowserContext, page: Page) -> List[Dict]:
        """
        Run the appropriate handler based on company_id.

        This is a simplified version - in production, you'd import
        the actual handler module dynamically.
        """
        # Map company IDs to handler modules
        handler_map = {
            "COPASA": "handlers.dynamic_handler_copasa",
            "CESAN": "handlers.dynamic_handler_CESAN",
            "CAGECE": "handlers.dynamic_handler_CAGECE",
            "SANEAGO": "handlers.dynamic_handler_SANEAGO",
            "SANEPAR": "handlers.dynamic_handler_SANEPAR",
            "COMPESA_acompanhamento": "handlers.dynamic_handler_compesa_acompanhamento",
            "COMPESA_aviso": "handlers.dynamic_handler_compesa_aviso",
        }

        module_name = handler_map.get(self.company_id.upper())
        if not module_name:
            raise ValueError(f"Unknown company_id: {self.company_id}")

        # For now, call the handler's run_handler function directly
        # This requires the handler to be importable
        logger.info(f"Would import and run: {module_name}")
        logger.info("Note: For full integration, handlers need to expose an async interface")

        # Placeholder - in full implementation, you'd call:
        # module = importlib.import_module(module_name)
        # return await module.run_handler_async(context, self.output_dir, self.keywords)

        return []

    def _capture_console(self, msg):
        """Capture console messages."""
        self.console_messages.append({
            "type": msg.type,
            "text": msg.text,
            "timestamp": datetime.now().isoformat(),
        })

        # Log warnings and errors
        if msg.type in ("warning", "error"):
            logger.warning(f"Console {msg.type}: {msg.text}")

    def _capture_error(self, error):
        """Capture page errors."""
        self.console_messages.append({
            "type": "pageerror",
            "text": str(error),
            "timestamp": datetime.now().isoformat(),
        })
        logger.error(f"Page error: {error}")

    def _capture_request_failure(self, request):
        """Capture failed network requests."""
        self.network_requests.append({
            "url": request.url,
            "method": request.method,
            "failed": True,
            "failure": request.failure,
            "timestamp": datetime.now().isoformat(),
        })
        logger.warning(f"Request failed: {request.method} {request.url}")


async def run_handler_with_tracing(
    company_id: str,
    output_dir: str,
    keywords: List[str],
    headless: bool = False,
) -> Dict[str, Any]:
    """
    Convenience function to run a handler with tracing.

    Args:
        company_id: Company identifier (e.g., "COPASA")
        output_dir: Output directory for files and traces
        keywords: Keywords to filter tenders
        headless: Run in headless mode

    Returns:
        Dictionary with results and debug info
    """
    runner = TracedHandlerRunner(
        company_id=company_id,
        output_dir=output_dir,
        keywords=keywords,
        headless=headless,
    )
    return await runner.run()


def main():
    """CLI entry point."""
    parser = argparse.ArgumentParser(
        description="Run tender handlers with full Playwright tracing for debugging",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )

    parser.add_argument(
        "--company-id",
        required=True,
        help="Company identifier (COPASA, CESAN, CAGECE, etc.)",
    )

    parser.add_argument(
        "--output-dir",
        required=True,
        help="Output directory for files and traces",
    )

    parser.add_argument(
        "--keywords",
        nargs="+",
        default=["teste"],
        help="Keywords to filter tenders",
    )

    parser.add_argument(
        "--headless",
        action="store_true",
        help="Run in headless mode",
    )

    args = parser.parse_args()

    # Run the traced handler
    result = asyncio.run(run_handler_with_tracing(
        company_id=args.company_id,
        output_dir=args.output_dir,
        keywords=args.keywords,
        headless=args.headless,
    ))

    # Print results
    print("\n" + "=" * 60)
    print("TRACED RUN RESULTS")
    print("=" * 60)
    print(f"Success: {result['success']}")
    print(f"Company: {result['company_id']}")
    print(f"Tenders processed: {len(result['tenders_processed'])}")

    if result['error']:
        print(f"Error: {result['error']}")

    if result['trace_path']:
        print(f"Trace file: {result['trace_path']}")

    if result['screenshot_path']:
        print(f"Screenshot: {result['screenshot_path']}")

    if result['console_messages']:
        errors = [m for m in result['console_messages'] if m['type'] in ('error', 'pageerror')]
        if errors:
            print(f"\nConsole errors ({len(errors)}):")
            for err in errors[:5]:  # Show first 5
                print(f"  - {err['text'][:100]}")

    if result['network_errors']:
        print(f"\nNetwork failures ({len(result['network_errors'])}):")
        for req in result['network_errors'][:5]:
            print(f"  - {req['method']} {req['url'][:80]}")

    print("=" * 60)

    # Exit with appropriate code
    sys.exit(0 if result['success'] else 1)


if __name__ == "__main__":
    main()
