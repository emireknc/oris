"""Attendance sheet: print it, then read a photo or scan of it.

The sheet has an ArUco marker in each corner. The markers give the position, the rotation, the week and the
page. After straightening the page we measure how much ink each signature box contains.

It only detects that a box contains ink. It does not read handwriting or check whose signature it is.
"""

import io
from dataclasses import dataclass

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont, UnidentifiedImageError

WIDTH, HEIGHT = 1654, 2339  # A4 at 200 dpi
MARGIN, MARKER = 60, 110
ROWS, COLUMNS = 30, 2
TOP, ROW_HEIGHT = 240, 62
COLUMN_WIDTH = (WIDTH - 2 * MARGIN) // COLUMNS
NAME_WIDTH = 230
PER_PAGE = ROWS * COLUMNS
MAX_PAGES = 4

MAX_BYTES = 10 * 1024 * 1024
MAX_PIXELS = 40_000_000

# Share of dark pixels inside a box. Between the two limits the lecturer decides.
EMPTY_BELOW, SIGNED_ABOVE = 0.004, 0.018
INK_BELOW = 0.75  # pixel brightness relative to the paper around it
MIN_SPECK = 25  # smaller dark spots, in pixels, are treated as dust

_DICTIONARY = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_250)
_FONTS = ("arial.ttf", "DejaVuSans.ttf", "LiberationSans-Regular.ttf", "Arial Unicode.ttf")


class ScanError(ValueError):
    """The message is shown to the user, so it is in Turkish."""


@dataclass
class Box:
    number: int  # position on the whole roster, starting at 1
    ink: float
    status: str  # "signed", "empty" or "uncertain"
    crop: bytes | None = None  # JPEG of an uncertain box, to help the lecturer decide


@dataclass
class Sheet:
    week: int
    page: int
    boxes: list[Box]


def _marker_id(week: int, page: int, corner: int) -> int:
    return corner + 4 * (page + MAX_PAGES * week)


def _marker_corners(corner: int) -> np.ndarray:
    """Corner points of one marker on the straight page: 0 top left, then clockwise."""
    x = MARGIN if corner in (0, 3) else WIDTH - MARGIN - MARKER
    y = MARGIN if corner in (0, 1) else HEIGHT - MARGIN - MARKER
    return np.float32([[x, y], [x + MARKER, y], [x + MARKER, y + MARKER], [x, y + MARKER]])


def _box(position: int) -> tuple[int, int, int, int]:
    column, row = divmod(position, ROWS)
    left = MARGIN + column * COLUMN_WIDTH + NAME_WIDTH
    top = TOP + row * ROW_HEIGHT
    return left, top, left + COLUMN_WIDTH - NAME_WIDTH - 30, top + ROW_HEIGHT - 8


def _font(size: int) -> ImageFont.FreeTypeFont:
    for name in _FONTS:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    raise RuntimeError(f"No font with Turkish characters found. Install one of: {', '.join(_FONTS)}")


def draw_sheets(title: str, week: int, names: list[str]) -> list[Image.Image]:
    """One image per page, with the students in the given order."""
    if not 0 < len(names) <= PER_PAGE * MAX_PAGES:
        raise ValueError(f"A roster needs 1 to {PER_PAGE * MAX_PAGES} students")
    pages = []
    for page, start in enumerate(range(0, len(names), PER_PAGE)):
        image = Image.new("L", (WIDTH, HEIGHT), 255)
        draw = ImageDraw.Draw(image)
        for corner in range(4):
            marker = cv2.aruco.generateImageMarker(_DICTIONARY, _marker_id(week, page, corner), MARKER)
            image.paste(Image.fromarray(marker), tuple(int(v) for v in _marker_corners(corner)[0]))
        draw.text((WIDTH / 2, 85), title, font=_font(34), fill=0, anchor="mm")
        subtitle = f"Yoklama listesi · {week}. hafta · Sayfa {page + 1}"
        draw.text((WIDTH / 2, 135), subtitle, font=_font(28), fill=0, anchor="mm")
        hint = "Katılan öğrenci kendi kutusunu imzalar. Köşe işaretlerini kapatmayınız."
        draw.text((WIDTH / 2, 190), hint, font=_font(22), fill=60, anchor="mm")
        for position, name in enumerate(names[start : start + PER_PAGE]):
            left, top, right, bottom = _box(position)
            label = f"{start + position + 1}. {name}"
            draw.text((left - NAME_WIDTH + 5, (top + bottom) / 2), label, font=_font(26), fill=0, anchor="lm")
            draw.rectangle((left, top, right, bottom), outline=0, width=2)
        pages.append(image)
    return pages


