"""Extracting the whole profile out of a CV, not just its skills.

The CV pipeline used to read a document as "a bag of skill mentions": skills
were detected, achievements quantified, jobs proposed — but the profile the
user then had to type by hand (headline, bio, location, links), and the
education, certification and project records beside it, were never read out
of the document at all. A user who had just uploaded the one document that
already contains all of that still had to re-type it.

This module is the rule-based counterpart for those sections, in the same
spirit as ``work_history`` and ``achievements``:

* **Profile fields** come from the preamble (name, title, contact line) and
  the summary section: a headline, a bio, a location, GitHub/LinkedIn/
  portfolio links, a seniority band, an education level and a years-of-
  experience figure stated in words.
* **Education** comes from the education section: institution, degree,
  field of study, year range and grade, where the document states them.
* **Certifications** come from the certifications section: name and issuer
  where the document separates the two, otherwise a placeholder issuer the
  user can correct.
* **Projects** come from the projects section: title, description, the
  taxonomy skills the block mentions as its tech stack, and a repository
  URL where the document gives one.

Everything here is a **proposal** in the same sense as a detected skill:
pure functions of the text, deterministic on re-run (the service re-derives
them from the stored ``extracted_text`` instead of persisting a second copy
to keep in sync). Nothing is inferred beyond what is written — a seniority
band is only proposed when the document uses one of its words, and a field
that cannot be read is left ``None`` rather than guessed.

The module must not import SQLAlchemy or FastAPI.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

from app.ml.cv_sections import Section, split_sections
from app.ml.work_history import parse_date_range

_BULLET = re.compile(r"^\s*[-•*▪–—·‣]+\s*")
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
_URL = re.compile(r"(?:https?://|www\.)[^\s|•·,)\]]+|(?:github\.com|linkedin\.com|gitlab\.com)/[^\s|•·,)\]]+", re.I)
_PHONE = re.compile(r"(?:\+\d[\d\s().-]{6,}\d|\b0\d{10}\b)")
_YEAR_RANGE = re.compile(
    r"\b(?P<start>(?:19|20)\d{2})\s*(?:-|–|—|to|until)\s*"
    r"(?P<end>(?:19|20)\d{2}|present|current|now|ongoing)\b",
    re.I,
)
_YEAR = re.compile(r"\b((?:19|20)\d{2})\b")
_GRADE = re.compile(
    r"\b(?:CGPA|GPA)\s*(?:of|:|=)?\s*(\d(?:\.\d+)?(?:\s*/\s*(?:4(?:\.0)?|5(?:\.0)?))?)"
    r"|\b(First\s+Class(?:\s+Honours)?|Second\s+Class(?:\s+Upper)?|Upper\s+Second\s+Class|Distinction|Merit)\b"
    r"|\b(\d{2,3}(?:\.\d+)?%)\b",
    re.I,
)

_WORD_NUMBERS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11,
    "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15,
    "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19,
    "twenty": 20,
}
_YEARS_OF_EXPERIENCE = re.compile(
    r"\b(?P<n>\d{1,2}|" + "|".join(_WORD_NUMBERS) + r")\+?\s*years?\s+"
    r"(?:of\s+)?(?:experience|in\s+(?:the\s+)?(?:field|industry|software|data|machine|ai|ml))",
    re.I,
)

#: Degree words, longest first so "Ph.D." wins over a bare letter.
_DEGREE_TOKEN = re.compile(
    r"\b(Ph\.?D\.?|Doctorate|M\.?Sc\.?|M\.?S\.?|Master(?:['’]s)?|MBA|M\.?Eng\.?|"
    r"B\.?Sc\.?|B\.?S\.?|B\.?Eng\.?|Bachelor(?:['’]s)?|BBA|B\.?A\.?|M\.?A\.?|"
    r"Diploma|Associate\s+Degree)\b",
    re.I,
)
_INSTITUTION_HINT = re.compile(
    r"\b(university|college|institute|school|academy|polytechnic|madrasa|madrasah)\b", re.I
)

_SENIORITY_WORDS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bprincipal\b", re.I), "Principal"),
    (re.compile(r"\b(lead|tech lead|team lead)\b", re.I), "Lead"),
    (re.compile(r"\b(senior|staff)\b", re.I), "Senior"),
    (re.compile(r"\bjunior\b", re.I), "Junior"),
    (re.compile(r"\b(entry[- ]level|fresher|intern(?:ship)?)\b", re.I), "Entry"),
)

#: Words that appear in job titles; used to tell a headline line from a
#: location or contact line in the preamble.
_JOB_TITLE_WORDS = frozenset(
    {
        "administrator", "analyst", "architect", "assistant", "associate",
        "consultant", "coordinator", "data", "developer", "devops",
        "director", "engineer", "executive", "founder", "freelance",
        "graduate", "head", "intern", "junior", "lead", "machine",
        "manager", "marketing", "mobile", "officer", "operations",
        "principal", "product", "programmer", "project", "researcher",
        "scientist", "senior", "software", "specialist", "staff",
        "supervisor", "web", "full", "backend", "frontend", "front-end",
        "back-end",
    }
)


@dataclass(frozen=True, slots=True)
class ProfileProposal:
    """The narrative profile fields read out of a document."""

    #: The candidate's name as written. Informational only: the account
    #: identity is set at registration and an extraction never rewrites it.
    name: str | None = None
    headline: str | None = None
    bio: str | None = None
    location: str | None = None
    #: One of Entry/Junior/Mid/Senior/Lead/Principal, when the document
    #: uses one of those words about the candidate. ``Mid`` is never
    #: proposed: the document does not say "mid" about a person.
    seniority: str | None = None
    #: Derived from the highest degree found — Undergraduate/Postgraduate/
    #: PhD/High school/Other — or ``None`` when no degree was read.
    education_level: str | None = None
    years_experience: int | None = None
    links: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class EducationProposal:
    institution: str
    degree: str
    field_of_study: str | None = None
    start_year: int | None = None
    end_year: int | None = None
    grade: str | None = None


@dataclass(frozen=True, slots=True)
class CertificationProposal:
    name: str
    #: "Not specified" when the document names no issuer. The column is
    #: NOT NULL; the user corrects the placeholder when they review it.
    issuer: str = "Not specified"
    issued_on: date | None = None
    credential_url: str | None = None


@dataclass(frozen=True, slots=True)
class ProjectProposal:
    title: str
    description: str
    tech_stack: list[str] = field(default_factory=list)
    repo_url: str | None = None
    start_date: date | None = None
    end_date: date | None = None


@dataclass(frozen=True, slots=True)
class ProfileProposals:
    profile: ProfileProposal
    education: list[EducationProposal] = field(default_factory=list)
    certifications: list[CertificationProposal] = field(default_factory=list)
    projects: list[ProjectProposal] = field(default_factory=list)


# --------------------------------------------------------------------------- #
# small helpers
# --------------------------------------------------------------------------- #


def _clean(line: str) -> str:
    return _BULLET.sub("", line).strip()


def _blocks(text: str) -> list[str]:
    """Blocks separated by blank lines (one entry per block on most CVs)."""
    blocks: list[str] = []
    current: list[str] = []
    for line in text.splitlines():
        if not line.strip():
            if current:
                blocks.append("\n".join(current))
                current = []
            continue
        current.append(line)
    if current:
        blocks.append("\n".join(current))
    return blocks


def _bulleted_blocks(text: str) -> list[str]:
    """Blocks where each bullet starts a new entry, falling back to blanks."""
    lines = text.splitlines()
    if any(_BULLET.match(line) and line.strip() not in {"-", "•"} for line in lines):
        blocks: list[str] = []
        current: list[str] = []
        for line in lines:
            if _BULLET.match(line) and current:
                blocks.append("\n".join(current))
                current = [line]
            elif line.strip():
                current.append(line)
        if current:
            blocks.append("\n".join(current))
        # A bulleted list with a prose lead-in keeps the lead-in attached to
        # the first bullet, which is harmless for extraction.
        return [block for block in blocks if block.strip()]
    return _blocks(text)


def _collapse(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _truncate(text: str, limit: int) -> str:
    text = _collapse(text)
    return text[:limit].rstrip() if len(text) > limit else text


def _looks_like_location(segment: str) -> bool:
    """``Dhaka, Bangladesh`` / ``Austin, TX`` — title-case words with a comma."""
    cleaned = segment.strip(" \t,;")
    if not cleaned or len(cleaned) > 48 or _EMAIL.search(cleaned) or _URL.search(cleaned):
        return False
    if "," not in cleaned:
        return False
    words = re.findall(r"[A-Za-z][A-Za-z.'-]*", cleaned)
    if not (1 < len(words) <= 5):
        return False
    lowered = {word.casefold() for word in words}
    if lowered & _JOB_TITLE_WORDS:
        return False
    return all(word[:1].isupper() or word.isupper() for word in words)


def _segments(line: str) -> list[str]:
    return [part.strip() for part in re.split(r"[|•·]", line) if part.strip()]


def _normalise_url(raw: str) -> str:
    cleaned = raw.strip().rstrip(".,;")
    if cleaned.startswith(("http://", "https://")):
        return cleaned
    return "https://" + cleaned.lstrip("/") if "/" in cleaned else cleaned


def _classify_link(url: str, taken: set[str]) -> str:
    lowered = url.casefold()
    if "github.com" in lowered:
        return "github"
    if "linkedin.com" in lowered:
        return "linkedin"
    for key in ("portfolio", "website", "other"):
        if key not in taken:
            return key
    return "other"


def _years_from_text(text: str) -> int | None:
    match = _YEARS_OF_EXPERIENCE.search(text)
    if match is None:
        return None
    token = match.group("n").casefold()
    value = int(token) if token.isdigit() else _WORD_NUMBERS.get(token)
    return value if value is not None and 0 <= value <= 60 else None


def _seniority_from(text: str) -> str | None:
    for pattern, band in _SENIORITY_WORDS:
        if pattern.search(text):
            return band
    return None


# --------------------------------------------------------------------------- #
# profile fields (preamble + summary)
# --------------------------------------------------------------------------- #


def _profile_from(
    sections: list[Section], *, years_experience: int | None
) -> ProfileProposal:
    preamble = next((s for s in sections if s.kind == "preamble"), None)
    summary = next((s for s in sections if s.kind == "summary"), None)
    head_lines = (
        [_clean(line) for line in preamble.text.splitlines() if _clean(line)]
        if preamble is not None
        else []
    )

    name: str | None = None
    headline: str | None = None
    location: str | None = None
    links: dict[str, str] = {}

    # --- name: the first line, when it reads like a person's name -------- #
    if head_lines:
        first = head_lines[0]
        words = first.split()
        if (
            1 <= len(words) <= 5
            and len(first) <= 48
            and not _EMAIL.search(first)
            and not _URL.search(first)
            and not _PHONE.search(first)
            and "," not in first
            and sum(char.isalpha() for char in first) >= 3
            and not _DEGREE_TOKEN.search(first)
        ):
            # "JANE DOE" normalises to a name; "Jane Doe" is kept as written.
            name = first.title() if first.isupper() else first

    # --- contact segments: links and location live on these lines -------- #
    for line in head_lines[:6]:
        for url_match in _URL.finditer(line):
            url = _normalise_url(url_match.group(0))
            key = _classify_link(url, set(links))
            links.setdefault(key, url[:400])
        for segment in _segments(line):
            if location is None and _looks_like_location(segment):
                location = segment.strip(" \t,;")[:120]

    # --- headline: the title line under the name (or its first segment) -- #
    candidates: list[str] = []
    for line in head_lines[1:5]:
        candidates.append(line)
        candidates.extend(_segments(line))
    if name and head_lines:
        candidates[:0] = _segments(head_lines[0])
    for candidate in candidates:
        cleaned = candidate.strip(" \t—-–")
        words = cleaned.split()
        if not (1 <= len(words) <= 8) or len(cleaned) > 120:
            continue
        if _EMAIL.search(cleaned) or _URL.search(cleaned) or _PHONE.search(cleaned):
            continue
        if _looks_like_location(cleaned):
            continue
        if name and cleaned.casefold() == name.casefold():
            continue
        lowered = {word.strip(".,").casefold() for word in words}
        if lowered & _JOB_TITLE_WORDS or cleaned.istitle() or cleaned.isupper():
            headline = cleaned[:200]
            break

    # --- bio: the summary section, else sentence-like preamble lines ----- #
    bio: str | None = None
    if summary is not None and summary.text.strip():
        bio = _truncate(summary.text, 4000) or None
    else:
        sentences = [
            _collapse(line)
            for line in head_lines
            if len(line) > 60 and ("." in line or len(line.split()) > 10)
        ]
        if sentences:
            bio = _truncate(" ".join(sentences), 4000) or None

    seniority = _seniority_from(" ".join([headline or "", bio or "", name or ""]))

    stated_years = years_experience
    if stated_years is None:
        stated_years = _years_from_text(
            " ".join([bio or "", " ".join(head_lines[:6])])
        )

    return ProfileProposal(
        name=name,
        headline=headline,
        bio=bio,
        location=location,
        seniority=seniority,
        years_experience=stated_years,
        links=links,
    )


def _education_level(degree: str) -> str | None:
    lowered = degree.casefold()
    if re.search(r"\bph\.?d\.?\b|doctorate", lowered):
        return "PhD"
    if re.search(r"\b(m\.?sc\.?|master|mba|m\.?eng\.?|m\.?s\.?|m\.?a\.?)\b", lowered):
        return "Postgraduate"
    if re.search(r"\b(b\.?sc\.?|bachelor|b\.?eng\.?|bba|b\.?s\.?|b\.?a\.?)\b", lowered):
        return "Undergraduate"
    if "high school" in lowered or "secondary" in lowered:
        return "High school"
    if "diploma" in lowered or "associate" in lowered:
        return "Other"
    return None


# --------------------------------------------------------------------------- #
# education
# --------------------------------------------------------------------------- #


def _strip_years_and_grade(text: str) -> str:
    cleaned = _YEAR_RANGE.sub("", text)
    cleaned = re.sub(r"\(\s*(?:19|20)\d{2}\s*(?:[-–—][^)]*)?\)", "", cleaned)
    cleaned = _GRADE.sub("", cleaned)
    cleaned = re.sub(r"\b(?:19|20)\d{2}\b", "", cleaned)
    return _collapse(cleaned.strip(" \t,;|()[]-–—"))


def _field_of_study(degree: str) -> str | None:
    match = _DEGREE_TOKEN.search(degree)
    if match is None:
        return None
    # "BSc Computer Science" / "Bachelor of Business Administration".
    rest = degree[match.end() :].strip(" \t,;:-–—|")
    rest = re.sub(r"^(?:in|of)\s+", "", rest, flags=re.I).strip()
    rest = _strip_years_and_grade(rest)
    if not rest or len(rest) > 60 or len(rest.split()) > 6:
        return None
    return rest


def _education_from_block(block: str) -> EducationProposal | None:
    lines = [_clean(line) for line in block.splitlines() if _clean(line)]
    if not lines:
        return None
    joined = " ".join(lines)

    degree_line = next((line for line in lines if _DEGREE_TOKEN.search(line)), None)

    institution: str | None = None
    degree_text: str | None = None

    if degree_line is not None:
        # Institution on its own line (before or after the degree line).
        hints = [
            line
            for line in lines
            if line is not degree_line and _INSTITUTION_HINT.search(line)
        ]
        if hints:
            institution = _strip_years_and_grade(hints[0]) or None
            degree_text = _strip_years_and_grade(degree_line)
        else:
            # Same line, split on the usual separators. The date-range dash
            # is excluded by splitting on em/en dashes with spaces first and
            # only falling back to a hyphen that is not between two years.
            parts: list[str] = []
            for separator in (" — ", " – ", " | ", " at ", ", "):
                if separator in degree_line:
                    parts = [part.strip() for part in degree_line.split(separator) if part.strip()]
                    break
            if len(parts) >= 2:
                degree_part = next((p for p in parts if _DEGREE_TOKEN.search(p)), parts[0])
                other = next((p for p in parts if p is not degree_part), None)
                if other is not None and _INSTITUTION_HINT.search(other):
                    institution = _strip_years_and_grade(other) or None
                    degree_text = _strip_years_and_grade(degree_part)
            if institution is None:
                # Multi-line block with no institution keyword: the line that
                # is not the degree line is the institution ("Example
                # University" over "BSc Computer Science, 2013 - 2017").
                others = [line for line in lines if line is not degree_line]
                others = [line for line in others if not _YEAR_RANGE.search(line) or _DEGREE_TOKEN.search(line)]
                if others and len(lines) > 1:
                    institution = _strip_years_and_grade(others[0]) or None
                    degree_text = _strip_years_and_grade(degree_line)
    elif len(lines) >= 2 and _INSTITUTION_HINT.search(lines[0]):
        # No degree token anywhere: "Institution\n<something>" — the second
        # line is the best available reading of the qualification.
        institution = _strip_years_and_grade(lines[0]) or None
        degree_text = _strip_years_and_grade(lines[1])

    if not institution:
        return None
    if not degree_text:
        degree_text = _strip_years_and_grade(joined)
    degree_text = _truncate(degree_text, 120)
    if not degree_text or len(degree_text) < 2:
        return None
    institution = _truncate(institution, 180)

    start_year: int | None = None
    end_year: int | None = None
    range_match = _YEAR_RANGE.search(joined)
    if range_match is not None:
        start_year = int(range_match.group("start"))
        end_group = range_match.group("end")
        end_year = None if end_group.casefold() in {"present", "current", "now", "ongoing"} else int(end_group)
    else:
        years = [int(year) for year in _YEAR.findall(joined)]
        years = [year for year in years if 1950 <= year <= 2100]
        if years:
            end_year = years[-1]
    if start_year and end_year and end_year < start_year:
        start_year, end_year = end_year, start_year

    grade_match = _GRADE.search(joined)
    grade = None
    if grade_match is not None:
        grade = _collapse(grade_match.group(0))[:40] or None

    return EducationProposal(
        institution=institution,
        degree=degree_text,
        field_of_study=_field_of_study(degree_text),
        start_year=start_year,
        end_year=end_year,
        grade=grade,
    )


def _education_groups(text: str) -> list[str]:
    """Group education lines into one entry per qualification.

    Entries are often *not* blank-line separated::

        Example University
        BSc Computer Science, 2013 - 2017
        University of Dhaka — MSc in Computer Science (2018-2020)

    So segmentation is by content: once the current entry has both an
    institution and a degree, the next institution- or degree-shaped line
    starts a new entry. A blank line flushes a complete entry and is
    otherwise ignored, so an institution separated from its degree by a
    blank line still groups together.
    """
    groups: list[str] = []
    current: list[str] = []

    def complete(lines: list[str]) -> bool:
        joined = " ".join(lines)
        return bool(_INSTITUTION_HINT.search(joined) and _DEGREE_TOKEN.search(joined))

    for raw in text.splitlines():
        line = _clean(raw)
        if not line:
            if current and complete(current):
                groups.append("\n".join(current))
                current = []
            continue
        starts_new = current and complete(current) and bool(
            _INSTITUTION_HINT.search(line) or _DEGREE_TOKEN.search(line)
        )
        if starts_new or (current and _BULLET.match(raw) and complete(current)):
            groups.append("\n".join(current))
            current = [line]
        else:
            current.append(line)
    if current:
        groups.append("\n".join(current))
    return groups


def _certification_groups(text: str) -> list[str]:
    """Group certification lines into one entry per certification.

    ``AWS Certified ML\\nAmazon Web Services`` is one certification over two
    lines, while two consecutive ``... Certificate`` lines are two. A line
    carrying a certification word starts a new entry once one is underway;
    a short line without one is read as the issuer of the line above it.
    """
    certish = re.compile(r"certif|credential|licen[cs]e|diploma", re.I)

    def complete(lines: list[str]) -> bool:
        """Whether the block already names both a certification and its issuer."""
        joined = " ".join(lines)
        return len(lines) >= 2 or bool(
            re.search(r"\([^)]{2,60}\)", joined)
            or any(separator in joined for separator in (" — ", " – ", " | ", " issued by "))
        )

    groups: list[str] = []
    current: list[str] = []
    for raw in text.splitlines():
        line = _clean(raw)
        if not line:
            if current:
                groups.append("\n".join(current))
                current = []
            continue
        is_bare_year = bool(re.fullmatch(r"(?:19|20)\d{2}\.?", line))
        if current and not is_bare_year and (complete(current) or certish.search(line)):
            groups.append("\n".join(current))
            current = [line]
        else:
            current.append(line)
    if current:
        groups.append("\n".join(current))
    return groups


# --------------------------------------------------------------------------- #
# certifications
# --------------------------------------------------------------------------- #


def _certification_from_block(block: str) -> CertificationProposal | None:
    lines = [_clean(line) for line in block.splitlines() if _clean(line)]
    if not lines:
        return None
    text = " ".join(lines)

    url_match = _URL.search(text)
    credential_url = _normalise_url(url_match.group(0))[:400] if url_match else None
    if url_match:
        text = _collapse(text[: url_match.start()] + " " + text[url_match.end() :])

    issued_on: date | None = None
    year_match = _YEAR.search(text)
    if year_match is not None:
        year = int(year_match.group(1))
        if 1950 <= year <= 2100:
            issued_on = date(year, 1, 1)

    name: str | None = None
    issuer: str | None = None

    # "AWS Certified ML\nAmazon Web Services" — two short lines.
    if (
        len(lines) >= 2
        and url_match is None
        and len(lines[0].split()) <= 10
        and len(lines[1].split()) <= 6
    ):
        name = _truncate(_strip_years_and_grade(lines[0]), 160) or None
        issuer = _truncate(_strip_years_and_grade(lines[1]), 160) or None

    if name is None:
        # Strip years/grades but keep parentheses: "(Google)" is an issuer,
        # and the shared stripper would eat the closing paren off it.
        cleaned = _YEAR_RANGE.sub("", text)
        cleaned = _GRADE.sub("", cleaned)
        cleaned = re.sub(r"\b(?:19|20)\d{2}\b", "", cleaned)
        cleaned = _collapse(cleaned.strip(" \t,;|"))
        # Parenthetical issuer: "TensorFlow Certificate (Google)".
        paren = re.search(r"\(([^)]{2,60})\)", cleaned)
        for separator in (" — ", " – ", " | ", ", issued by ", " issued by ", " by ", " - "):
            if separator in cleaned:
                left, _, right = cleaned.partition(separator)
                left = left.strip(" \t,;|")
                right = right.strip(" \t,;|()[]")
                # A trailing year fragment after the issuer is not issuer.
                right = _strip_years_and_grade(right)
                if left and right and len(left.split()) >= 2 and len(right.split()) <= 8:
                    name, issuer = left, right
                    break
        if name is None:
            if paren is not None:
                issuer = _truncate(paren.group(1).strip(" \t,;"), 160) or None
                cleaned = _collapse(cleaned[: paren.start()] + " " + cleaned[paren.end() :])
            name = _truncate(cleaned.strip(" \t,;|"), 160) or None

    if not name or len(name) < 3:
        return None
    if name.casefold() in {"certifications", "certificates", "licenses and certifications"}:
        return None
    return CertificationProposal(
        name=name,
        issuer=(issuer or "Not specified")[:160],
        issued_on=issued_on,
        credential_url=credential_url,
    )


# --------------------------------------------------------------------------- #
# projects
# --------------------------------------------------------------------------- #


def _project_from_block(block: str) -> ProjectProposal | None:
    lines = [_clean(line) for line in block.splitlines() if _clean(line)]
    if not lines:
        return None
    title = _truncate(_strip_years_and_grade(lines[0]), 160)
    if len(title) < 3:
        return None

    description = _collapse(" ".join(lines[1:]))
    if not description:
        description = f"{title} — as listed on the CV."
    description = description[:5000]

    url_match = _URL.search(block)
    repo_url: str | None = None
    if url_match is not None:
        repo_url = _normalise_url(url_match.group(0))[:400]

    start_date, end_date, _is_current = parse_date_range(block)

    # Tech stack from the taxonomy, lazily imported: the extractor owns the
    # matcher and this module should stay cheap to import for unit tests
    # that only exercise the other sections.
    tech_stack: list[str] = []
    try:
        from app.ml.extractor import extract_skills

        tech_stack = [skill.slug for skill in extract_skills(block)][:30]
    except Exception:  # pragma: no cover - extractor is optional at import time
        tech_stack = []

    return ProjectProposal(
        title=title,
        description=description,
        tech_stack=tech_stack,
        repo_url=repo_url,
        start_date=start_date,
        end_date=end_date,
    )


# --------------------------------------------------------------------------- #
# entry point
# --------------------------------------------------------------------------- #


def extract_profile_proposals(
    text: str, *, years_experience: int | None = None
) -> ProfileProposals:
    """Read every profile-shaped thing a document states.

    ``years_experience`` lets the caller supply the figure already derived
    from the work history (``total_months // 12``); when it is not supplied
    the figure stated in the summary/preamble is used instead.
    """
    if not text or not text.strip():
        return ProfileProposals(profile=ProfileProposal())

    sections = split_sections(text)
    profile = _profile_from(sections, years_experience=years_experience)

    education: list[EducationProposal] = []
    seen_education: set[tuple[str, str]] = set()
    for section in sections:
        if section.kind != "education":
            continue
        for block in _education_groups(section.text):
            proposal = _education_from_block(block)
            if proposal is None:
                continue
            key = (proposal.institution.casefold(), proposal.degree.casefold())
            if key in seen_education:
                continue
            seen_education.add(key)
            education.append(proposal)

    if education and profile.education_level is None:
        levels = [_education_level(entry.degree) for entry in education]
        rank = {"High school": 0, "Other": 1, "Undergraduate": 2, "Postgraduate": 3, "PhD": 4}
        best = max((level for level in levels if level), key=lambda level: rank[level], default=None)
        profile = ProfileProposal(
            name=profile.name,
            headline=profile.headline,
            bio=profile.bio,
            location=profile.location,
            seniority=profile.seniority,
            education_level=best,
            years_experience=profile.years_experience,
            links=profile.links,
        )

    certifications: list[CertificationProposal] = []
    seen_certs: set[tuple[str, str]] = set()
    for section in sections:
        if section.kind != "certifications":
            continue
        for block in _certification_groups(section.text):
            cert_proposal = _certification_from_block(block)
            if cert_proposal is None:
                continue
            cert_key = (cert_proposal.name.casefold(), cert_proposal.issuer.casefold())
            if cert_key in seen_certs:
                continue
            seen_certs.add(cert_key)
            certifications.append(cert_proposal)

    projects: list[ProjectProposal] = []
    seen_projects: set[str] = set()
    for section in sections:
        if section.kind != "projects":
            continue
        for block in _bulleted_blocks(section.text):
            project_proposal = _project_from_block(block)
            if project_proposal is None:
                continue
            title_key = project_proposal.title.casefold()
            if title_key in seen_projects:
                continue
            seen_projects.add(title_key)
            projects.append(project_proposal)

    return ProfileProposals(
        profile=profile,
        education=education,
        certifications=certifications,
        projects=projects,
    )


__all__ = [
    "CertificationProposal",
    "EducationProposal",
    "ProfileProposal",
    "ProfileProposals",
    "ProjectProposal",
    "extract_profile_proposals",
]
