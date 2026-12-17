"""Whole-profile CV import: everything in the document, not just skills.

The upload used to detect skills (and propose jobs) and nothing else — the
headline, bio, location, links, education, certifications and projects a CV
already states still had to be typed by hand. These tests pin the fix:

1. **Extraction reads the whole document** — profile fields from the
   preamble/summary, education records, certifications and projects from
   their sections, with the tech stack of a project read by the taxonomy.
2. **Upload autofills blank profile fields only** — narrative scalars replace
   empty values; nothing the user typed is overwritten, and no scoring input
   (skills, work history) is touched by an upload.
3. **One apply call imports the accepted remainder** — education,
   certifications, projects, staged work history and skills land together,
   duplicates are skipped, and a second apply changes nothing.
"""

from __future__ import annotations

import io

import pytest
from fastapi.testclient import TestClient

from app.ml.profile_extract import extract_profile_proposals

RICH_CV = """Farhana Akter
Senior Machine Learning Engineer
farhana@example.com | Dhaka, Bangladesh
github.com/farhana | linkedin.com/in/farhana

SUMMARY
Machine learning engineer with six years of experience specialising in computer vision and NLP.

SKILLS
Python, scikit-learn, PyTorch, pandas, SQL, Docker

EXPERIENCE
Acme Analytics — Jan 2019 - Present
Senior Machine Learning Engineer
Built a CNN image classifier with PyTorch and cut latency by 80%.

CERTIFICATIONS
AWS Certified Machine Learning — Amazon Web Services (2023)
TensorFlow Developer Certificate (Google)

PROJECTS
Supply Chain Forecasting
Built a forecasting pipeline in Python and scikit-learn for a retail client.

EDUCATION
Example University
BSc Computer Science, 2013 - 2017
University of Dhaka — MSc in Computer Science (2018-2020), CGPA 3.8
"""

DOCX_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


@pytest.fixture(scope="module")
def rich_docx_bytes() -> bytes:
    import docx

    document = docx.Document()
    for line in RICH_CV.splitlines():
        if line:
            document.add_paragraph(line)
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


@pytest.fixture
def import_client(client: TestClient, make_user, taxonomy_seed) -> TestClient:
    user = make_user(email="import@example.com", name="Import User")
    token = client.post(
        "/api/auth/login", json={"email": user.email, "password": "Str0ngPassw0rd"}
    ).json()["access_token"]
    client.headers.update({"Authorization": f"Bearer {token}"})
    return client


def _upload(cv_client: TestClient, docx_bytes: bytes) -> dict:
    response = cv_client.post(
        "/api/cv/upload", files={"file": ("farhana.docx", docx_bytes, DOCX_TYPE)}
    )
    assert response.status_code == 201, response.text
    return response.json()


# --------------------------------------------------------------------------- #
# The pure extractor
# --------------------------------------------------------------------------- #


def test_the_whole_profile_is_read_out_of_the_document() -> None:
    proposals = extract_profile_proposals(RICH_CV)

    profile = proposals.profile
    assert profile.name == "Farhana Akter"
    assert profile.headline == "Senior Machine Learning Engineer"
    assert profile.location == "Dhaka, Bangladesh"
    assert profile.seniority == "Senior"
    assert profile.years_experience == 6
    assert profile.education_level == "Postgraduate"
    assert "computer vision" in (profile.bio or "")
    assert profile.links["github"] == "https://github.com/farhana"
    assert profile.links["linkedin"] == "https://linkedin.com/in/farhana"


def test_education_records_are_read_with_years_and_grade() -> None:
    proposals = extract_profile_proposals(RICH_CV)

    assert len(proposals.education) == 2
    first, second = proposals.education
    assert first.institution == "Example University"
    assert first.degree == "BSc Computer Science"
    assert first.field_of_study == "Computer Science"
    assert (first.start_year, first.end_year) == (2013, 2017)
    assert second.institution == "University of Dhaka"
    assert second.degree == "MSc in Computer Science"
    assert (second.start_year, second.end_year) == (2018, 2020)
    assert second.grade == "CGPA 3.8"


