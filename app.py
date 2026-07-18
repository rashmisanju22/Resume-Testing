"""
app.py
------
Main Flask application for InternLoom Resume Shortlisting Engine (MVP).

Flow:
    1. User visits "/" and sees an upload form.
    2. User uploads:
         - Multiple PDF resumes
         - A job description (either upload a .txt file OR paste text)
    3. We save resumes to resumes/, parse each one, extract fields,
       score them against the JD, and sort by score.
    4. Results are shown on results.html and also exported to
       outputs/results.csv, which the user can download.

Run with:
    pip install -r requirements.txt
    python app.py
"""

import os
from flask import Flask, render_template, request, send_from_directory

from parser.resume_processor import ResumeProcessor
from matcher.scorer import Scorer
from matcher.shortlister import Shortlister
from utils.helpers import parse_job_description, export_candidates_to_csv, allowed_pdf_file

# ---------------------------------------------------------------------
# App setup
# ---------------------------------------------------------------------
app = Flask(__name__)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
RESUMES_DIR = os.path.join(BASE_DIR, "resumes")
JD_DIR = os.path.join(BASE_DIR, "job_descriptions")
OUTPUTS_DIR = os.path.join(BASE_DIR, "outputs")

os.makedirs(RESUMES_DIR, exist_ok=True)
os.makedirs(JD_DIR, exist_ok=True)
os.makedirs(OUTPUTS_DIR, exist_ok=True)


# ---------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------
@app.route("/")
def index():
    """Shows the upload form (resumes + job description)."""
    return render_template("index.html")


@app.route("/shortlist", methods=["POST"])
def shortlist():
    """
    Handles the form submission:
        - Saves uploaded resume PDFs
        - Reads the job description (uploaded file OR pasted text)
        - Parses + scores every resume
        - Renders the results page
    """

    # ---- 1. Get the job description text ----
    jd_text = ""

    jd_file = request.files.get("jd_file")
    if jd_file and jd_file.filename.strip():
        jd_path = os.path.join(JD_DIR, jd_file.filename)
        jd_file.save(jd_path)
        with open(jd_path, "r", encoding="utf-8", errors="ignore") as f:
            jd_text = f.read()
    else:
        jd_text = request.form.get("jd_text", "")

    required_skills, preferred_skills, cgpa_min, slots, jd_full_text = parse_job_description(jd_text)

    # ---- 2. Save and process each uploaded resume ----
    uploaded_files = request.files.getlist("resumes")
    candidates = []

    # ResumeProcessor wraps the full pipeline (PyMuPDF -> pdfplumber ->
    # OCR extraction, then structured field extraction, then parse
    # quality scoring). Using it here - instead of re-implementing
    # a thinner version of the same steps - means the web app gets
    # every field (phone, college, degree, graduation year, parse
    # quality, extraction method, etc.), not just the original six,
    # and stays in sync automatically if the pipeline improves later.
    processor = ResumeProcessor(resumes_dir=RESUMES_DIR, output_json_path=os.path.join(OUTPUTS_DIR, "parsed_candidates.json"))

    for file in uploaded_files:
        if not file or not file.filename.strip():
            continue
        if not allowed_pdf_file(file.filename):
            continue  # skip anything that isn't a PDF

        save_path = os.path.join(RESUMES_DIR, file.filename)
        file.save(save_path)

        # One call does extraction (with OCR fallback), field
        # parsing, parse-quality scoring, and Candidate construction.
        candidate = processor.process_one_resume(save_path)
        candidates.append(candidate)

    # ---- 3. Score and sort all candidates ----
    scorer = Scorer(required_skills, preferred_skills)
    ranked_candidates = scorer.score_all(candidates)

    # ---- 4. Slot awareness + Reserve list (spec section 4.3) ----
    # Scoring says how good each candidate is; shortlisting decides who
    # actually gets one of the JD's limited slots. Candidates ranked
    # below the slot count but still above the score cutoff land in
    # "Reserve" with their score intact - never silently dropped, and
    # every resume (including Failed parses) still appears somewhere.
    shortlister = Shortlister(slots=slots)
    shortlist_result = shortlister.process(ranked_candidates)
    ordered_candidates = shortlist_result["ordered_candidates"]
    summary = shortlist_result["summary"]

    # ---- 5. Export results to CSV (in shortlist order: Shortlisted ->
    #         Reserve -> Not Shortlisted -> Failed Parse) ----
    csv_path = os.path.join(OUTPUTS_DIR, "results.csv")
    if ordered_candidates:
        export_candidates_to_csv(ordered_candidates, csv_path)

    return render_template(
        "results.html",
        candidates=ordered_candidates,
        shortlisted=shortlist_result["shortlisted"],
        reserve=shortlist_result["reserve"],
        not_shortlisted=shortlist_result["not_shortlisted"],
        failed=shortlist_result["failed"],
        summary=summary,
        required_skills=required_skills,
        preferred_skills=preferred_skills,
        cgpa_min=cgpa_min,
        jd_text=jd_full_text,
        csv_available=os.path.exists(csv_path),
    )


@app.route("/download-csv")
def download_csv():
    """Lets the user download the most recent results.csv file."""
    return send_from_directory(OUTPUTS_DIR, "results.csv", as_attachment=True)


# ---------------------------------------------------------------------
if __name__ == "__main__":
    # NOTE: use_reloader is disabled on purpose. The default Flask reloader
    # watches the whole project folder for changes - since we save uploaded
    # resumes into resumes/ and write outputs/results.csv at runtime, it
    # would keep restarting the server mid-request. debug=True still gives
    # you helpful error pages in the browser.
    app.run(debug=True, use_reloader=False, port=8080)
