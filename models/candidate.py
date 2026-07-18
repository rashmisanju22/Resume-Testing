"""
candidate.py
------------
A simple data class representing one candidate (one resume).

Keeping this as its own class (instead of passing dictionaries
everywhere) makes the rest of the code cleaner and easier to extend
later - e.g. adding new fields, adding methods like to_dict(), etc.

NOTE ON BACKWARD COMPATIBILITY:
The Flask UI (app.py) and the matching/scoring module (matcher/) were
built against the original, smaller set of fields (name, email, skills,
education, cgpa, projects) and against to_dict(). Both of those are
left completely untouched here so the existing app keeps working
exactly as before. The new fields required by the resume parsing
module (phone, college, degree, graduation_year, internship_experience,
certifications, parse_quality) are simply added on top as optional
keyword arguments.
"""


class Candidate:
    def __init__(self, file_name, name=None, email=None, skills=None,
                 education=None, cgpa=None, projects=None,
                 phone=None, college=None, degree=None, graduation_year=None,
                 internship_experience=None, certifications=None,
                 parse_quality=None, extraction_method=None,
                 cgpa_scale=None, cgpa_ambiguous=False):
        # ---- Original fields (used by the Flask UI / scoring module) ----
        self.file_name = file_name      # original resume file name
        self.name = name                # extracted name (or None)
        self.email = email              # extracted email (or None)
        self.skills = skills or []      # list of skills found (or [])
        self.education = education      # combined education text (or None)
        self.cgpa = cgpa                # CGPA already normalized to a 10-point scale (or None)
        self.projects = projects or []  # list of projects found (or [])

        # ---- New fields for the Resume Parsing module ----
        self.phone = phone                              # extracted phone number (or None)
        self.college = college                           # extracted college name (or None)
        self.degree = degree                             # extracted degree (or None)
        self.graduation_year = graduation_year            # extracted graduation year as int (or None)
        self.internship_experience = internship_experience or []  # list of experience lines (or [])
        self.certifications = certifications or []        # list of certifications (or [])
        self.parse_quality = parse_quality                # "Clean" / "Partial" / "Failed" (or None)
        self.extraction_method = extraction_method         # "fitz" / "pdfplumber" / "ocr" / "failed" (or None)

        # ---- CGPA normalization metadata (spec section 3.2) ----
        # self.cgpa is always already normalized to a 10-point scale by
        # the time it gets here - these two fields just record HOW that
        # normalization happened, for transparency in the output.
        self.cgpa_scale = cgpa_scale            # "cgpa_10" / "gpa_4" / "percentage" / None
        self.cgpa_ambiguous = cgpa_ambiguous    # True if the scale had to be guessed

        # ---- Fields filled in later by the scorer (matching module) ----
        # Parsing does not set these - they stay at their defaults until
        # matcher/scorer.py scores the candidate against a job description.
        self.score = 0
        self.matched_required_skills = []
        self.matched_preferred_skills = []
        self.missing_required_skills = []
        self.missing_preferred_skills = []
        self.confidence = "Low"
        self.reasoning = ""

        # Set to True by matcher/scorer.py only when parse_quality is
        # "Failed" - tells the UI/CSV/JSON this candidate has no score
        # and needs a person to look at the original PDF directly.
        self.needs_human_review = False

        # Set by matcher/shortlister.py after slot-aware ranking:
        # "Shortlisted" / "Reserve" / "Not Shortlisted (Below Cutoff)" /
        # "Failed Parse - Needs Review", or None if shortlisting hasn't
        # run yet (e.g. this candidate was only ever scored directly).
        self.shortlist_status = None

    def to_dict(self):
        """
        Converts the candidate into a plain dictionary.
        Used by the existing Flask UI / CSV export.

        NOTE: "Parse Quality" and "Extraction Method" were added here
        once app.py started using the full ResumeProcessor pipeline
        (which is where these fields get filled in) - they simply show
        "None" for any candidate built the old way, so nothing breaks.
        """
        return {
            "File Name": self.file_name,
            "Name": self.name if self.name else "None",
            "Email": self.email if self.email else "None",
            "CGPA": self.cgpa if self.cgpa is not None else "None",
            # A None score means parsing Failed and no score was generated
            # (see matcher/scorer.py) - show that explicitly rather than
            # leaving a blank/ambiguous cell in the CSV.
            "Score": self.score if self.score is not None else "Not Scored (Failed Parse)",
            "Confidence": self.confidence,
            "Parse Quality": self.parse_quality if self.parse_quality else "None",
            "Extraction Method": self.extraction_method if self.extraction_method else "None",
            "Needs Human Review": "Yes" if self.needs_human_review else "No",
            "Status": self.shortlist_status if self.shortlist_status else "Not Evaluated",
            "Matched Skills": ", ".join(self.matched_required_skills + self.matched_preferred_skills) or "None",
            "Missing Skills": ", ".join(self.missing_required_skills + self.missing_preferred_skills) or "None",
            "Reasoning": self.reasoning,
        }

    def to_full_dict(self):
        """
        Converts the candidate into a dictionary containing EVERY field
        extracted by the Resume Parsing module (used for the
        outputs/parsed_candidates.json export). Any field that is
        missing/empty is written out as None, per spec.
        """
        return {
            "file_name": self.file_name,
            "name": self.name,
            "email": self.email,
            "phone": self.phone,
            "college": self.college,
            "degree": self.degree,
            "graduation_year": self.graduation_year,
            "cgpa": self.cgpa,
            "cgpa_scale_detected": self.cgpa_scale,
            "cgpa_scale_was_ambiguous": self.cgpa_ambiguous,
            "skills": self.skills if self.skills else None,
            "projects": self.projects if self.projects else None,
            "internship_experience": self.internship_experience if self.internship_experience else None,
            "certifications": self.certifications if self.certifications else None,
            "parse_quality": self.parse_quality,
            "extraction_method": self.extraction_method,
        }