def test_certifications_are_read_with_issuers() -> None:
    proposals = extract_profile_proposals(RICH_CV)

    by_name = {cert.name: cert for cert in proposals.certifications}
    assert by_name["AWS Certified Machine Learning"].issuer == "Amazon Web Services"
    assert by_name["AWS Certified Machine Learning"].issued_on is not None
    assert by_name["TensorFlow Developer Certificate"].issuer == "Google"


def test_projects_carry_their_tech_stack() -> None:
    proposals = extract_profile_proposals(RICH_CV)

    assert len(proposals.projects) == 1
    project = proposals.projects[0]
    assert project.title == "Supply Chain Forecasting"
    assert "forecasting pipeline" in project.description
    assert {"python", "scikit-learn"} <= set(project.tech_stack)


def test_an_empty_document_proposes_nothing() -> None:
    proposals = extract_profile_proposals("")
    assert proposals.profile.headline is None
    assert proposals.education == []
    assert proposals.certifications == []
    assert proposals.projects == []


# --------------------------------------------------------------------------- #
# Upload: autofill blanks, stage the rest, touch no scoring input
# --------------------------------------------------------------------------- #


def test_upload_autofills_blank_profile_fields(
    import_client: TestClient, rich_docx_bytes: bytes
) -> None:
    body = _upload(import_client, rich_docx_bytes)

    assert "headline" in body["profile_autofilled"]
    assert "bio" in body["profile_autofilled"]
    assert "location" in body["profile_autofilled"]
    assert "links" in body["profile_autofilled"]

    profile = import_client.get("/api/profile").json()
    assert profile["headline"] == "Senior Machine Learning Engineer"
    assert profile["location"] == "Dhaka, Bangladesh"
    assert profile["seniority"] == "Senior"
    assert profile["education_level"] == "Postgraduate"
    # Derived from the dated work history (Jan 2019 - Present), which is
    # stronger evidence than the summary's stale "six years".
    assert profile["years_experience"] >= 7
    assert profile["links"]["github"] == "https://github.com/farhana"
    assert "computer vision" in profile["bio"]

    # The proposals ride along in the upload response for the confirm screen…
    assert body["profile_proposal"]["headline"] == "Senior Machine Learning Engineer"
    assert len(body["education_proposals"]) == 2
    assert len(body["certification_proposals"]) == 2
    assert len(body["project_proposals"]) == 1
    assert body["work_history"][0]["title"] == "Senior Machine Learning Engineer"

    # …but no scoring input has been written by the upload itself.
    assert import_client.get("/api/skills").json() == []
    history = import_client.get("/api/work-history").json()
    assert history and all(row["confirmed"] is False for row in history)


def test_upload_never_overwrites_a_typed_profile(
    import_client: TestClient, rich_docx_bytes: bytes
) -> None:
    import_client.patch("/api/profile", json={"headline": "My own headline", "bio": "Mine."})

    body = _upload(import_client, rich_docx_bytes)

    assert "headline" not in body["profile_autofilled"]
    assert "bio" not in body["profile_autofilled"]
    profile = import_client.get("/api/profile").json()
    assert profile["headline"] == "My own headline"
    assert profile["bio"] == "Mine."


# --------------------------------------------------------------------------- #
# Apply: one call imports everything accepted, idempotently
# --------------------------------------------------------------------------- #


