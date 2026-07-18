"""
text_extractor.py
------------------
Takes the RAW text produced by pdf_parser.py and pulls out structured
fields from it:
    - Name
    - Email
    - Phone Number
    - College
    - Degree
    - Graduation Year
    - CGPA
    - Skills
    - Projects
    - Internship Experience
    - Certifications

This is intentionally rule-based (regex + keyword search) and simple,
since this is an MVP. No LLMs, no OCR. If a field cannot be found,
we return None for it, as required.

("education" is also extracted and kept as a combined free-text field
for backward compatibility with other parts of the project that use
it - college/degree/graduation_year are the more structured versions
of the same information.)

You can improve the accuracy of this file later without touching
anything else in the project (that's the whole point of keeping
parsing separate from scoring).
"""

import re


# A small master list of common technical skills we look for in resumes.
# Feel free to extend this list later - it directly controls what
# skills the extractor is able to recognise.
KNOWN_SKILLS = [
    "python", "java", "c++", "c", "javascript", "typescript", "sql",
    "html", "css", "react", "node.js", "flask", "django", "fastapi",
    "machine learning", "deep learning", "nlp", "computer vision",
    "pandas", "numpy", "scikit-learn", "tensorflow", "pytorch",
    "keras", "opencv", "power bi", "excel", "tableau",
    "aws", "azure", "gcp", "docker", "kubernetes", "git", "github",
    "linux", "rest api", "mongodb", "mysql", "postgresql", "firebase",
    "data structures", "algorithms", "oop", "dbms", "operating systems",
    "spring boot", "android", "kotlin", "swift", "matlab",
]

EDUCATION_KEYWORDS = [
    "b.tech", "btech", "bachelor", "b.e.", "be ", "m.tech", "mtech",
    "master", "msc", "bsc", "phd", "diploma", "engineering",
    "computer science", "information technology",
]

# Keywords that usually show up in a line naming the candidate's college.
COLLEGE_KEYWORDS = [
    "college", "university", "institute", "polytechnic",
    "school of engineering",
]

# Degree patterns to search for, roughly in order of how specific they are.
DEGREE_PATTERNS = [
    "bachelor of technology", "bachelor of engineering", "bachelor of science",
    "master of technology", "master of engineering", "master of science",
    "b.tech", "btech", "b.e.", "m.tech", "mtech", "m.e.",
    "mca", "bca", "b.sc", "m.sc", "bsc", "msc", "phd", "diploma",
]

# Section headings we recognise in a typical resume. Used to know where
# one section (like "Projects") ends and the next one begins.
SECTION_HEADINGS = [
    "education", "skills", "projects", "internship", "experience",
    "work experience", "certifications", "achievements",
    "extracurricular", "summary",
]


