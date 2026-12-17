"""The closed loop: roadmap completion -> confirmed skill -> measured delta.

Completing a task may propose adding the task's targeted skill at a
proficiency the learner claims — but only for a verified gap skill from
the plan, only after the task is marked complete, and only for the plan's
owner. The progress endpoint then reads stored runs back, so the delta is
the history the recommendations screen already showed.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.recommendation import RecommendationResult, RecommendationRun
from app.models.roadmap import LearningRoadmap, LearningRoadmapTask
from app.models.skill import Skill
from app.models.user import User
from app.models.user_skill import UserSkill


def _seed_roadmap(
    db: Session,
    user: User,
    role_id: int,
    *,
    skill_slug: str = "pandas",
    gap_skills: list[str] | None = None,
    complete: bool = True,
) -> LearningRoadmap:
    roadmap = LearningRoadmap(
        user_id=user.id,
        job_role_id=role_id,
        title="Data Analyst — 4-week plan",
        duration_weeks=4,
        language="en",
        plan={
            "target_role": "Data Analyst",
            "tasks": [
                {
                    "task_key": "w1-01",
                    "week": 1,
                    "position": 1,
                    "title": "Read the pandas guide",
                    "objective": "",
                    "activities": [],
                    "deliverable": "A notebook.",
                    "completion_criteria": [],
                    "estimated_hours": 4.0,
                    "skill_slug": skill_slug,
                    "resource_ids": [],
                    "portfolio_hint": "",
                }
            ],
        },
        generated_by="test:fake",
        gap_skills=gap_skills if gap_skills is not None else ["pandas"],
    )
    db.add(roadmap)
    db.flush()
    db.add(
        LearningRoadmapTask(
            roadmap_id=roadmap.id,
            task_key="w1-01",
            week=1,
            position=1,
            title="Read the pandas guide",
            is_complete=complete,
        )
    )
    db.commit()
    db.refresh(roadmap)
    return roadmap


def test_completed_task_adds_its_verified_gap_skill(
    client: TestClient, auth_client, taxonomy_seed, role_seed, db: Session
) -> None:
    auth, user = auth_client()
    roadmap = _seed_roadmap(db, user, role_seed[2].id)

    response = client.post(
        f"/api/ai/roadmaps/{roadmap.id}/tasks/w1-01/skill-outcome",
        json={"proficiency": 4},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["slug"] == "pandas"
    assert body["name"] == "Pandas"
    assert body["proficiency"] == 4
    assert body["confirmed"] is True
    assert body["last_used_at"] is not None

    skill = db.scalar(select(Skill).where(Skill.slug == "pandas"))
    row = db.get(UserSkill, (user.id, skill.id))
    assert row is not None and row.proficiency == 4

    # Idempotent shape: claiming a new level updates the same row.
    again = client.post(
        f"/api/ai/roadmaps/{roadmap.id}/tasks/w1-01/skill-outcome",
        json={"proficiency": 3},
    )
    assert again.status_code == 200
    assert again.json()["proficiency"] == 3
    assert db.get(UserSkill, (user.id, skill.id)).proficiency == 3


def test_an_incomplete_task_cannot_add_a_skill(
    client: TestClient, auth_client, taxonomy_seed, role_seed, db: Session
) -> None:
    auth, user = auth_client()
    roadmap = _seed_roadmap(db, user, role_seed[2].id, complete=False)

    response = client.post(
        f"/api/ai/roadmaps/{roadmap.id}/tasks/w1-01/skill-outcome",
        json={"proficiency": 4},
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "task_not_complete"
    skill = db.scalar(select(Skill).where(Skill.slug == "pandas"))
    assert db.get(UserSkill, (user.id, skill.id)) is None


def test_a_skill_outside_the_verified_gaps_is_refused(
    client: TestClient, auth_client, taxonomy_seed, role_seed, db: Session
) -> None:
    auth, user = auth_client()
    roadmap = _seed_roadmap(
        db, user, role_seed[2].id, skill_slug="docker", gap_skills=["pandas"]
    )

    response = client.post(
        f"/api/ai/roadmaps/{roadmap.id}/tasks/w1-01/skill-outcome",
        json={"proficiency": 4},
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "skill_not_verified_gap"


def test_another_users_task_outcome_is_a_404(
    client: TestClient, auth_client, taxonomy_seed, role_seed, db: Session
) -> None:
    _owner_auth, owner = auth_client()
    roadmap = _seed_roadmap(db, owner, role_seed[2].id)
    stranger_auth, _stranger = auth_client(email="stranger@example.com")

    response = client.post(
        f"/api/ai/roadmaps/{roadmap.id}/tasks/w1-01/skill-outcome",
        json={"proficiency": 4},
    )
    assert response.status_code == 404


def _seed_run(db: Session, user: User, role_id: int, score: float, *, days_ago: int) -> None:
    run = RecommendationRun(
        user_id=user.id,
        profile_snapshot={},
        coverage_weight=Decimal("0.6"),
        tfidf_weight=Decimal("0.4"),
        engine_version="test",
        candidate_count=1,
        created_at=datetime.now(UTC) - timedelta(days=days_ago),
    )
    db.add(run)
    db.flush()
    db.add(
        RecommendationResult(
            run_id=run.id,
            job_role_id=role_id,
            rank=1,
            compatibility_score=Decimal(str(score)),
            skill_coverage=Decimal("0.5"),
            tfidf_similarity=Decimal("0.1"),
        )
    )
    db.commit()


def test_progress_reads_stored_runs_and_reports_the_delta(
    client: TestClient, auth_client, taxonomy_seed, role_seed, db: Session
) -> None:
    auth, user = auth_client()
    role = role_seed[2]
    _seed_run(db, user, role.id, 0.30, days_ago=14)
    _seed_run(db, user, role.id, 0.45, days_ago=0)

    response = client.get(
        f"/api/recommendations/progress?job_role_id={role.id}"
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["job_role_id"] == role.id
    assert [point["compatibility_pct"] for point in body["points"]] == [30.0, 45.0]
    assert body["first_pct"] == 30.0
    assert body["latest_pct"] == 45.0
    assert body["delta_pct"] == 15.0


def test_progress_for_an_unknown_role_is_a_404(
    client: TestClient, auth_client, taxonomy_seed, role_seed, db: Session
) -> None:
    auth, _user = auth_client()
    response = client.get("/api/recommendations/progress?job_role_id=999999")
    assert response.status_code == 404
