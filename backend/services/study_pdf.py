"""Printable A4 revision notes using the same fonts and PDF engine as the lesson renderer."""
import ctypes as ct
from io import BytesIO
from pathlib import Path
from threading import Lock
import re

import pypdfium2 as pdf
from pypdfium2 import raw
from services.notes_video import font
from services.usage import ServiceError

INK = (24, 46, 64)
TEAL = (0, 109, 104)
MUTED = (68, 91, 111)
_LOCK = Lock()


def blocks(notes):
    yield notes["title"], "title"
    yield notes["definition"], "body"
    yield "Key points", "heading"
    for point in notes["key_points"]:
        yield "-  " + point, "body"
    for i, step in enumerate(notes["steps"], 1):
        yield f'{i}.  {step["heading"]}', "heading"
        yield step["note"], "body"
        if step["values"]:
            yield "   ".join(map(str, step["values"])), "board"
        yield step["board"], "board"
        yield step["narration"], "body"
    for field, title in (("equation_text", "Equation"), ("code_snippet", "Code"),
                         ("table_data", "Table"), ("chart_description", "Chart"),
                         ("diagram_description", "Diagram"), ("image_reading", "Image notes")):
        if notes.get(field):
            yield title, "heading"
            yield notes[field], "board" if field in ("code_snippet", "table_data") else "body"


def wrap(text, size, face):
    metrics = font(size * 4, face)
    for paragraph in text.expandtabs(4).splitlines():
        line = ""
        for piece in re.findall(r"\s+|\S+", paragraph):
            if line and metrics.getlength(line + piece) > 1950:
                yield line.rstrip()
                line = ""
                if piece.isspace():
                    continue
            while len(piece) > 1 and metrics.getlength(piece[:150]) > 1950:
                low, high = 1, min(150, len(piece))
                while low + 1 < high:
                    mid = (low + high) // 2
                    if metrics.getlength(piece[:mid]) <= 1950:
                        low = mid
                    else:
                        high = mid
                yield piece[:low]
                piece = piece[low:]
            line += piece
        yield line.rstrip()


def study_pdf(slides):
    with _LOCK, pdf.PdfDocument.new() as doc:
        fonts = {}
        output = BytesIO()

        def write(text, x, y, size, face, color):
            if not text:
                return
            if face not in fonts:
                path = getattr(font(12, face), "path", None)
                if not path:
                    raise ServiceError("Install DejaVu Sans fonts to export notes.", 503)
                data = Path(path).read_bytes()
                buf = (ct.c_ubyte * len(data)).from_buffer_copy(data)
                fonts[face] = raw.FPDFText_LoadFont(doc, buf, len(data), raw.FPDF_FONT_TRUETYPE, 1)
                if not fonts[face]:
                    raise ServiceError("Could not load the notes font.", 503)
            obj = raw.FPDFPageObj_CreateTextObj(doc, fonts[face], size)
            encoded = text.encode("utf-16-le") + b"\0\0"
            raw.FPDFText_SetText(obj, (ct.c_ushort * (len(encoded)//2)).from_buffer_copy(encoded))
            raw.FPDFPageObj_SetFillColor(obj, *color, 255)
            raw.FPDFPageObj_Transform(obj, 1, 0, 0, 1, x, y)
            raw.FPDFPage_InsertObject(page, obj)

        styles = {"title": (23, "bold", INK, 30), "heading": (14, "bold", TEAL, 20),
                  "board": (11, "mono", TEAL, 16), "body": (11, "normal", INK, 16)}
        try:
            for number, notes in slides:
                page = None
                y = 0
                for text, style in blocks(notes):
                    size, face, color, leading = styles[style]
                    y -= 12 if style == "heading" else 5
                    for line in wrap(text, size, face):
                        if y < (110 if style in ("heading", "title") else 62):
                            if page is not None:
                                page.gen_content()
                                page.close()
                            page = doc.new_page(595, 842)
                            write("StudySync    /    STUDY NOTES", 50, 795, 10, "bold", TEAL)
                            write(f"SLIDE  {number}", 480, 795, 10, "bold", MUTED)
                            write(f"StudySync     /     {len(doc)}", 50, 32, 9, "normal", MUTED)
                            y = 750
                        write(line, 56 if style == "board" else 50, y, size, face, color)
                        y -= leading
                page.gen_content()
                page.close()
            doc.save(output)
        finally:
            for handle in fonts.values():
                if handle:
                    raw.FPDFFont_Close(handle)
        return output.getvalue()
