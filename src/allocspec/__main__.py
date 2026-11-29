"""Allow ``python -m allocspec serve`` and the other CLI commands."""

from allocspec.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
