"""
shortlister.py
---------------
Implements slot awareness and the Reserve list (spec section 4.3 and
the "Expected Output Format" in section 2.3).

This is deliberately kept SEPARATE from matcher/scorer.py: scoring
decides how good a single candidate is; shortlisting decides who
actually gets one of the JD's limited slots. Mixing those two
responsibilities into one class made scorer.py harder to read, and
slot logic can now be reused/tested independently of scoring.

Rules implemented here:
    - A candidate must clear SCORE_CUTOFF to be considered at all.
    - Of those, only the top `slots` (by score) are "Shortlisted".
    - Everyone else who cleared the cutoff but didn't get a slot goes
      into "Reserve" WITH their score - never silently dropped.
    - Candidates who scored below the cutoff still appear in the
      output (every resume must appear - spec's disqualification
      rule), just labeled "Not Shortlisted".
    - Candidates whose resume failed to parse (score is None, handled
      upstream by scorer.py) are passed through untouched and labeled
      "Failed Parse - Needs Review".
    - If the JD didn't specify a slot count, there's nothing to cap -
      everyone who clears the cutoff is shortlisted and Reserve stays
      empty.
"""


class Shortlister:
    # A candidate needs at least this score to be considered "in the
    # running" at all. This mirrors the pass/borderline/fail coloring
    # already used in the results table (>=70 good, >=40 borderline).
    # Kept as a class default so callers can override it per JD later
    # (e.g. a more competitive role could raise this) without touching
    # this class's logic.
    DEFAULT_SCORE_CUTOFF = 40

    def __init__(self, slots=None, score_cutoff=DEFAULT_SCORE_CUTOFF):
        self.slots = slots  # None means "no cap specified in the JD"
        self.score_cutoff = score_cutoff

    def process(self, ranked_candidates):
        """
        Takes the candidate list AFTER matcher/scorer.py's score_all()
        has already run (so it's sorted: scored candidates highest to
        lowest score first, then Failed-parse candidates at the end).

        Splits it into four buckets, stamps every candidate's
        `shortlist_status`, and builds the per-JD summary line required
        by spec section 2.3. Returns a dict:

            {
                "shortlisted": [...],
                "reserve": [...],
                "not_shortlisted": [...],
                "failed": [...],
                "ordered_candidates": [...],   # all four buckets, in
                                                # display order - handy
                                                # for the CSV/JSON export
                "summary": {
                    "candidates_evaluated": int,
                    "candidates_shortlisted": int,
                    "reserve_count": int,
                    "not_shortlisted_count": int,
                    "parse_failures": int,
                    "score_cutoff_used": int,
                    "slots_available": int | None,
                },
            }
        """
        scored = [c for c in ranked_candidates if c.score is not None]
        failed = [c for c in ranked_candidates if c.score is None]

        eligible = [c for c in scored if c.score >= self.score_cutoff]
        below_cutoff = [c for c in scored if c.score < self.score_cutoff]

        if self.slots is not None:
            shortlisted = eligible[: self.slots]
            reserve = eligible[self.slots:]
        else:
            # No slot count given - nothing to cap against, so every
            # eligible candidate is shortlisted and Reserve is empty.
            shortlisted = eligible
            reserve = []

        for candidate in shortlisted:
            candidate.shortlist_status = "Shortlisted"
        for candidate in reserve:
            candidate.shortlist_status = "Reserve"
        for candidate in below_cutoff:
            candidate.shortlist_status = "Not Shortlisted (Below Cutoff)"
        for candidate in failed:
            candidate.shortlist_status = "Failed Parse - Needs Review"

        summary = {
            "candidates_evaluated": len(ranked_candidates),
            "candidates_shortlisted": len(shortlisted),
            "reserve_count": len(reserve),
            "not_shortlisted_count": len(below_cutoff),
            "parse_failures": len(failed),
            "score_cutoff_used": self.score_cutoff,
            "slots_available": self.slots,
        }

        return {
            "shortlisted": shortlisted,
            "reserve": reserve,
            "not_shortlisted": below_cutoff,
            "failed": failed,
            "ordered_candidates": shortlisted + reserve + below_cutoff + failed,
            "summary": summary,
        }