def sheets_to_pdf(pages: list[Image.Image]) -> bytes:
    out = io.BytesIO()
    pages[0].save(out, "PDF", resolution=200, save_all=True, append_images=pages[1:])
    return out.getvalue()


def decode_upload(data: bytes) -> np.ndarray:
    """Check size, type and dimensions before decoding the pixels."""
    if len(data) > MAX_BYTES:
        raise ScanError("Dosya çok büyük. En fazla 10 MB olabilir.")
    try:
        with Image.open(io.BytesIO(data), formats=("JPEG", "PNG")) as image:
            if image.width * image.height > MAX_PIXELS:
                raise ScanError("Görüntünün çözünürlüğü çok yüksek. En fazla 40 megapiksel olabilir.")
            return np.asarray(image.convert("L"))
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, SyntaxError) as error:
        raise ScanError("Dosya okunamadı. JPEG veya PNG biçiminde bir görüntü yükleyin.") from error


def read_sheet(gray: np.ndarray, week: int, students: int) -> Sheet:
    """Find the page, straighten it and classify the box of every student on it."""
    corners, ids, _ = cv2.aruco.ArucoDetector(_DICTIONARY).detectMarkers(gray)
    found = {} if ids is None else dict(zip(ids.ravel().tolist(), corners, strict=True))
    groups: dict[int, list[int]] = {}
    for marker in found:
        groups.setdefault(marker // 4, []).append(marker)
    group, markers = max(groups.items(), key=lambda item: len(item[1]), default=(0, []))
    if len(markers) < 3:
        raise ScanError("Köşe işaretleri bulunamadı. Kâğıdın tamamı görünecek şekilde yeniden çekin.")
    sheet_week, page = divmod(group, MAX_PAGES)
    if sheet_week != week:
        raise ScanError(f"Bu kâğıt {sheet_week}. haftaya ait, seçili hafta ise {week}.")
    first = page * PER_PAGE
    if first >= students:
        raise ScanError("Bu sayfa, seçili dersin listesiyle uyuşmuyor.")

    seen = np.concatenate([found[marker].reshape(4, 2) for marker in markers])
    expected = np.concatenate([_marker_corners(marker % 4) for marker in markers])
    transform, _ = cv2.findHomography(seen, expected)
    if transform is None:
        raise ScanError("Kâğıdın konumu belirlenemedi. Daha düz bir açıdan yeniden çekin.")
    straight = cv2.warpPerspective(gray, transform, (WIDTH, HEIGHT), flags=cv2.INTER_AREA, borderValue=255)
    ink = _ink_mask(straight)
    boxes = [_read_box(ink, first, position) for position in range(min(PER_PAGE, students - first))]
    for position, box in enumerate(boxes):
        if box.status == "uncertain":
            left, top, right, bottom = _box(position)
            box.crop = cv2.imencode(".jpg", straight[top:bottom, left:right])[1].tobytes()
    return Sheet(week, page, boxes)


def _ink_mask(page: np.ndarray) -> np.ndarray:
    """Dark pixels compared with the nearby paper, so that shadows do not count as ink."""
    smooth = cv2.GaussianBlur(page, (3, 3), 0)
    paper = cv2.medianBlur(cv2.dilate(smooth, np.ones((15, 15), np.uint8)), 31)
    return (smooth < INK_BELOW * paper.astype(np.float32)).astype(np.uint8)


def _read_box(ink: np.ndarray, first: int, position: int) -> Box:
    left, top, right, bottom = _box(position)
    inside = ink[top + 9 : bottom - 8, left + 10 : right - 9]  # keep clear of the printed border
    _, _, stats, _ = cv2.connectedComponentsWithStats(inside, connectivity=8)
    areas = stats[1:, cv2.CC_STAT_AREA]
    share = float(areas[areas >= MIN_SPECK].sum() / inside.size)
    status = "empty" if share < EMPTY_BELOW else "signed" if share > SIGNED_ABOVE else "uncertain"
    return Box(first + position + 1, round(share, 4), status)
