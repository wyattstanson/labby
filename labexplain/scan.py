"""Pictures of a scanned report, for OCR in the visitor's browser.

A scan has no text in it, only a picture of each page. OCR on this server would
take minutes per report, so the website sends the pages back to the browser as
pictures, reads them there, and returns the lines to `extract.read_lines`. That
holds a scanned line to exactly the same rules as a printed one, and the person
checks every number against the picture before anything is judged.

Pages are rendered rather than extracted. A scanner may store a page as several
strips, or in a format browsers cannot show, and rendering turns all of them
into one ordinary picture, the right way up.
"""
from __future__ import annotations

import io
import re
from collections import Counter
from dataclasses import dataclass

import pypdfium2 as pdfium

#: Lab reports run to a few pages. Pages past this are not read, and the page
#: says so, because each one costs the visitor's device several seconds.
MAX_SCAN_PAGES = 6

#: Pixels on the long side: 300 dots per inch on A4, what office copiers scan
#: at. Less loses the decimal points OCR most needs to see.
LONG_SIDE = 3500


#: A run of dots and whatever OCR stuck to its end: "............cccce".
_DOTS = re.compile(r"\.{3,}")
#: The small round letters OCR sees in a row of leader dots.
_ROUND = frozenset(".,:;'ceiosunmvar")


def _leader(word: str) -> bool:
    """A word OCR made out of leader dots, such as "cessmssssanminns".

    Long, only round letters, and one of them over and over. Real words that
    happen to use only those letters, like "screen" or "ammonia", are shorter
    or do not repeat a letter three times.
    """
    return (len(word) >= 8 and set(word) <= _ROUND
            and Counter(word).most_common(1)[0][1] >= 3)


def clean(text: str) -> str:
    """Strip what dotted leaders turn into under OCR, so the name is found.

    "Total Bilirubin ............cccce 0.4 mg/dL" was read as a test called
    "Total Bilirubin ............cccce", which nothing matches. Only the
    leader is removed; a misread digit is never repaired here.
    """
    kept = []
    for word in text.split():
        dots = _DOTS.search(word)
        if dots:                        # keep a number the leader ran into
            rest = word[dots.end():]
            word = word[:dots.start()] + (" " + rest if rest[:1].isdigit() else "")
        kept += [part for part in word.split() if not _leader(part)]
    return " ".join(kept)


@dataclass(frozen=True)
class Picture:
    width: int
    height: int
    jpeg: bytes


def pictures(data: bytes, password: str | None = None,
             limit: int = MAX_SCAN_PAGES) -> tuple[list[Picture], int]:
    """The first `limit` pages as greyscale JPEGs, and how many pages there are.

    `data` stays in memory, like every upload. Raises whatever pdfium raises if
    the file cannot be rendered; the caller turns that into a message.
    """
    doc = pdfium.PdfDocument(data, password=password or None)
    try:
        total = len(doc)
        out: list[Picture] = []
        for index in range(min(total, limit)):
            page = doc[index]
            try:
                width, height = page.get_size()
                scale = LONG_SIDE / max(width, height, 1.0)
                image = page.render(scale=scale, grayscale=True).to_pil()
                buffer = io.BytesIO()
                image.save(buffer, "JPEG", quality=80, optimize=True)
                out.append(Picture(image.width, image.height, buffer.getvalue()))
            finally:
                page.close()
        return out, total
    finally:
        doc.close()
