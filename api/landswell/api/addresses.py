"""What stands in the address of a route."""

from typing import Annotated

from fastapi import Path

# The number of a row, as far as Postgres can count.
Numbered = Annotated[int, Path(ge=1, le=2**63 - 1)]
