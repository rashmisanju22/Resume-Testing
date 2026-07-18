# InternLoom — Resume Shortlisting Engine (v1 MVP)

An AI-assisted resume shortlisting tool. Upload a batch of PDF resumes
and a job description, and the engine extracts key candidate fields,
matches skills against the JD, scores every candidate out of 100, and
ranks them highest to lowest — all through a simple Bootstrap web UI.

No OCR. No LLM APIs. No LangChain. No Docker. No authentication.
Everything runs locally with rule-based parsing and scoring.

## Features (v1)

- Upload multiple PDF resumes at once through the browser.
- Extracts from each resume: **Name, Email, Skills, Education, CGPA, Projects**
  (missing fields are returned as `None`).
- Upload a job description as a `.txt` file, or paste it directly.
- Matches resume skills against the JD's required/preferred skills.
- Scores every resume out of 100:
  - 60 pts — required skills matched
  - 20 pts — preferred skills matched
  - 10 pts — CGPA
  - 10 pts — projects listed
- Sorts candidates from highest to lowest score.
- Shows Name, Score, Matched Skills, Missing Skills, Confidence, and
  Reasoning for every candidate.
- Exports the full ranked results to `outputs/results.csv`.

## Project Structure

```
resume_shortlisting_engine/
│
├── app.py                  # Flask app / routes
├── requirements.txt
├── README.md
├── resumes/                # Uploaded resumes get saved here
├── job_descriptions/       # Uploaded JD files get saved here
├── outputs/                # results.csv gets written here
├── templates/
│   ├── index.html          # Upload form
│   └── results.html        # Ranked results table
├── static/
│   └── style.css
│
├── parser/
│   ├── pdf_parser.py        # PDF -> raw text (pdfplumber + PyMuPDF fallback)
│   └── text_extractor.py    # raw text -> structured fields (regex-based)
│
├── matcher/
│   ├── skill_matcher.py     # compares candidate skills vs JD skills
│   └── scorer.py            # scoring rubric + confidence + reasoning
│
├── utils/
│   └── helpers.py           # JD parsing helper, CSV export helper
│
└── models/
    └── candidate.py          # Candidate data class
```

## Setup

```bash
pip install -r requirements.txt
python app.py
```

Then open **http://127.0.0.1:5000** in your browser.

## Job Description Format

For the skill matcher to work, structure your JD text like this
(a sample is provided at `job_descriptions/sample_jd.txt`):

```
REQUIRED_SKILLS: python, sql, machine learning
PREFERRED_SKILLS: aws, docker, nlp

<rest of the job description text...>
```

## How It Works (pipeline)

1. `parser/pdf_parser.py` reads each uploaded PDF and returns raw text
   (pdfplumber first, PyMuPDF as a fallback for tricky PDFs).
2. `parser/text_extractor.py` runs regex/keyword rules over that raw
   text to pull out Name, Email, Skills, Education, CGPA, and Projects.
3. `models/candidate.py` wraps each resume's extracted data into a
   `Candidate` object.
4. `matcher/skill_matcher.py` + `matcher/scorer.py` compare each
   candidate's skills against the JD and compute the final score,
   confidence level, and reasoning text.
5. `app.py` orchestrates everything and renders `results.html`, plus
   writes `outputs/results.csv`.

## Notes for Extending This Later

- `sentence-transformers` and `scikit-learn` are already listed in
  `requirements.txt` — v1 intentionally uses simple exact-match skill
  comparison. A great v2 upgrade is to add semantic similarity scoring
  (e.g. cosine similarity between embeddings) inside `skill_matcher.py`
  or `scorer.py` without touching the rest of the pipeline.
- `KNOWN_SKILLS` in `text_extractor.py` is a small starter list —
  expand it to recognise more skills.
- SQLite can be added later to persist results across sessions instead
  of only exporting to CSV.
