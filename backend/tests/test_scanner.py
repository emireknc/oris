import io

import cv2
import numpy as np
import pytest
from PIL import Image

from app.scanner import MAX_BYTES, ScanError, decode_upload, draw_sheets, read_sheet, sheets_to_pdf
from app.scanner_eval import DISTORTIONS, make_photo

NAMES = [f"SIM-{i:03d}" for i in range(1, 61)]


@pytest.mark.parametrize("condition", DISTORTIONS)
def test_reads_generated_sheets(condition):
    rng = np.random.default_rng(7)
    signed = rng.random(60) < 0.7
    sheet = read_sheet(make_photo(signed, NAMES, 6, condition, rng), 6, 60)
    decided = [(box.status == "signed", truth) for box, truth in zip(sheet.boxes, signed, strict=True)
               if box.status != "uncertain"]  # fmt: skip
    assert len(decided) >= 54
    assert all(found == truth for found, truth in decided)


def test_upside_down_photo_keeps_the_order():
    signed = np.zeros(60, dtype=bool)
    signed[[0, 31]] = True
    photo = make_photo(signed, NAMES, 6, "flat", np.random.default_rng(1))
    sheet = read_sheet(cv2.rotate(photo, cv2.ROTATE_180), 6, 60)
    assert [box.number for box in sheet.boxes if box.status == "signed"] == [1, 32]


def test_second_page_continues_the_numbers():
    pages = draw_sheets("Ders", 4, [f"S{i}" for i in range(70)])
    assert len(pages) == 2
    sheet = read_sheet(np.array(pages[1]), 4, 70)
    assert (sheet.page, [box.number for box in sheet.boxes]) == (1, list(range(61, 71)))
    assert {box.status for box in sheet.boxes} == {"empty"}


def test_a_faint_mark_is_left_to_the_lecturer():
    page = np.array(draw_sheets("Ders", 4, NAMES)[0])
    cv2.line(page, (420, 265), (470, 265), 90, 3)
    assert read_sheet(page, 4, 60).boxes[0].status == "uncertain"


def test_wrong_week_and_missing_markers_are_refused():
    page = np.array(draw_sheets("Ders", 4, NAMES)[0])
    with pytest.raises(ScanError, match="4. haftaya ait"):
        read_sheet(page, 5, 60)
    with pytest.raises(ScanError, match="Köşe işaretleri"):
        read_sheet(np.full((800, 600), 255, np.uint8), 4, 60)


def test_uploads_are_checked():
    png = io.BytesIO()
    Image.new("L", (50, 40), 255).save(png, "PNG")
    assert decode_upload(png.getvalue()).shape == (40, 50)
    gif = io.BytesIO()
    Image.new("L", (50, 40)).save(gif, "GIF")
    huge = io.BytesIO()
    Image.new("1", (8000, 6000)).save(huge, "PNG")
    broken = png.getvalue()[:40]
    for data in (b"", b"<script>", gif.getvalue(), broken, huge.getvalue(), b"0" * (MAX_BYTES + 1)):
        with pytest.raises(ScanError):
            decode_upload(data)


def test_pdf():
    assert sheets_to_pdf(draw_sheets("Örnek Ders", 4, NAMES)).startswith(b"%PDF")
