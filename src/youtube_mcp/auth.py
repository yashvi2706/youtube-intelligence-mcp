"""Entry point: ``python -m youtube_mcp.auth signin [--write] | status | signout``."""

from youtube_mcp.services.auth import main

__all__ = ["main"]

if __name__ == "__main__":
    raise SystemExit(main())
