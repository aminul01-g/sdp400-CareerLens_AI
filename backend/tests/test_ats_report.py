"""ATS readability report: deterministic rules over extracted CV text."""

from __future__ import annotations

from app.ml.ats_report import FAIL, PASS, WARN, analyse

GOOD_CV = """Ayesha Rahman
ayesha@example.com · +8801712345678 · linkedin.com/in/ayesha
Machine Learning Engineer in Dhaka

Summary
ML engineer with three years of experience building forecasting systems.

Skills
Python, SQL, Scikit-learn, PyTorch, Docker, FastAPI

Experience
Machine Learning Engineer, Dhaka Data Labs (2022 - present)
- Cut nightly forecasting runtime by 80% for 12,000 downstream requests.
- Built a churn model that improved accuracy by 12% across 400,000 rows.
- Saved $200k a year in cloud spend by right-sizing inference workers.

Education
BSc Computer Science, University of Dhaka (2018 - 2022)

Certifications
AWS Machine Learning Specialty
"""

POOR_CV = """Ayesha Rahman

Responsible for various tasks as a team player and hard worker.
Worked on stuff and helped with things for a long time.
"""


def _check(report, key: str):
    return next(check for check in report.checks if check.key == key)


def test_a_well_formed_cv_passes_the_core_checks() -> None:
    report = analyse(GOOD_CV, content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document")
    assert _check(report, "email").status == PASS
    assert _check(report, "section_skills").status == PASS
    assert _check(report, "section_experience").status == PASS
    assert _check(report, "section_education").status == PASS
    assert _check(report, "quantified_results").status == PASS
    assert report.quantified_results >= 2
    assert report.score_pct >= 60
    assert report.band in {"fair", "strong"}
    assert {category.name for category in report.categories} == {
        "contact",
        "sections",
        "content",
        "formatting",
    }


def test_a_cv_with_no_structure_fails_loudly() -> None:
    report = analyse(POOR_CV, content_type="application/pdf")
    assert _check(report, "email").status == FAIL
    assert _check(report, "section_skills").status == FAIL
    assert _check(report, "section_structure").status == FAIL
    assert _check(report, "quantified_results").status == WARN
    assert _check(report, "filler_phrases").status == WARN
    assert "responsible for" in _check(report, "filler_phrases").detail
    assert report.band == "poor"
    assert report.score_pct < 40


def test_pdf_warns_where_docx_passes() -> None:
    pdf = analyse(GOOD_CV, content_type="application/pdf")
    docx = analyse(
        GOOD_CV,
        content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )
    assert _check(pdf, "file_type").status == WARN
    assert _check(docx, "file_type").status == PASS


def test_the_report_is_deterministic() -> None:
    first = analyse(GOOD_CV, content_type="application/pdf")
    second = analyse(GOOD_CV, content_type="application/pdf")
    assert first == second


def test_empty_text_reports_poor() -> None:
    report = analyse("", content_type=None)
    assert report.word_count == 0
    assert report.band == "poor"
    assert report.score_pct < 40
    assert all(check.status != PASS for check in report.checks)
