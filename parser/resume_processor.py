"""
resume_processor.py
--------------------
This is the main entry point for the Resume Parsing module.

It reads every PDF resume inside the resumes/ folder, extracts
structured information from each one, wraps that information inside
a Candidate object, and saves everything to
outputs/parsed_candidates.json.

This module does NOT do any skill matching or scoring - that job
belongs to the matcher/ package. This file is only responsible for
turning raw PDFs into clean, structured Candidate data.

Run it directly with:
    python -m parser.resume_processor
"""

import json
from pathlib import Path

from parser.pdf_parser import PDFParser
from parser.text_extractor import TextExtractor
from models.candidate import Candidate

# ----------------------------------------------------------------------
# Folder locations
# ----------------------------------------------------------------------
# The "parser" package lives one level below the project root, so we
# go up one folder from this file's location to find resumes/ and outputs/.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
RESUMES_DIR = PROJECT_ROOT / "resumes"
OUTPUTS_DIR = PROJECT_ROOT / "outputs"
OUTPUT_JSON_PATH = OUTPUTS_DIR / "parsed_candidates.json"

# The 11 fields we check when deciding how "clean" a parsed resume is.
FIELDS_FOR_QUALITY_CHECK = [
    "name", "email", "phone", "college", "degree", "graduation_year",
    "cgpa", "skills", "projects", "internship_experience", "certifications",
]

# If fewer words than this were extracted from the PDF, parsing has
# basically failed regardless of anything else.
MIN_WORDS_FOR_VALID_PARSE = 20

# Field-count thresholds used to label parse quality.
CLEAN_THRESHOLD = 8   # 8 or more of the 11 fields found -> "Clean"
FAILED_THRESHOLD = 2  # 2 or fewer fields found -> "Failed"


def _is_field_present(value) -> bool:
    """A field counts as 'present' if it isn't None and isn't an empty list."""
    if value is None:
        return False
    if isinstance(value, list) and len(value) == 0:
        return False
    return True


def calculate_parse_quality(fields: dict, raw_text: str, extraction_method: str = None) -> str:
    """
    Decides how well a resume was parsed, based on:
        - whether we managed to extract any meaningful text at all
        - how many of the important fields we could successfully find
        - HOW that text was obtained (extraction_method)

    Returns one of: "Clean", "Partial", "Failed"

    Design decision (Tricky Part 4 / Tricky Part 2 interaction):
    OCR-recovered text is inherently noisier than text pulled from a
    real PDF text layer - character misreads, merged/split words, and
    layout confusion are all common (see the "SOL" vs "SQL" example
    from testing the OCR fallback). Even if every field still happens
    to be found in OCR output, we deliberately never call that parse
    "Clean" - it's capped at "Partial", so the score built on top of
    it can never claim "High" confidence in matcher/scorer.py. A
    Failed parse (extraction_method == "failed", i.e. nothing could
    be recovered even after OCR) is always "Failed" regardless of
    field count, since there's no reliable data underneath it.
    """
    word_count = len(raw_text.split()) if raw_text else 0

    # extraction_method == "failed" means PDFParser tried everything
    # (fitz, pdfplumber, and OCR) and still got nothing back.
    if extraction_method == "failed" or word_count < MIN_WORDS_FOR_VALID_PARSE:
        return "Failed"

    found_count = sum(
        1 for field_name in FIELDS_FOR_QUALITY_CHECK
        if _is_field_present(fields.get(field_name))
    )

    if found_count <= FAILED_THRESHOLD:
        return "Failed"

    # OCR text is never fully trusted, no matter how many fields parsed.
    if extraction_method == "ocr":
        return "Partial"

    if found_count >= CLEAN_THRESHOLD:
        return "Clean"
    else:
        return "Partial"


class ResumeProcessor:
    """Reads every resume in resumes/, parses it, and builds Candidate objects."""

    def __init__(self, resumes_dir=RESUMES_DIR, output_json_path=OUTPUT_JSON_PATH):
        self.resumes_dir = Path(resumes_dir)
        self.output_json_path = Path(output_json_path)

    def _get_resume_files(self):
        """Returns a sorted list of every PDF file path inside the resumes folder."""
        if not self.resumes_dir.exists():
            return []
        return sorted(self.resumes_dir.glob("*.pdf"))

    def process_one_resume(self, file_path) -> Candidate:
        """
        Parses a single PDF resume file and returns a filled-in
        Candidate object.

        Accepts either a Path or a plain string path, so this method
        can be called both from process_all_resumes() (batch mode,
        reading from resumes/) and directly from app.py (web mode,
        processing one freshly-uploaded file at a time) without any
        duplicated parsing logic between the two.
        """
        file_path = Path(file_path)

        # Step 1: get raw text out of the PDF. PDFParser tries PyMuPDF
        # first, falls back to pdfplumber, and falls back to OCR as a
        # last resort for scanned/image-only resumes (see
        # parser/pdf_parser.py). After get_text() runs, parser.extraction_method
        # tells us which of those three actually worked (or "failed").
        parser = PDFParser(str(file_path))
        raw_text = parser.get_text()
        extraction_method = parser.extraction_method

        # Step 2: extract structured fields from the raw text.
        fields = TextExtractor(raw_text).extract_all()

        # Step 3: work out how trustworthy this parse is - now aware
        # of *how* the text was obtained, not just how much of it
        # there is.
        parse_quality = calculate_parse_quality(fields, raw_text, extraction_method)

        # Step 4: build the Candidate object with everything we found.
        candidate = Candidate(
            file_name=file_path.name,
            name=fields.get("name"),
            email=fields.get("email"),
            phone=fields.get("phone"),
            college=fields.get("college"),
            degree=fields.get("degree"),
            graduation_year=fields.get("graduation_year"),
            cgpa=fields.get("cgpa"),
            cgpa_scale=fields.get("cgpa_scale"),
            cgpa_ambiguous=fields.get("cgpa_ambiguous", False),
            skills=fields.get("skills"),
            education=fields.get("education"),
            projects=fields.get("projects"),
            internship_experience=fields.get("internship_experience"),
            certifications=fields.get("certifications"),
            parse_quality=parse_quality,
            extraction_method=extraction_method,
        )
        return candidate

    def process_all_resumes(self):
        """
        Processes every PDF found inside resumes/.
        Returns a list of Candidate objects (does not save anything to disk).
        """
        candidates = []
        for file_path in self._get_resume_files():
            candidate = self.process_one_resume(file_path)
            candidates.append(candidate)
        return candidates

    def save_to_json(self, candidates):
        """Saves a list of Candidate objects to outputs/parsed_candidates.json."""
        self.output_json_path.parent.mkdir(parents=True, exist_ok=True)

        data = [candidate.to_full_dict() for candidate in candidates]

        with open(self.output_json_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)

        return self.output_json_path

    def run(self):
        """
        Convenience method that does everything in one call:
        parses all resumes, saves the JSON file, and returns the
        list of Candidate objects.
        """
        candidates = self.process_all_resumes()
        self.save_to_json(candidates)
        return candidates


# ----------------------------------------------------------------------
# Allows this module to be run directly for quick testing:
#     python -m parser.resume_processor
# ----------------------------------------------------------------------
if __name__ == "__main__":
    processor = ResumeProcessor()
    results = processor.run()

    print(f"Processed {len(results)} resume(s) from: {processor.resumes_dir}")
    for candidate in results:
        print(f" - {candidate.file_name}: {candidate.name or 'Unknown'} | Parse Quality: {candidate.parse_quality}")

    print(f"\nSaved results to: {processor.output_json_path}")
