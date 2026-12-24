"""app/static/dots.js: decimal points put back from the picture of a scan.

The script runs in the visitor's browser, so these tests run it in Node with
the same inputs the scan page gives it: a Tesseract word and the page pixels.
The real crops in tests/data/dots come from Labby's own pictures of two
made-up scans, and "text" is what Tesseract read in each.
"""
import base64
import copy
import json
import shutil
import subprocess
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "app" / "static" / "dots.js"
DATA = ROOT / "tests" / "data" / "dots"
CASES = json.loads((DATA / "words.json").read_text())

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="needs Node to run browser code")

RUNNER = r"""
const dots = require(process.argv[1]);
let input = '';
process.stdin.on('data', c => input += c);
process.stdin.on('end', () => {
  const out = JSON.parse(input).map(c => {
    const grey = Buffer.from(c.grey, 'base64'), W = c.width, H = c.height;
    const read = (x, y, w, h) => {
      const data = new Uint8ClampedArray(w * h * 4);   // transparent, like getImageData off the page
      for (let j = 0; j < h; j++) for (let i = 0; i < w; i++) {
        const X = x + i, Y = y + j, o = (j * w + i) * 4;
        if (X < 0 || Y < 0 || X >= W || Y >= H) continue;
        data[o] = data[o + 1] = data[o + 2] = grey[Y * W + X]; data[o + 3] = 255;
      }
      return {data, width: w, height: h};
    };
    return dots.fix({text: c.text, bbox: c.bbox, symbols: c.symbols}, read);
  });
  process.stdout.write(JSON.stringify(out));
});
"""


def fix(*words: tuple[dict, Image.Image]) -> list[str]:
    """Run dots.js on each (word, picture) pair and return the texts it gives back."""
    payload = [{**word, "width": img.width, "height": img.height,
                "grey": base64.b64encode(img.convert("L").tobytes()).decode()} for word, img in words]
    done = subprocess.run(["node", "-e", RUNNER, str(SCRIPT)], input=json.dumps(payload),
                          capture_output=True, text=True, timeout=60, check=True)
    return json.loads(done.stdout)


def crop(case: dict) -> Image.Image:
    return Image.open(DATA / f"{case['name']}.png")


@pytest.mark.parametrize("case", CASES, ids=[c["name"] for c in CASES])
def test_real_scan_words(case):
    assert fix((case, crop(case))) == [case["expect"]], case["why"]


def test_all_real_words_in_one_run():
    assert fix(*[(c, crop(c)) for c in CASES]) == [c["expect"] for c in CASES]


@pytest.mark.parametrize("name", ["wbc-value", "wbc-upper"])
def test_a_comma_folded_into_a_digit_never_becomes_a_point(name):
    """Pretend Tesseract missed the comma in 7,200 and 10,000, as it misses points."""
    case = copy.deepcopy(next(c for c in CASES if c["name"] == name))
    k = next(i for i, s in enumerate(case["symbols"]) if s["text"] == ",")
    comma = case["symbols"].pop(k)
    case["symbols"][k - 1]["bbox"]["x1"] = comma["bbox"]["x1"]
    case["text"] = case["text"].replace(",", "")
    assert fix((case, crop(case))) == [case["text"]]


# Drawn cases: digits as solid bars 18 px wide and 32 px tall, baseline at y 56.

def drawn(marks: list[tuple[int, int, int, int]], digits: int = 2) -> tuple[dict, Image.Image]:
    img = Image.new("L", (40 + digits * 30, 90), 255)
    pen = ImageDraw.Draw(img)
    symbols = []
    for k in range(digits):
        x = 20 + k * 30
        pen.rectangle((x, 24, x + 17, 56), fill=0)
        symbols.append({"text": str(4 + k), "bbox": {"x0": x, "y0": 24, "x1": x + 18, "y1": 57}})
    for box in marks:
        pen.rectangle(box, fill=0)
    text = "".join(s["text"] for s in symbols)
    word = {"text": text, "bbox": {"x0": 20, "y0": 24, "x1": 20 + digits * 30, "y1": 57}, "symbols": symbols}
    return word, img


def test_a_dot_on_the_baseline_between_digits_is_put_back():
    assert fix(drawn([(42, 52, 46, 56)])) == ["4.5"]


def test_a_dot_inside_the_next_digits_box_is_put_back():
    word, img = drawn([(42, 52, 46, 56)])
    word["symbols"][1]["bbox"]["x0"] = 42
    assert fix((word, img)) == ["4.5"]


def test_a_raised_dot_is_not_a_decimal_point():
    assert fix(drawn([(42, 36, 46, 40)])) == ["45"]


def test_a_mark_hanging_below_the_baseline_is_not_a_decimal_point():
    assert fix(drawn([(42, 52, 46, 64)])) == ["45"]


def test_a_speck_of_dust_is_not_a_decimal_point():
    assert fix(drawn([(44, 55, 44, 55)])) == ["45"]


def test_a_mark_too_big_for_a_point_is_not_a_decimal_point():
    assert fix(drawn([(41, 44, 47, 56)])) == ["45"]


def test_two_places_a_point_could_go_leaves_the_number_as_read():
    assert fix(drawn([(42, 52, 46, 56), (72, 52, 76, 56)], digits=3)) == ["456"]


def test_a_blank_picture_changes_nothing():
    word, _ = drawn([])
    assert fix((word, Image.new("L", (100, 90), 255))) == ["45"]


def test_symbols_that_do_not_spell_the_word_change_nothing():
    word, img = drawn([(42, 52, 46, 56)])
    word["text"] = "46"
    assert fix((word, img)) == ["46"]


def test_the_scan_page_loads_the_script_before_using_it():
    page = (ROOT / "app" / "templates" / "scan.html").read_text()
    assert page.index('src="/static/dots.js"') < page.index("LabbyDots.fix(")
