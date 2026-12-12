"""Console entry point: `mckeybinder` (real instances) or `mckeybinder --demo` (throwaway copy of the fixtures)."""
import sys


def main() -> None:
    from .gui import run

    run(demo="--demo" in sys.argv[1:])
