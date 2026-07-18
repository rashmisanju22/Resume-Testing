"""
pdf_parser.py
--------------
Responsible for ONE job only: reading a PDF file from disk and
returning its raw text content.

Strategy:
    1. PyMuPDF (fitz) is the PRIMARY parser - it's fast and works well
       for most PDFs.
    2. If PyMuPDF extracts fewer than MIN_WORD_COUNT words, we treat
       that as a weak/incomplete extraction and automatically retry
       with pdfplumber instead, since pdfplumber sometimes reads text
       layout differently and can pick up content PyMuPDF missed.
    3. Whichever attempt produced MORE words is kept.
    4. If even the better of those two still yields almost nothing
       (fewer than OCR_TRIGGER_WORD_COUNT words), the PDF is very
       likely a scanned image with no real text layer at all. As a
       last resort, we render every page to an image and run
       Tesseract OCR (via pytesseract) on it.

Whichever method actually produced the text we return is recorded on
self.extraction_method as one of: "fitz", "pdfplumber", "ocr", or
"failed" (nothing worked). Callers that don't care can just call
get_text() and ignore it; callers building parse-quality reporting
can read parser.extraction_method after calling get_text().
"""

import io

import pdfplumber
import fitz  # PyMuPDF

# pytesseract/Pillow are only needed for the OCR fallback. We import
# them defensively so the rest of the app still works even on a
# machine where the Tesseract OCR binary isn't installed yet - OCR
# will just be skipped and extraction_method will end up "failed"
# for scanned resumes instead of crashing the whole request.
try:
    import pytesseract
    from PIL import Image
    OCR_LIBS_AVAILABLE = True
except ImportError:
    OCR_LIBS_AVAILABLE = False


class PDFParser:
    """A small class that knows how to turn a PDF file into plain text."""

    # If PyMuPDF gives us fewer words than this, we try pdfplumber too.
    MIN_WORD_COUNT = 100

    # If even the best of (PyMuPDF, pdfplumber) gives fewer words than
    # this, we assume there's no real text layer (i.e. a scanned image)
    # and fall back to OCR. This is deliberately much lower than
    # MIN_WORD_COUNT: a messy two-column layout still yields *some*
    # readable words, a scanned image yields essentially zero.
    OCR_TRIGGER_WORD_COUNT = 20

    # Zoom factor used when rendering PDF pages to images for OCR.
    # PyMuPDF renders at 72 DPI by default, so a zoom of 2 gives us
    # ~144 DPI - a reasonable balance of OCR accuracy vs. speed.
    # Raise this (e.g. to 3 or 4) if OCR accuracy matters more than
    # runtime.
    OCR_ZOOM = 2

    def __init__(self, file_path: str):
        self.file_path = file_path
        # Which extraction method ultimately produced the returned
        # text. Set by get_text(). One of: "fitz", "pdfplumber",
        # "ocr", "failed", or None (if get_text() hasn't run yet).
        self.extraction_method = None


    def extract_text_with_pymupdf(self) -> str:
        """Primary extraction method using PyMuPDF (fitz)."""
        text_chunks = []
        try:
            with fitz.open(self.file_path) as doc:
                for page in doc:
                    text_chunks.append(page.get_text())
        except Exception:
            # If PyMuPDF fails for any reason (corrupt file, etc.),
            # just return empty text and let the fallback handle it.
            return ""
        return "\n".join(text_chunks)

    def extract_text_with_pdfplumber(self) -> str:
        """Fallback extraction method using pdfplumber."""
        text_chunks = []
        try:
            with pdfplumber.open(self.file_path) as pdf:
                for page in pdf.pages:
                    page_text = page.extract_text()
                    if page_text:
                        text_chunks.append(page_text)
        except Exception:
            return ""
        return "\n".join(text_chunks)

    def extract_text_with_ocr(self) -> str:
        """
        Last-resort extraction for scanned/image-only PDFs.

        Renders every page of the PDF to an image (using PyMuPDF's
        get_pixmap(), so we don't need a separate PDF->image library),
        then runs Tesseract OCR (via pytesseract) on each page image
        and stitches the recovered text together.

        Returns "" if the OCR libraries aren't installed, or if
        anything goes wrong (corrupt file, missing Tesseract binary,
        unreadable scan, etc.) - callers treat an empty result the
        same way as any other failed extraction attempt.
        """
        if not OCR_LIBS_AVAILABLE:
            return ""

        text_chunks = []
        try:
            with fitz.open(self.file_path) as doc:
                # A zoom matrix scales up the rendered image resolution,
                # which noticeably improves OCR accuracy over the
                # default 72 DPI render.
                zoom_matrix = fitz.Matrix(self.OCR_ZOOM, self.OCR_ZOOM)

                for page in doc:
                    pixmap = page.get_pixmap(matrix=zoom_matrix)
                    image_bytes = pixmap.tobytes("png")
                    page_image = Image.open(io.BytesIO(image_bytes))

                    page_text = pytesseract.image_to_string(page_image)
                    if page_text:
                        text_chunks.append(page_text)
        except Exception:
            # Covers: Tesseract binary not installed, corrupt PDF,
            # unreadable image data, etc. We fail soft here - the
            # caller will just see "" and mark this resume accordingly.
            return ""

        return "\n".join(text_chunks)

    def get_text(self) -> str:
        """
        Main method to call from outside this class.

        Tries PyMuPDF first. If the result looks too short (fewer than
        MIN_WORD_COUNT words), it also tries pdfplumber and keeps
        whichever result is longer. If even that best result still
        looks basically empty (fewer than OCR_TRIGGER_WORD_COUNT
        words), it's treated as a scanned image and OCR is attempted
        as a final fallback.

        After calling this, self.extraction_method tells you which
        approach actually produced the returned text: "fitz",
        "pdfplumber", "ocr", or "failed".
        """
        primary_text = self.extract_text_with_pymupdf()
        primary_word_count = len(primary_text.split()) if primary_text else 0

        # If PyMuPDF already gave us a solid amount of text, just use it.
        if primary_word_count >= self.MIN_WORD_COUNT:
            self.extraction_method = "fitz"
            return primary_text.strip()

        # Otherwise, try pdfplumber as a second opinion.
        fallback_text = self.extract_text_with_pdfplumber()
        fallback_word_count = len(fallback_text.split()) if fallback_text else 0

        # Keep whichever attempt produced more actual text.
        if fallback_word_count > primary_word_count:
            best_text, best_word_count, best_method = fallback_text, fallback_word_count, "pdfplumber"
        else:
            best_text, best_word_count, best_method = primary_text, primary_word_count, "fitz"

        # If even our best attempt is basically empty, this is very
        # likely a scanned image resume with no text layer at all -
        # fall back to OCR as a last resort.
        if best_word_count < self.OCR_TRIGGER_WORD_COUNT:
            ocr_text = self.extract_text_with_ocr()
            ocr_word_count = len(ocr_text.split()) if ocr_text else 0

            if ocr_word_count > best_word_count:
                self.extraction_method = "ocr"
                return ocr_text.strip()

            # OCR didn't help (unavailable, or genuinely nothing to
            # read). If we truly have nothing at all, be explicit
            # about it rather than silently returning "fitz"/"pdfplumber".
            if best_word_count == 0 and ocr_word_count == 0:
                self.extraction_method = "failed"
                return ""

        self.extraction_method = best_method
        return best_text.strip() if best_text else ""
