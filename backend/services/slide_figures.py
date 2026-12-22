"""Find figures in the rendered source, including groups of PowerPoint vector shapes."""
from collections import Counter
from dataclasses import dataclass
import logging
import math
from pathlib import Path

import numpy as np
from PIL import Image
import pypdfium2 as pdfium
from pypdfium2 import raw

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Figure:
    path: Path
    credit: str
    box: tuple = ()
    page: int = 0
    source: str = "slide"


def _quantize(box, step=12):
    return tuple(round(v / step) for v in box)


def _edge_count(box, margin=14):
    x, y, r, b = box
    return int(x <= margin) + int(r >= 1000 - margin) + int(y <= margin) + int(b >= 1000 - margin)


def _objects(page):
    # Normalized top-left coordinates. The raster below is the original page
    # render, so labels, fills, arrows and overlaid paths remain together.
    if page.get_rotation() != 0:
        return []
    width, height = page.get_size()
    result = []
    for obj in page.get_objects(max_depth=1):
        if obj.type not in (raw.FPDF_PAGEOBJ_PATH, raw.FPDF_PAGEOBJ_TEXT, raw.FPDF_PAGEOBJ_IMAGE):
            continue
        x, bottom, right, top = obj.get_bounds()
        values = (x/width, 1-top/height, right/width, 1-bottom/height)
        if not all(math.isfinite(v) for v in values):
            continue
        box = tuple(round(max(0, min(1, v))*1000) for v in values)
        if box[2] > box[0] and box[3] > box[1]:
            result.append((obj.type, box))
        if len(result) >= 4000:
            break
    return result


def _union(a, b):
    return min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])


def _near(a, b, pad):
    return (a[0] <= b[2]+pad and a[2]+pad >= b[0] and
            a[1] <= b[3]+pad and a[3]+pad >= b[1])


def _groups(paths):
    groups = []
    for box in paths:
        count = 1
        for pos in range(len(groups)-1, -1, -1):
            other, n = groups[pos]
            if _near(box, other, 10):
                box = _union(box, other)
                count += n
                groups.pop(pos)
        groups.append((box, count))
    return groups


def _page_parts(objects, frequency, pages):
    paths, pictures, labels = [], [], []
    for kind, box in objects:
        x, y, r, b = box
        w, h = r-x, b-y
        if kind == raw.FPDF_PAGEOBJ_TEXT:
            if w < 190 and h < 76:
                labels.append(box)
            continue
        if w > 905 or h > 845 or (w*h > 590000):
            continue
        edges = _edge_count(box)
        repeats = frequency[kind, _quantize(box)]
        if pages >= 4 and repeats >= max(4, pages*.4):
            continue  # recurring layout ornaments
        if pages >= 3 and edges >= 1 and repeats >= 2:
            continue  # repeated edge-touching template tiles or ribbons
        if kind == raw.FPDF_PAGEOBJ_IMAGE:
            if w < 130 or h < 120:
                continue
            if edges >= 2 and min(w, h) < 350:
                continue  # corner/border template slices
            if edges >= 1 and (w > h * 4.5 or h > w * 4.5):
                continue  # thin edge strips
            pictures.append(box)
        elif max(w, h) >= 32 and not (min(w, h) < 10 and max(w, h) > 760):
            paths.append(box)
    return _groups(paths), pictures, labels


def _regions(objects, frequency, pages, group_frequency=None):
    groups, pictures, labels = _page_parts(objects, frequency, pages)
    group_frequency = group_frequency or Counter()
    candidates = []
    for box, count in groups:
        x, y, r, b = box
        w, h = r-x, b-y
        if w < 92 or h < 85 or w*h > 540000 or count < 2:
            continue
        edges = _edge_count(box)
        # Discard repeated slide-master ornaments and edge-touching template trims/frames.
        if pages >= 3 and group_frequency[_quantize(box)] >= 2:
            continue
        if edges >= 1 and (count < 6 or min(w, h) < 160):
            continue
        if (x < 12 or r > 988) and (y < 12 or b > 988) and w*h < 65000:
            continue
        # A timeline's dates, callouts or a labelled object may sit apart
        # from its main drawing. Keep nearby short labels but not paragraphs.
        region = box
        for label in labels:
            if _near(box, label, 70 if w > 600 else 27):
                region = _union(region, label)
        if w > 600:
            for label in labels:
                if _near(region, label, 20):
                    region = _union(region, label)
        for other, n in groups:
            if (n == 1 and other[3]-other[1] > 350 and other[2]-other[0] > 45
                    and _near(region, other, 65) and _near(box, other, 175)):
                region = _union(region, other)
        candidates.append(region)
    candidates.extend(pictures)
    # Keep separate panels separate, in reading order.
    return sorted(set(candidates), key=lambda b: (b[1]//80, b[0]))[:6]


def _crop(page, box):
    x, y, r, b = box
    xy = (max(x-10, 0), max(y-11, 0), min(r+10, 1000), min(b+11, 1000))
    pixels = tuple(round(f*d/1000) for d, f in zip(page.size*2, xy))
    crop = page.crop(pixels).convert("RGB")
    if min(crop.size) < 74 or max(crop.size) < 155:
        return None
    a = np.asarray(crop.convert("L"), dtype=np.int16)
    # Require actual sharp edges, not a low-contrast backdrop or a blurred patch.
    if (np.count_nonzero(abs(np.diff(a, axis=0)) > 28)
            + np.count_nonzero(abs(np.diff(a, axis=1)) > 28)) < max(90, a.size*.003):
        return None
    return crop, pixels


def extract_deck(source, count):
    """Run PDFium serially before chapter workers start, with no provider calls."""
    job = source.parent
    folder = job / "figures"
    slides = {}
    pages = []
    try:
        with pdfium.PdfDocument(source.with_suffix(".pdf")) as doc:
            for i in range(min(count, len(doc))):
                page = doc[i]
                try:
                    pages.append(_objects(page))
                finally:
                    page.close()
    except (OSError, ValueError, RuntimeError, pdfium.PdfiumError):
        log.warning("Source figure detection unavailable. Keeping the lesson usable.")
        return slides
    frequency = Counter(
        (kind, _quantize(box))
        for objects in pages
        for kind, box in {(k, b) for k, b in objects if k != raw.FPDF_PAGEOBJ_TEXT}
    )
    group_frequency = Counter()
    for objects in pages:
        groups, _, _ = _page_parts(objects, frequency, len(pages))
        for qbox in {_quantize(box) for box, _ in groups}:
            group_frequency[qbox] += 1
    folder.mkdir(exist_ok=True)
    for stale in folder.glob("slide_*.png"):
        stale.unlink(missing_ok=True)
    for i, objects in enumerate(pages, 1):
        boxes = _regions(objects, frequency, len(pages), group_frequency)
        if not boxes:
            continue
        try:
            with Image.open(job / "slides" / f"slide_{i}.png") as page:
                for box in boxes:
                    cropped = _crop(page, box)
                    if not cropped:
                        continue
                    crop, pixels = cropped
                    items = slides.setdefault(i, [])
                    path = folder / f"slide_{i:02}_{len(items)+1}.png"
                    crop.save(path, compress_level=2)
                    items.append(Figure(path, f"Slide {i}", pixels, i, "slide"))
        except (OSError, ValueError, Image.DecompressionBombError):
            log.warning("Skipped unreadable source figure on page %d", i)
    return slides
