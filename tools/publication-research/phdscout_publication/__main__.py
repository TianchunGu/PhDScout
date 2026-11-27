"""Allow `uv run python -m phdscout_publication` (or python -m phdscout_publication)."""

import sys

from .cli import main

if __name__ == "__main__":
    sys.exit(main())
