"""ATS readability: how a parser, not a person, is likely to read a CV.

Jobscan's scanner popularised the shape — a match rate plus five scored
categories — and the shape is useful. What this module keeps from it is only
the shape. Every check here is a rule over the extracted text whose evidence
is shown next to the result, in the same spirit as the rest of the engine: a
number the user can check by hand beats a plausible one they cannot.

Checks, by category:

* **contact** — an email address, a phone-shaped number, and a link
  (LinkedIn/GitHub/portfolio/any URL). ATS parsers file contact details into
  fields; a CV whose email sits only inside a header image yields none here,
  because extraction already lost it — which is the point of reporting it.
* **sections** — the section kinds ``cv_sections`` recognises. An ATS looks
  for Skills/Experience/Education; prose with no headings parses as one blob.
* **content** — word count in a sane band, quantified results (counted with
  the same extractor the confirmation screen uses), and filler phrases that
  say nothing measurable.
* **formatting** — file type (DOCX parses most reliably; PDF is fine when
  single-column, which extracted text cannot prove, so PDF warns rather than
  fails) and very long lines, the usual fingerprint of tables/columns whose
  reading order extraction scrambles.

The score is the mean of the category scores; a check contributes pass = 1,
warn = 0.25, fail = 0. It describes *this document's readability*, never a
prediction about an employer's system — the same honesty rule the match
score follows. The module is pure (stdlib + sibling ``app.ml`` modules), so
the report for a stored upload is reproducible byte-for-byte.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.ml.achievements import extract_achievements
from app.ml.cv_sections import split_sections

#: Check outcomes.
PASS = "pass"
WARN = "warn"
FAIL = "fail"

#: The categories, in display order.
CATEGORIES = ("contact", "sections", "content", "formatting")

_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_PHONE = re.compile(r"(\+\d{1,3}[\s-]?)?(\(?\d{3}\)?[\s.-]?){2,4}\d{3,4}\b")
_URL = re.compile(r"(https?://|www\.)[^\s)]+", re.IGNORECASE)

#: Filler that crowds out evidence. Each is a phrase a reader skims past.
_FILLER_PHRASES = (
    "responsible for",
    "responsible of",
    "team player",
    "hard worker",
    "hardworking",
    "detail oriented",
    "detail-oriented",
    "self starter",
    "self-starter",
    "go getter",
    "go-getter",
    "people person",
    "synergy",
    "various tasks",
)

#: Word-count band an ATS/human reader can absorb: a first CV is rarely
#: under 250 words; past ~1,500 the signal-to-noise ratio collapses.
_MIN_WORDS = 250
_MAX_WORDS = 1500
#: Lines longer than this per extracted line usually mean a table or column
#: layout whose reading order was scrambled on the way to text.
_LONG_LINE_CHARS = 240


@dataclass(frozen=True, slots=True)
class AtsCheck:
    key: str
    label: str
    category: str
    status: str
    detail: str


@dataclass(frozen=True, slots=True)
class AtsCategory:
    name: str
    score_pct: int


@dataclass(frozen=True, slots=True)
class AtsReport:
    score_pct: int
    band: str
    word_count: int
    quantified_results: int
    categories: tuple[AtsCategory, ...]
    checks: tuple[AtsCheck, ...]


def _band(score_pct: int) -> str:
    if score_pct >= 80:
        return "strong"
    if score_pct >= 60:
        return "fair"
    if score_pct >= 40:
        return "needs work"
    return "poor"


def _category_scores(checks: list[AtsCheck]) -> tuple[AtsCategory, ...]:
    scores: list[AtsCategory] = []
    for name in CATEGORIES:
        members = [check for check in checks if check.category == name]
        if not members:
            continue
        earned = sum(
            1.0 if check.status == PASS else 0.25 if check.status == WARN else 0.0
            for check in members
        )
        scores.append(AtsCategory(name=name, score_pct=round(earned / len(members) * 100)))
    return tuple(scores)


def analyse(text: str, *, content_type: str | None = None) -> AtsReport:
    """Run every check over extracted CV ``text``.

    ``content_type`` is the uploaded file's MIME type; DOCX passes the
    file-type check, PDF warns (parsers differ on PDF, and extracted text
    cannot prove the layout was single-column).
    """
    body = text or ""
    checks: list[AtsCheck] = []

    def add(key: str, label: str, category: str, status: str, detail: str) -> None:
        checks.append(
            AtsCheck(key=key, label=label, category=category, status=status, detail=detail)
        )

    # --- contact -------------------------------------------------------- #
    if _EMAIL.search(body):
        add("email", "Email address", "contact", PASS, "An email address was found in the text.")
    else:
        add(
            "email",
            "Email address",
            "contact",
            FAIL,
            "No email address in the extracted text. If it sits in a page header or "
            "image, ATS parsers often drop it — put contact details in the body.",
        )
    phone = _PHONE.search(body)
    if phone and sum(char.isdigit() for char in phone.group(0)) >= 7:
        add("phone", "Phone number", "contact", PASS, "A phone-shaped number was found.")
    else:
        add(
            "phone",
            "Phone number",
            "contact",
            WARN,
            "No phone number recognised. Add one in the body if you want recruiters to call.",
        )
    if _URL.search(body) or "linkedin" in body.casefold() or "github" in body.casefold():
        add(
            "links",
            "Profile links",
            "contact",
            PASS,
            "A link (or LinkedIn/GitHub mention) was found.",
        )
    else:
        add(
            "links",
            "Profile links",
            "contact",
            WARN,
            "No links found. LinkedIn, GitHub or a portfolio link helps a parser place you.",
        )

    # --- sections ------------------------------------------------------- #
    sections = split_sections(body)
    kinds = {section.kind for section in sections}
    for kind in ("skills", "experience", "education"):
        if kind in kinds:
            add(
                f"section_{kind}",
                f"{kind.title()} section",
                "sections",
                PASS,
                f"A recognised {kind} section was found.",
            )
        else:
            add(
                f"section_{kind}",
                f"{kind.title()} section",
                "sections",
                FAIL,
                f"No recognised {kind} section heading. Parsers look for one; "
                "add a plain heading such as 'Skills' or 'Experience'.",
            )
    recognised = len([kind for kind in kinds if kind not in {"preamble", "other"}])
    if recognised >= 3:
        add(
            "section_structure",
            "Recognisable structure",
            "sections",
            PASS,
            f"{recognised} recognised sections found.",
        )
    elif recognised > 0:
        add(
            "section_structure",
            "Recognisable structure",
            "sections",
            WARN,
            f"Only {recognised} recognised section(s). More headings parse more reliably.",
        )
    else:
        add(
            "section_structure",
            "Recognisable structure",
            "sections",
            FAIL,
            "No recognised section headings — the document reads as one block of text.",
        )

    # --- content --------------------------------------------------------- #
    words = len(body.split())
    if _MIN_WORDS <= words <= _MAX_WORDS:
        add(
            "word_count",
            "Length",
            "content",
            PASS,
            f"{words} words — inside the usual absorbable band ({_MIN_WORDS}–{_MAX_WORDS}).",
        )
    elif words < _MIN_WORDS:
        add(
            "word_count",
            "Length",
            "content",
            WARN,
            f"{words} words. That is thin evidence for a parser (and a reader) to work with.",
        )
    else:
        add(
            "word_count",
            "Length",
            "content",
            WARN,
            f"{words} words. Past {_MAX_WORDS}, detail starts burying the evidence.",
        )

    quantified = len(extract_achievements(body))
    if quantified >= 2:
        add(
            "quantified_results",
            "Quantified results",
            "content",
            PASS,
            f"{quantified} measurable claims found (percentages, multiples, amounts, counts).",
        )
    elif quantified == 1:
        add(
            "quantified_results",
            "Quantified results",
            "content",
            WARN,
            "One measurable claim found. Add numbers to your strongest bullets.",
        )
    else:
        add(
            "quantified_results",
            "Quantified results",
            "content",
            WARN,
            "No measurable claims found. 'Cut query time by 80%' parses; "
            "'worked on queries' does not.",
        )

    lowered = body.casefold()
    filler = [phrase for phrase in _FILLER_PHRASES if phrase in lowered]
    if not body.strip():
        add(
            "filler_phrases",
            "Filler phrases",
            "content",
            WARN,
            "No content to assess.",
        )
    elif filler:
        add(
            "filler_phrases",
            "Filler phrases",
            "content",
            WARN,
            "Found: " + ", ".join(filler) + ". Replace with what you actually did, measured.",
        )
    else:
        add(
            "filler_phrases",
            "Filler phrases",
            "content",
            PASS,
            "None of the common filler phrases were found.",
        )

    # --- formatting ------------------------------------------------------ #
    declared = (content_type or "").casefold()
    if "wordprocessingml" in declared or declared.endswith("docx") or "docx" in declared:
        add(
            "file_type",
            "File type",
            "formatting",
            PASS,
            "DOCX is the most reliably parsed format.",
        )
    elif "pdf" in declared:
        add(
            "file_type",
            "File type",
            "formatting",
            WARN,
            "PDF parses well single-column, but tables/columns can scramble. "
            "If you have a DOCX twin, send that — or keep the PDF strictly single-column.",
        )
    else:
        add(
            "file_type",
            "File type",
            "formatting",
            WARN,
            "File type not recognised here; DOCX is the safest format for parsers.",
        )

    long_lines = sum(1 for line in body.splitlines() if len(line) > _LONG_LINE_CHARS)
    if not body.strip():
        add(
            "line_layout",
            "Line layout",
            "formatting",
            WARN,
            "No content to assess.",
        )
    elif long_lines == 0:
        add(
            "line_layout",
            "Line layout",
            "formatting",
            PASS,
            "No very long lines — no sign of table/column text flattened into runs.",
        )
    else:
        add(
            "line_layout",
            "Line layout",
            "formatting",
            WARN,
            f"{long_lines} line(s) over {_LONG_LINE_CHARS} characters, the usual sign of "
            "a table or multi-column layout. Parsers may read those out of order.",
        )

    categories = _category_scores(checks)
    overall = (
        round(sum(category.score_pct for category in categories) / len(categories))
        if categories
        else 0
    )
    return AtsReport(
        score_pct=int(overall),
        band=_band(int(overall)),
        word_count=words,
        quantified_results=quantified,
        categories=categories,
        checks=tuple(checks),
    )


__all__ = [
    "CATEGORIES",
    "FAIL",
    "PASS",
    "WARN",
    "AtsCategory",
    "AtsCheck",
    "AtsReport",
    "analyse",
]
