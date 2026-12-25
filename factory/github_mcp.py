"""Verify the checked-out README against the pinned GitHub revision."""

import asyncio
from pathlib import Path

from mcp_clients import github


async def main():
    try:
        async with asyncio.timeout(60), github.connect() as session:
            await github.check(session, Path("README.md").read_bytes().decode("utf-8"))
    except* TimeoutError:
        raise SystemExit("GitHub MCP verification timed out") from None
    except* github.ReadError as errors:
        cause = errors
        while isinstance(cause, BaseExceptionGroup):
            cause = cause.exceptions[0]
        raise SystemExit(str(cause)) from None


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (ExceptionGroup, OSError, ValueError, KeyError) as error:
        raise SystemExit(f"GitHub MCP verification failed ({type(error).__name__}); check access, server and revision.") from None
