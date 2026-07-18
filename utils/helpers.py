"""
helpers.py
----------
Small, general-purpose helper functions used by app.py:
    - Parsing a job description text file into required/preferred skills.
    - Exporting the final candidate list to a CSV file.

Keeping these separate from app.py keeps the Flask route functions
short and readable.
"""

import os
import pandas as pd


def parse_job_description(jd_text: str):
    """
    Parses a job description text file that follows this simple format:

        REQUIRED_SKILLS: python, sql, machine learning
        PREFERRED_SKILLS: aws, docker, nlp
        CGPA_MIN: 6.5
        SLOTS: 8

        (any other free-text job description content below)

    CGPA_MIN and SLOTS are optional - a JD pasted without them still
    works (CGPA_MIN defaults to None, meaning "no minimum enforced";
    SLOTS defaults to None, meaning "no cap - everyone above the score
    cutoff gets shortlisted", handled in matcher/shortlister.py).

    Returns a tuple:
        (required_skills_list, preferred_skills_list, cgpa_min, slots, full_text)

    Lines that don't match the format are simply ignored for parsing,
    but the full original text is still returned for display purposes.
    """
    required_skills = []
    preferred_skills = []
    cgpa_min = None
    slots = None

    for line in jd_text.splitlines():
        line_stripped = line.strip()
        upper_line = line_stripped.upper()

        if upper_line.startswith("REQUIRED_SKILLS"):
            after_colon = line_stripped.split(":", 1)[1] if ":" in line_stripped else ""
            required_skills = [s.strip().lower() for s in after_colon.split(",") if s.strip()]

        elif upper_line.startswith("PREFERRED_SKILLS"):
            after_colon = line_stripped.split(":", 1)[1] if ":" in line_stripped else ""
            preferred_skills = [s.strip().lower() for s in after_colon.split(",") if s.strip()]

        elif upper_line.startswith("CGPA_MIN"):
            after_colon = line_stripped.split(":", 1)[1] if ":" in line_stripped else ""
            try:
                cgpa_min = float(after_colon.strip())
            except ValueError:
                cgpa_min = None  # malformed value - ignore rather than crash

        elif upper_line.startswith("SLOTS"):
            after_colon = line_stripped.split(":", 1)[1] if ":" in line_stripped else ""
            try:
                slots = int(after_colon.strip())
            except ValueError:
                slots = None  # malformed value - ignore rather than crash

    return required_skills, preferred_skills, cgpa_min, slots, jd_text


def export_candidates_to_csv(candidates, output_path):
    """
    Takes a list of scored Candidate objects and writes them out to a
    CSV file at output_path, sorted from highest to lowest score.
    """
    rows = [candidate.to_dict() for candidate in candidates]
    df = pd.DataFrame(rows)

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    df.to_csv(output_path, index=False)

    return output_path


def allowed_pdf_file(filename: str) -> bool:
    """Checks whether an uploaded file is a PDF based on its extension."""
    return filename.lower().endswith(".pdf")