def test_apply_imports_everything_in_one_call(
    import_client: TestClient, rich_docx_bytes: bytes
) -> None:
    body = _upload(import_client, rich_docx_bytes)
    accepted_skills = [
        {"skill_id": skill["skill_id"], "accepted": True, "proficiency": 4}
        for skill in body["detected_skills"][:2]
    ]

    result = import_client.post(
        f"/api/cv/{body['resume_upload_id']}/apply",
        json={"skills": accepted_skills},
    )
    assert result.status_code == 200, result.text
    outcome = result.json()
    assert outcome["education_added"] == 2
    assert outcome["certifications_added"] == 2
    assert outcome["projects_added"] == 1
    assert outcome["work_history_confirmed"] == 1
    assert outcome["skills_added"] == 2
    assert outcome["total_applied"] >= 7

    education = import_client.get("/api/education").json()["items"]
    assert {row["institution"] for row in education} == {
        "Example University",
        "University of Dhaka",
    }
    certs = import_client.get("/api/certifications").json()["items"]
    assert {row["issuer"] for row in certs} == {"Amazon Web Services", "Google"}
    projects = import_client.get("/api/projects").json()["items"]
    assert projects[0]["title"] == "Supply Chain Forecasting"
    assert "python" in projects[0]["tech_stack"]

    history = import_client.get("/api/work-history").json()
    assert history[0]["confirmed"] is True
    assert history[0]["title"] == "Senior Machine Learning Engineer"

    skills = import_client.get("/api/skills").json()
    assert len(skills) == 2
    assert all(skill["source"] == "cv_extracted" for skill in skills)


def test_apply_is_idempotent(import_client: TestClient, rich_docx_bytes: bytes) -> None:
    body = _upload(import_client, rich_docx_bytes)
    payload = {
        "skills": [
            {"skill_id": body["detected_skills"][0]["skill_id"], "accepted": True}
        ]
    }
    first = import_client.post(f"/api/cv/{body['resume_upload_id']}/apply", json=payload)
    assert first.status_code == 200, first.text

    second = import_client.post(f"/api/cv/{body['resume_upload_id']}/apply", json=payload)
    assert second.status_code == 200, second.text
    outcome = second.json()
    assert outcome["education_added"] == 0
    assert outcome["education_skipped"] == 2
    assert outcome["certifications_added"] == 0
    assert outcome["projects_added"] == 0
    assert outcome["work_history_confirmed"] == 0
    assert outcome["skills_added"] == 0

    assert len(import_client.get("/api/education").json()["items"]) == 2
    assert len(import_client.get("/api/skills").json()) == 1
    assert len(import_client.get("/api/work-history").json()) == 1


def test_apply_respects_the_users_selection(
    import_client: TestClient, rich_docx_bytes: bytes
) -> None:
    body = _upload(import_client, rich_docx_bytes)

    result = import_client.post(
        f"/api/cv/{body['resume_upload_id']}/apply",
        json={
            "profile_mode": "skip",
            "education_indexes": [0],
            "certification_indexes": [],
            "project_indexes": [],
            "work_history_ids": [],
            "skills": [],
        },
    )
    assert result.status_code == 200, result.text
    outcome = result.json()
    assert outcome["education_added"] == 1
    assert outcome["certifications_added"] == 0
    assert outcome["projects_added"] == 0
    assert outcome["work_history_confirmed"] == 0
    assert import_client.get("/api/skills").json() == []


def test_apply_of_another_users_upload_is_404(
    import_client: TestClient, rich_docx_bytes: bytes, client: TestClient, make_user, taxonomy_seed
) -> None:
    body = _upload(import_client, rich_docx_bytes)

    other = make_user(email="other-import@example.com")
    token = client.post(
        "/api/auth/login", json={"email": other.email, "password": "Str0ngPassw0rd"}
    ).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    response = client.post(
        f"/api/cv/{body['resume_upload_id']}/apply", json={}, headers=headers
    )
    assert response.status_code == 404


def test_detail_read_carries_the_proposals(
    import_client: TestClient, rich_docx_bytes: bytes
) -> None:
    body = _upload(import_client, rich_docx_bytes)

    detail = import_client.get(f"/api/cv/{body['resume_upload_id']}").json()
    assert detail["profile_proposal"]["location"] == "Dhaka, Bangladesh"
    assert len(detail["education_proposals"]) == 2
    assert len(detail["project_proposals"]) == 1
    assert detail["work_history"][0]["employer"] == "Acme Analytics"
