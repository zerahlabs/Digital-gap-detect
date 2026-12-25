"""Naturals governance dashboard (stdlib HTTP + SSE)."""

__all__ = ["main"]


def main(argv=None):
    from .server import main as _main
    return _main(argv)
