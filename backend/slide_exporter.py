"""Convert one deck in a private workspace, then render bounded RGB slides."""
import logging
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from tempfile import TemporaryDirectory

from filelock import FileLock, Timeout
import pypdfium2 as pdfium

import config
from services.usage import ServiceError

logger = logging.getLogger("uvicorn.error")
OFFICE_TIMEOUT = 180


def find_office():
    candidates = [config.SOFFICE, config.BASE_DIR.parent / ".tools/LibreOffice/program/soffice.com",
                  config.BASE_DIR.parent / ".tools/LibreOffice/program/soffice.exe",
                  shutil.which("soffice"), shutil.which("libreoffice"),
                  "/Applications/LibreOffice.app/Contents/MacOS/soffice"]
    for variable in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
        if root := os.getenv(variable):
            candidates.extend(Path(root) / "LibreOffice/program" / binary
                              for binary in ("soffice.com", "soffice.exe"))
    return next((str(path) for path in candidates if path and Path(path).is_file()), None)


def convert_deck(source: Path):
    if source.suffix == ".pdf":
        return source
    office = find_office()
    if not office:
        raise ServiceError("PowerPoint conversion needs LibreOffice. Export your deck to PDF and upload it instead.", 503)
    source = source.resolve()
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    env = {k: v for k, v in os.environ.items()
           if not k.upper().endswith("_API_KEY") and k.upper() != "SAL_USE_VCLPLUGIN"}
    env.update({"SAL_DISABLE_OPENCL": "1", "SAL_DISABLESKIA": "1"})
    if sys.platform.startswith("linux"):
        env["SAL_USE_VCLPLUGIN"] = "svp"
    try:
        # The upload already owns the render lock. Don't wait another three minutes
        # if a separate conversion is still using Office.
        lock = FileLock(str(config.DATA_DIR / "office.lock")).acquire(timeout=0)
    except Timeout:
        raise ServiceError("LibreOffice is busy converting another file. Please retry shortly.", 409) from None
    with lock, TemporaryDirectory(
            dir=source.parent, ignore_cleanup_errors=True) as profiles:
        # Never inherit a locked or damaged profile from another upload.
        profile = (Path(profiles) / "first").as_uri()
        retry_profile = (Path(profiles) / "retry").as_uri()
        for attempt in (1, 2):
            start = time.monotonic()
            try:
                # Keep partial PDFs from a crashed process out of subsequent attempts.
                with TemporaryDirectory(dir=source.parent, ignore_cleanup_errors=True) as output:
                    result = subprocess.run(
                        [office, "-env:UserInstallation=" + profile, "--headless", "--norestore",
                         "--nofirststartwizard", "--convert-to", "pdf:impress_pdf_Export",
                         "--outdir", output, str(source)],
                        capture_output=True, timeout=OFFICE_TIMEOUT, env=env)
                    code = result.returncode
                    pdf = Path(output) / source.with_suffix(".pdf").name
                    if code == 0 and pdf.is_file() and pdf.stat().st_size:
                        with pdfium.PdfDocument(pdf) as document:
                            pages = len(document)
                        if pages:
                            return pdf.replace(source.with_suffix(".pdf"))
                    reason = f"exit code {code} (0x{code & 0xffffffff:08X})"
                    if not code:
                        reason += ", no usable PDF produced"
                    elif code != 81:
                        profile = retry_profile
            except subprocess.TimeoutExpired:
                logger.error("LibreOffice attempt %d timed out after %ds", attempt, OFFICE_TIMEOUT)
                if attempt == 2:
                    raise ServiceError("LibreOffice timed out again after an automatic retry. Try exporting the deck as PDF.", 504) from None
                profile = retry_profile
                reason = "conversion timed out"
            except pdfium.PdfiumError:
                reason = "output PDF could not be opened"
            except OSError as exc:
                logger.error("LibreOffice attempt %d: %s, OS error %s", attempt,
                             type(exc).__name__, getattr(exc, "winerror", None) or exc.errno)
                raise ServiceError("Could not run LibreOffice or access its conversion files. Check the server console.", 503) from None
            logger.warning("LibreOffice attempt %d/2 failed after %.1fs: %s. %s",
                           attempt, time.monotonic() - start, reason,
                           "Retrying once" if attempt == 1 else "Stopping")
            if attempt == 1:
                time.sleep(1)
    raise ServiceError("LibreOffice failed twice. Check the server console for details or upload a PDF.", 422)


def export_slides(source: Path):
    pdf = convert_deck(source)
    folder = source.parent / "slides"
    folder.mkdir(exist_ok=True)
    try:
        with pdfium.PdfDocument(pdf) as document:
            count = len(document)
            if count < 1:
                raise ServiceError("The presentation has no slides.", 422)
            if count > config.MAX_SLIDES:
                raise ServiceError(f"Too many slides ({count}). Maximum input is {config.MAX_SLIDES} slides. Please split the file.", 422)
            for index in range(count):
                page = document[index]
                try:
                    width, height = page.get_size()
                    if not all(math.isfinite(n) and n > 0 for n in (width, height)):
                        raise ValueError()
                    bitmap = page.render(scale=min(150 / 72, 1440 / max(width, height)))
                    try:
                        image = bitmap.to_pil().convert("RGB")
                        # H.264 players require even dimensions.
                        w, h = image.size
                        image = image.crop((0, 0, w + w % 2, h + h % 2))
                        image.save(folder / f"slide_{index + 1}.png", compress_level=1)
                    finally:
                        bitmap.close()
                finally:
                    page.close()
            return count
    except (pdfium.PdfiumError, ValueError, OverflowError, OSError):
        raise ServiceError("Unable to render the file. Use an unlocked PDF or valid PowerPoint deck.", 422) from None