class TextExtractor:
    """Extracts structured candidate fields from raw resume text."""

    def __init__(self, raw_text: str):
        # Keep both the original text and a lowercase version handy,
        # since some checks are easier case-insensitively.
        self.raw_text = raw_text or ""
        self.lower_text = self.raw_text.lower()

    # ------------------------------------------------------------------
    # NAME
    # ------------------------------------------------------------------
    def extract_name(self):
        """
        Very simple heuristic: the candidate's name is usually the
        first non-empty line of the resume that doesn't look like an
        email, phone number, or heading such as 'RESUME' / 'CURRICULUM VITAE'.
        """
        lines = [l.strip() for l in self.raw_text.splitlines() if l.strip()]

        skip_words = ["resume", "curriculum vitae", "cv", "profile"]

        for line in lines[:6]:  # only check the first few lines
            lower_line = line.lower()
            if any(word in lower_line for word in skip_words):
                continue
            if "@" in line or any(char.isdigit() for char in line):
                continue
            # A name is usually short (1-4 words) and mostly alphabetic.
            words = line.split()
            if 1 <= len(words) <= 4 and all(w.replace(".", "").isalpha() for w in words):
                return line.title()

        return None

    # ------------------------------------------------------------------
    # EMAIL
    # ------------------------------------------------------------------
    def extract_email(self):
        """Find the first email address using a standard regex pattern."""
        match = re.search(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}", self.raw_text)
        return match.group(0) if match else None

    # ------------------------------------------------------------------
    # PHONE NUMBER
    # ------------------------------------------------------------------
    def extract_phone(self):
        """
        Looks for a phone number. Tries an Indian 10-digit mobile
        pattern first (optionally with +91), then falls back to a more
        generic "xxx-xxx-xxxx" style pattern for other formats.
        """
        # e.g. +91 9876543210, 91-9876543210, 9876543210
        match = re.search(r"(?:\+91[\-\s]?)?[6-9]\d{9}\b", self.raw_text)
        if match:
            return match.group(0).strip()

        # Generic fallback: e.g. 987-654-3210 or 987.654.3210
        match = re.search(r"\b\d{3}[-.\s]\d{3}[-.\s]\d{4}\b", self.raw_text)
        if match:
            return match.group(0).strip()

        return None

    # ------------------------------------------------------------------
    # COLLEGE
    # ------------------------------------------------------------------
    def extract_college(self):
        """
        Scans line by line for a line that mentions a college,
        university, or institute name and returns that line as-is.
        """
        for line in self.raw_text.splitlines():
            lower_line = line.lower()
            if any(keyword in lower_line for keyword in COLLEGE_KEYWORDS):
                return line.strip()
        return None

    # ------------------------------------------------------------------
    # DEGREE
    # ------------------------------------------------------------------
    def extract_degree(self):
        """
        Searches for a known degree pattern (e.g. "B.Tech", "MCA") and
        returns the full line it was found in, for a bit of extra context.
        """
        for pattern in DEGREE_PATTERNS:
            index = self.lower_text.find(pattern)
            if index != -1:
                line = self._line_containing(index)
                return line.strip() if line else pattern.upper()
        return None

    # ------------------------------------------------------------------
    # GRADUATION YEAR
    # ------------------------------------------------------------------
    def extract_graduation_year(self):
        """
        Tries to find a graduation year in two steps:
            1. Look for a year right next to words like "graduat...",
               "batch", or "passing year" - this is the most reliable signal.
            2. Otherwise, fall back to the last 4-digit year (2015-2039)
               mentioned inside the Education section.
        Returns an int, or None if nothing reasonable was found.
        """
        match = re.search(r"(?:graduat\w*|batch|passing\s*year)\D{0,15}(20[1-3]\d)", self.lower_text)
        if match:
            return int(match.group(1))

        education_section = self._get_section("education") or self.raw_text
        years_found = re.findall(r"\b(20[1-3]\d)\b", education_section)
        if years_found:
            return int(years_found[-1])  # assume the latest mentioned year is graduation

        return None

    # ------------------------------------------------------------------
    # CGPA / GRADE NORMALIZATION (spec section 3.2)
    # ------------------------------------------------------------------
    # Resumes express academic performance in at least three formats.
    # Everything gets normalized to a common 10-point CGPA-equivalent
    # scale using the exact formulas from the problem statement:
    #     CGPA /10        -> used as-is
    #     Percentage      -> divide by 9.5
    #     GPA /4          -> multiply by 2.5
    def extract_cgpa(self):
        """
        Finds the candidate's academic score and normalizes it to a
        10-point CGPA-equivalent.

        Returns a tuple: (normalized_cgpa, scale_used, was_ambiguous)
            normalized_cgpa - float on a 10-point scale, or None if
                               nothing was found at all
            scale_used      - "cgpa_10" / "gpa_4" / "percentage" / None
            was_ambiguous   - True if the scale had to be *guessed*
                               (a bare number with no "%", "/10", or "/4"
                               next to it) rather than read explicitly.
                               Per spec, an ambiguous scale means the
                               engine must state its assumption and the
                               caller should flag this candidate's
                               confidence as Low.
        """
        text = self.lower_text

        # ---- 1. Explicit "X/10" or "X out of 10" -> CGPA scale, no guessing ----
        match = re.search(r"(?:cgpa|gpa)\D{0,10}(\d{1,2}(?:\.\d{1,2})?)\s*(?:/|out of)\s*10\b", text)
        if match:
            value = min(float(match.group(1)), 10.0)
            return round(value, 2), "cgpa_10", False

        # ---- 2. Explicit "X/4" or "X out of 4" -> GPA scale, x2.5 ----
        match = re.search(r"(?:cgpa|gpa)\D{0,10}(\d(?:\.\d{1,2})?)\s*(?:/|out of)\s*4(?:\.0)?\b", text)
        if match:
            value = min(float(match.group(1)), 4.0)
            return round(value * 2.5, 2), "gpa_4", False

        # ---- 3. Explicit percentage -> divide by 9.5 ----
        match = re.search(r"(?:percentage|aggregate|percent)\D{0,10}(\d{1,3}(?:\.\d{1,2})?)\s*%?", text)
        if not match:
            match = re.search(r"(\d{1,3}(?:\.\d{1,2})?)\s*%", text)
        if match:
            value = float(match.group(1))
            if 0 < value <= 100:
                return round(min(value / 9.5, 10.0), 2), "percentage", False

        # ---- 4. Bare "CGPA: X.X" / "GPA: X.X" with NO denominator ----
        # The scale isn't stated, so we have to guess from the magnitude
        # of the number itself. This is exactly the "ambiguous" case the
        # spec calls out - we make an assumption and flag it as such
        # rather than silently pretending we're sure.
        match = re.search(r"(?:cgpa|gpa)\s*[:\-]?\s*(\d{1,2}(?:\.\d{1,2})?)\b", text)
        if match:
            value = float(match.group(1))
            if value <= 4.0:
                # Values this low essentially never occur on a 10-point
                # scale in practice - most likely a 4-point GPA.
                return round(value * 2.5, 2), "gpa_4", True
            elif value <= 10.0:
                return round(value, 2), "cgpa_10", True
            else:
                # >10 with no "%" sign - almost certainly a percentage
                # someone typed without the % symbol.
                return round(min(value / 9.5, 10.0), 2), "percentage", True

        return None, None, False

    # ------------------------------------------------------------------
    # SKILLS
    # ------------------------------------------------------------------
    def extract_skills(self):
        """
        Look through the resume text for any skill from KNOWN_SKILLS.
        Returns a list of skills found (empty list becomes None).
        """
        found_skills = []
        for skill in KNOWN_SKILLS:
            # Use word-boundary-safe search so "c" doesn't match inside "css" etc.
            pattern = r"(?<![a-zA-Z0-9])" + re.escape(skill) + r"(?![a-zA-Z0-9])"
            if re.search(pattern, self.lower_text):
                found_skills.append(skill)

        return found_skills if found_skills else None

    # ------------------------------------------------------------------
    # EDUCATION (kept for backward compatibility - a combined free-text field)
    # ------------------------------------------------------------------
    def extract_education(self):
        """
        Looks for an 'Education' section, or falls back to scanning
        the whole document for common degree keywords.
        """
        section = self._get_section("education")
        if section:
            return section.strip()

        found_lines = []
        for line in self.raw_text.splitlines():
            if any(keyword in line.lower() for keyword in EDUCATION_KEYWORDS):
                found_lines.append(line.strip())

        return "; ".join(found_lines) if found_lines else None

    # ------------------------------------------------------------------
    # PROJECTS
    # ------------------------------------------------------------------
    def extract_projects(self):
        """
        Looks for a 'Projects' section in the resume and returns it
        as a list of non-empty lines (roughly one project per line/bullet).
        """
        section = self._get_section("projects")
        if not section:
            return None

        lines = [l.strip("-•* \t") for l in section.splitlines() if l.strip()]
        return lines if lines else None

    # ------------------------------------------------------------------
    # INTERNSHIP EXPERIENCE
    # ------------------------------------------------------------------
    def extract_internship_experience(self):
        """
        Looks for an 'Internship' or 'Experience' section and returns
        it as a list of non-empty lines. Checks a couple of common
        heading names since resumes label this section differently.
        """
        for heading in ["internship", "experience", "work experience"]:
            section = self._get_section(heading)
            if section:
                lines = [l.strip("-•* \t") for l in section.splitlines() if l.strip()]
                if lines:
                    return lines
        return None

    # ------------------------------------------------------------------
    # CERTIFICATIONS
    # ------------------------------------------------------------------
    def extract_certifications(self):
        """
        Looks for a 'Certifications' section first. If that section
        doesn't exist, falls back to scanning the whole resume for
        any line that mentions the words "certified" or "certificate".
        """
        section = self._get_section("certifications")
        if section:
            lines = [l.strip("-•* \t") for l in section.splitlines() if l.strip()]
            if lines:
                return lines

        found_lines = [
            line.strip() for line in self.raw_text.splitlines()
            if "certificate" in line.lower() or "certified" in line.lower()
        ]
        return found_lines if found_lines else None

    # ------------------------------------------------------------------
    # Helper: naive section extractor
    # ------------------------------------------------------------------
    def _get_section(self, section_name: str):
        """
        Finds text between a heading like 'Projects' and the next
        heading (Education, Skills, Experience, etc). This is a simple
        heuristic that works reasonably well for typical resume layouts.
        """
        lines = self.raw_text.splitlines()
        start_index = None

        for i, line in enumerate(lines):
            if line.strip().lower().startswith(section_name):
                start_index = i + 1
                break

        if start_index is None:
            return None

        collected = []
        for line in lines[start_index:]:
            stripped_lower = line.strip().lower()
            # Stop when we hit the next known heading.
            if any(stripped_lower.startswith(h) for h in SECTION_HEADINGS if h != section_name):
                break
            collected.append(line)

        return "\n".join(collected).strip() or None

    # ------------------------------------------------------------------
    # Helper: find the full line that contains a given character index
    # ------------------------------------------------------------------
    def _line_containing(self, char_index: int):
        """
        Given a character position inside self.raw_text (or self.lower_text
        - both are the same length), returns the full line of text that
        character belongs to.
        """
        start = self.raw_text.rfind("\n", 0, char_index) + 1
        end = self.raw_text.find("\n", char_index)
        if end == -1:
            end = len(self.raw_text)
        return self.raw_text[start:end]

    # ------------------------------------------------------------------
    # Run everything at once
    # ------------------------------------------------------------------
    def extract_all(self):
        """Convenience method that returns all fields as a dictionary."""
        cgpa, cgpa_scale, cgpa_ambiguous = self.extract_cgpa()
        return {
            "name": self.extract_name(),
            "email": self.extract_email(),
            "phone": self.extract_phone(),
            "college": self.extract_college(),
            "degree": self.extract_degree(),
            "graduation_year": self.extract_graduation_year(),
            "cgpa": cgpa,
            "cgpa_scale": cgpa_scale,          # "cgpa_10" / "gpa_4" / "percentage" / None
            "cgpa_ambiguous": cgpa_ambiguous,  # True if the scale had to be guessed
            "skills": self.extract_skills(),
            "education": self.extract_education(),
            "projects": self.extract_projects(),
            "internship_experience": self.extract_internship_experience(),
            "certifications": self.extract_certifications(),
        }
