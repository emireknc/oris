"""Test the scanner on GENERATED sheets. The results are synthetic, not measurements of real photos."""

import cv2
import numpy as np

from app.scanner import HEIGHT, PER_PAGE, WIDTH, ScanError, _box, draw_sheets, read_sheet

DISTORTIONS = ("flat", "rotation", "perspective", "shadow", "noise", "blur", "combined")
# Harder content, photographed under the "combined" distortion.
HARD = ("small_signatures", "stray_marks")


def sign(page: np.ndarray, position: int, rng: np.random.Generator, size=(70, 260)) -> None:
    """Draw a random scribble with a pen of random darkness and width."""
    left, top, right, bottom = _box(position)
    width = rng.uniform(*size)
    start = rng.uniform(left + 20, right - width - 20)
    points = np.column_stack(
        [
            np.sort(start + rng.uniform(0, width, 12)) + rng.normal(0, 8, 12),
            (top + bottom) / 2 + rng.uniform(-18, 18, 12),
        ]
    )
    t = np.linspace(0, 11, 120)
    curve = np.column_stack([np.interp(t, range(12), points[:, i]) for i in (0, 1)])
    curve = cv2.blur(curve, (1, 9)).astype(np.int32)
    colour, thickness = int(rng.integers(20, 130)), int(rng.integers(2, 5))
    cv2.polylines(page, [curve.reshape(-1, 1, 2)], False, colour, thickness, cv2.LINE_AA)


def stray_mark(page: np.ndarray, position: int, rng: np.random.Generator) -> None:
    """A slip of the pen in the box of an absent student."""
    left, top, right, bottom = _box(position)
    x, y = int(rng.integers(left + 30, right - 80)), int(rng.integers(top + 14, bottom - 14))
    end = (x + int(rng.integers(5, 45)), y + int(rng.integers(-6, 7)))
    cv2.line(page, (x, y), end, int(rng.integers(20, 130)), int(rng.integers(2, 4)), cv2.LINE_AA)


def dirty(page: np.ndarray, rng: np.random.Generator) -> None:
    for _ in range(40):
        centre = (int(rng.integers(0, WIDTH)), int(rng.integers(0, HEIGHT)))
        cv2.circle(page, centre, int(rng.integers(1, 3)), int(rng.integers(60, 180)), -1)


def distort(page: np.ndarray, condition: str, rng: np.random.Generator) -> np.ndarray:
    """Place the page on a darker desk and apply the named distortion."""
    combined = condition == "combined" or condition in HARD
    pad = 220
    canvas = (WIDTH + 2 * pad, HEIGHT + 2 * pad)
    corners = np.float32([[0, 0], [WIDTH, 0], [WIDTH, HEIGHT], [0, HEIGHT]])
    target = corners + pad
    if condition == "rotation" or combined:
        angle = np.radians(rng.uniform(-8, 8) if combined else rng.uniform(-12, 12))
        turn = np.float32([[np.cos(angle), -np.sin(angle)], [np.sin(angle), np.cos(angle)]])
        middle = np.float32(canvas) / 2
        target = ((target - middle) * 0.92) @ turn.T + middle
    if condition == "perspective" or combined:
        target = target + rng.uniform(-90, 90, (4, 2)) * (0.6 if combined else 1)
    transform = cv2.getPerspectiveTransform(corners, np.float32(target))
    photo = cv2.warpPerspective(page, transform, canvas, flags=cv2.INTER_AREA, borderValue=110)
    photo = photo.astype(np.float32)
    if condition == "shadow" or combined:
        y, x = np.mgrid[0 : canvas[1], 0 : canvas[0]].astype(np.float32)
        angle = rng.uniform(0, 2 * np.pi)
        edge = np.cos(angle) * (x - canvas[0] / 2) + np.sin(angle) * (y - canvas[1] / 2)
        photo *= 1 - rng.uniform(0.35, 0.6) / (1 + np.exp(-edge / rng.uniform(15, 120)))
    if condition == "blur" or combined:
        photo = cv2.GaussianBlur(photo, (0, 0), rng.uniform(0.8, 1.2) if combined else rng.uniform(1, 2))
    if condition == "noise" or combined:
        photo += rng.normal(0, rng.uniform(5, 10) if combined else rng.uniform(8, 16), photo.shape)
    photo = np.clip(photo, 0, 255).astype(np.uint8)
    jpeg = cv2.imencode(".jpg", photo, [cv2.IMWRITE_JPEG_QUALITY, int(rng.integers(60, 90))])[1]
    return cv2.imdecode(jpeg, cv2.IMREAD_GRAYSCALE)


def make_photo(
    signed: np.ndarray, names: list[str], week: int, condition: str, rng, title: str = "Test", stray: int = 0
) -> np.ndarray:
    page = np.array(draw_sheets(title, week, names)[0])
    for position in np.flatnonzero(signed):
        sign(page, int(position), rng, (25, 70) if condition == "small_signatures" else (70, 260))
    unsigned = np.flatnonzero(~signed)
    for position in unsigned if condition == "stray_marks" else unsigned[:stray]:
        stray_mark(page, int(position), rng)
    dirty(page, rng)
    return distort(page, condition, rng)


def evaluate(sheets: int = 20, seed: int = 2026) -> dict:
    results = {}
    for number, condition in enumerate(DISTORTIONS + HARD):
        rng = np.random.default_rng([seed, number])
        counts = dict.fromkeys(("boxes", "correct", "wrong_signed", "wrong_empty", "uncertain"), 0)
        unreadable = 0
        for _ in range(sheets):
            signed = rng.random(PER_PAGE) < 0.75
            photo = make_photo(signed, [f"T-{i:03d}" for i in range(PER_PAGE)], 5, condition, rng)
            try:
                sheet = read_sheet(photo, 5, PER_PAGE)
            except ScanError:
                unreadable += 1
                continue
            for box, truth in zip(sheet.boxes, signed, strict=True):
                counts["boxes"] += 1
                if box.status == "uncertain":
                    counts["uncertain"] += 1
                elif (box.status == "signed") == truth:
                    counts["correct"] += 1
                else:
                    counts["wrong_signed" if box.status == "signed" else "wrong_empty"] += 1
        decided = counts["boxes"] - counts["uncertain"]
        results[condition] = {
            "sheets": sheets,
            "unreadable_sheets": unreadable,
            **counts,
            "accuracy_of_decided": round(counts["correct"] / decided, 4) if decided else None,
            "uncertain_share": round(counts["uncertain"] / counts["boxes"], 4) if counts["boxes"] else None,
        }
    return {"data": "SYNTHETIC: generated sheets, not real photos", "seed": seed, "conditions": results}
