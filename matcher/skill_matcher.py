"""
skill_matcher.py
-----------------
Handles comparing a candidate's data against the required/preferred
skills listed in a job description (spec section 4.1 / Tricky Part 3).

Upgraded from plain exact-string matching to four match types, each
worth different credit toward the final score:

    exact    (1.0 credit) - JD skill appears verbatim in the candidate's
                             extracted skills list.
    synonym  (1.0 credit) - candidate lists a known alternate spelling
                             of the same skill (e.g. "ReactJS" for
                             "React.js") - treated as a full match.
    partial  (0.5 credit) - candidate doesn't have the exact skill, but
                             has something in the same technology
                             "family" (e.g. JD wants PostgreSQL,
                             candidate only lists SQL/databases).
    implicit (0.6 credit) - the skill never made it into the extracted
                             skills list at all (extract_skills() only
                             recognises a fixed vocabulary), but the
                             exact term shows up inside a project,
                             internship, or certification description -
                             i.e. the candidate almost certainly used it,
                             just never listed it as a "skill".
    none     (0.0 credit) - no evidence anywhere.

KNOWN LIMITATION (documented per spec, not hidden):
"Implicit" matching here is still a literal substring search over
project/experience/certification text - it does not attempt to infer
an unstated skill from context (e.g. recognising that a project
"has a Node/Express backend with a login system" implies JWT auth
without the word "JWT" ever appearing). That requires an NLP/LLM
step, which is a natural next upgrade on top of this.
"""


class SkillMatcher:
    # canonical skill name -> alternate spellings that should count as
    # the exact same skill (full credit either direction).
    SKILL_SYNONYMS = {
        "react": ["react.js", "reactjs", "react js"],
        "next.js": ["nextjs", "next js"],
        "node": ["node.js", "nodejs", "node js"],
        "javascript": ["js"],
        "typescript": ["ts"],
        "postgresql": ["postgres"],
        "mongodb": ["mongo"],
        "rest api": ["rest apis", "restful api", "restful apis", "rest api consumption",
                      "rest api design", "build and consume rest apis"],
        "git/github": ["git", "github", "git and github"],
        "ci/cd": ["cicd", "continuous integration", "continuous deployment", "ci/cd awareness"],
        "aws": ["amazon web services"],
        "gcp": ["google cloud", "google cloud platform"],
        "azure": ["microsoft azure"],
        "oauth": ["oauth2", "o auth"],
        "jwt": ["json web token", "json web tokens"],
        "redux": ["redux toolkit"],
        "unit testing": ["jest", "unit tests"],
        "docker": ["docker basics", "containerization"],
    }

    # Loosely related "families" used for PARTIAL credit - not the same
    # skill, but close enough to be worth something when there's no
    # exact/synonym hit.
    SKILL_FAMILIES = {
        "postgresql": "database", "mysql": "database", "mongodb": "database",
        "sql": "database", "nosql": "database", "database": "database",
        "databases": "database", "redis": "database", "firebase": "database",
        "sql or nosql db": "database",

        "react": "frontend_framework", "next.js": "frontend_framework",
        "vue": "frontend_framework", "angular": "frontend_framework",

        "node": "backend_runtime", "django": "backend_runtime",
        "flask": "backend_runtime", "fastapi": "backend_runtime",
        "spring boot": "backend_runtime", "java": "backend_runtime",
        "python": "backend_runtime", "node.js / python / java": "backend_runtime",

        "docker": "devops", "kubernetes": "devops", "ci/cd": "devops",
        "cloud basics": "devops",

        "aws": "cloud", "gcp": "cloud", "azure": "cloud", "firebase or cloud db": "cloud",

        "jwt": "auth", "oauth": "auth", "auth (jwt/oauth)": "auth",

        "postman": "api_tooling", "swagger": "api_tooling",
        "postman / swagger": "api_tooling", "api documentation": "api_tooling",
    }

    PARTIAL_MATCH_CREDIT = 0.5
    IMPLICIT_MATCH_CREDIT = 0.6

    def __init__(self, candidate):
        """
        Takes a full Candidate object (not just a skills list) because
        implicit matching needs to search the candidate's project,
        internship, and certification text too - not just the
        vocabulary-limited skills list that text_extractor.py builds.
        """
        self.candidate_skills = set(
            self._normalize(s) for s in (candidate.skills or [])
        )
        self.candidate_canonicals = {
            self._canonical(s) for s in self.candidate_skills
        }
        # Everything the "implicit" pass is allowed to search through.
        implicit_sources = (
            (candidate.projects or [])
            + (candidate.internship_experience or [])
            + (candidate.certifications or [])
        )
        self.implicit_text = " ".join(implicit_sources).lower()

    def _normalize(self, skill):
        return skill.strip().lower()

    def _canonical(self, skill):
        """Maps a skill string to its canonical form via the synonym table."""
        skill = self._normalize(skill)
        if skill in self.SKILL_SYNONYMS:
            return skill
        for canonical, synonyms in self.SKILL_SYNONYMS.items():
            if skill in synonyms:
                return canonical
        return skill

    def match_one(self, raw_skill):
        """
        Matches a single JD skill against the candidate. Returns a dict:
            {"skill": <original JD text>, "match_type": ..., "credit": 0.0-1.0}
        """
        skill_norm = self._normalize(raw_skill)
        canonical_target = self._canonical(skill_norm)

        if skill_norm in self.candidate_skills:
            return {"skill": raw_skill, "match_type": "exact", "credit": 1.0}

        if canonical_target in self.candidate_canonicals:
            return {"skill": raw_skill, "match_type": "synonym", "credit": 1.0}

        target_family = self.SKILL_FAMILIES.get(canonical_target)
        if target_family and any(
            self.SKILL_FAMILIES.get(cs) == target_family for cs in self.candidate_canonicals
        ):
            return {"skill": raw_skill, "match_type": "partial", "credit": self.PARTIAL_MATCH_CREDIT}

        if skill_norm and skill_norm in self.implicit_text:
            return {"skill": raw_skill, "match_type": "implicit", "credit": self.IMPLICIT_MATCH_CREDIT}

        return {"skill": raw_skill, "match_type": "none", "credit": 0.0}

    def match(self, target_skills):
        """
        Matches a whole list of JD skills (required or preferred).
        Returns a list of match dicts, one per input skill (skips
        blank entries).
        """
        return [
            self.match_one(skill)
            for skill in (target_skills or [])
            if skill and skill.strip()
        ]
