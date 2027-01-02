"""Make web/public/cv-designs: the CV of a made-up person in all five designs, as a PDF, as the
LaTeX it's made of, and as a picture. Anyone can take them from the page about the designs. Run it
after a change to a style:

    uv run python -m landswell.scripts.cv_examples ../web/public/cv-designs
"""

import asyncio
import sys
from io import BytesIO
from pathlib import Path

from PIL import Image

from landswell.scripts.design_pictures import TODAY
from landswell.typeset.design import STYLES
from landswell.typeset.example import example_cv
from landswell.typeset.fit import fit
from landswell.typeset.pages import pictures

# Twice as many dots as the pictures are wide on the page.
WIDTH = 960


async def make(folder: Path) -> None:
    cv = example_cv(TODAY)
    for style, design in STYLES.items():
        fitted = await fit(cv, design)
        name = f"{style.title()}-CV-example"
        (folder / f"{name}.pdf").write_bytes(fitted.printed.pdf)
        (folder / f"{name}.tex").write_text(fitted.tex)
        first, *_ = await pictures(fitted.printed.pdf, WIDTH)
        (folder / f"{style}.webp").write_bytes(_small(first))


def _small(png: bytes) -> bytes:
    """Type on white stays sharp this way, in a third of the size."""
    into = BytesIO()
    with Image.open(BytesIO(png)) as picture:
        picture.convert("RGB").save(into, "WEBP", lossless=True, quality=100, method=6)
    return into.getvalue()


if __name__ == "__main__":
    into = Path(sys.argv[1])
    into.mkdir(parents=True, exist_ok=True)
    asyncio.run(make(into))
