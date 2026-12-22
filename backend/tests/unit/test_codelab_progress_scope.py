from datetime import datetime
import hashlib
import hmac
from types import SimpleNamespace

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from fastapi.routing import APIRoute
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app import auth
from app.database import get_db
from app.models import CourseCatalogItem, Group, GroupProgram, GroupStatus, GroupStudent, Program, ProgramStatus, Student, StudentStatus, UserRole
from app.routers import codelab, student_portal, students
from app.services import codelab_sso


PAYLOAD = {
    "points_total": 999, "rank_name": "global",
    "recent_submissions": [
        {"id": 9, "course_id": 29, "task_title": "Своя посылка", "status": "done", "created_at": "2026-12-20T11:00:00Z"},
        {"id": 10, "course_id": 30, "task_title": "Посылка прежнего курса", "status": "done", "created_at": "2026-12-20T11:00:00Z"},
        {"id": 11, "task_title": "Неопределённая посылка", "status": "done", "created_at": "2026-12-20T11:00:00Z"},
    ],
    "courses": [{
        "course_id": 29, "course_title": "ВПР", "points": 25, "required_items_total": 2,
        "required_items_completed": 1, "graded_items_total": 1, "graded_items_completed": 0,
        "theory_total": 1, "theory_completed": 1, "native_quiz_total": 1, "native_quiz_attempted": 1,
        "topics_total": 1, "topics_completed": 0,
        "items": [
            {"item_id": 1, "title": "Лекция", "type": "theory", "completed": True,
             "is_interactive_lecture": True, "interactive_practice": {
                "revision": "abcdef", "practice_total": 1, "practice_passed": 1,
                "project_total": 1, "project_passed": 0, "stage_total": 4, "stages_completed": 2,
                "questions": [{"id": "a", "title": "Вопрос", "answer": "Верно", "last_checked_answer": "Верно", "last_error_answer": "Неверно", "attempts": 2, "hints_used": 1, "is_correct": True}],
                "stages": [{"label": "Запись", "completed": True, "attempts": 2, "answer": "Микрофон", "last_error_answer": "Принтер"}],
                "explanation": "личное объяснение", "rubric_selected": ["Проверено"], "exam_score": 2, "exam_total": 3, "official": False,
            }},
            {"item_id": 2, "title": "Тест", "type": "quiz", "attempts": 2, "last_score": 50, "best_score": 100,
             "quiz_attempts": [{"id": 8, "created_at": "2026-12-20T11:00:00Z", "score": 50,
                                "questions": [{"title": "Вопрос", "selected": ["Неверно"], "correct": ["Секретный ответ"], "is_correct": False}]}]},
        ],
    }, {"course_id": 30, "course_title": "Предыдущее направление", "points": 974, "items": [{"item_id": 3, "title": "Прежний тест", "type": "quiz", "attempts": 1, "quiz_attempts": [{"id": 80, "created_at": "2026-10-20T11:00:00Z", "score": 100, "questions": [{"title": "История", "selected": ["Ответ"], "correct": ["Ответ"], "is_correct": True}]}]}]}],
}


@pytest.fixture
def api(monkeypatch):
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    with engine.begin() as conn:
        for model in (Student, Group, GroupStudent, Program, GroupProgram, CourseCatalogItem):
            model.__table__.create(conn)
        conn.execute(Student.__table__.insert(), [
            {"id": 1, "full_name": "Своя группа", "parent_id": 30, "status": StudentStatus.ACTIVE},
            {"id": 2, "full_name": "Другой тренер", "parent_id": 31, "status": StudentStatus.ACTIVE},
            {"id": 3, "full_name": "Архивная группа", "parent_id": 31, "status": StudentStatus.ACTIVE},
            {"id": 4, "full_name": "Вышел из группы", "parent_id": 30, "status": StudentStatus.ACTIVE},
            {"id": 5, "full_name": "Архивный ученик", "parent_id": 30, "status": StudentStatus.ARCHIVED},
            {"id": 6, "full_name": "Два тренера", "parent_id": 30, "status": StudentStatus.ACTIVE},
            {"id": 7, "full_name": "Нет программы", "parent_id": 30, "status": StudentStatus.ACTIVE},
        ])
        conn.execute(Group.__table__.insert(), [
            {"id": 10, "name": "Тренер 7", "trainer_id": 7, "status": GroupStatus.ACTIVE},
            {"id": 11, "name": "Тренер 8", "trainer_id": 8, "status": GroupStatus.ACTIVE},
            {"id": 12, "name": "Архив", "trainer_id": 7, "status": GroupStatus.ARCHIVED},
            {"id": 13, "name": "Нет привязки", "trainer_id": 7, "status": GroupStatus.ACTIVE},
        ])
        conn.execute(GroupStudent.__table__.insert(), [
            {"group_id": 10, "student_id": 1, "left_at": None},
            {"group_id": 11, "student_id": 2, "left_at": None},
            {"group_id": 12, "student_id": 3, "left_at": None},
            {"group_id": 10, "student_id": 4, "left_at": datetime(2026, 12, 20)},
            {"group_id": 10, "student_id": 5, "left_at": None},
            {"group_id": 10, "student_id": 6, "left_at": None},
            {"group_id": 11, "student_id": 6, "left_at": None},
            {"group_id": 13, "student_id": 7, "left_at": None},
        ])
        conn.execute(Program.__table__.insert(), [
            {"id": 20, "name": "ВПР", "version": 1, "status": ProgramStatus.ACTIVE},
            {"id": 21, "name": "Другая программа", "version": 1, "status": ProgramStatus.ACTIVE},
        ])
        conn.execute(GroupProgram.__table__.insert(), [{"group_id": 10, "program_id": 20}, {"group_id": 11, "program_id": 21}])
        conn.execute(CourseCatalogItem.__table__.insert(), [
            {"id": 40, "code": "codelab-29", "name": "ВПР", "program_id": 20, "is_active": True},
            {"id": 41, "code": "codelab-30", "name": "Другая программа", "program_id": 21, "is_active": True},
        ])
    actor = SimpleNamespace(id=7, role=UserRole.TRAINER)
    calls = []

    def db_override():
        with Session(engine) as db:
            yield db

    async def fetch(student_id, *, detail=False):
        calls.append((student_id, detail))
        return PAYLOAD

    async def analytics(_user, _course_id):
        return {"total": 3}

    app = FastAPI()
    app.include_router(codelab.router, prefix="/codelab")
    app.include_router(student_portal.router, prefix="/student-portal")
    app.dependency_overrides[get_db] = db_override
    # FastAPI captures callable identities at route registration. The full unit suite
    # reloads app.auth in test_auth_security, so the current module attribute is
    # not necessarily the dependency registered in the existing routers.
    def override_auth(dependant):
        if getattr(dependant.call, "__module__", None) == "app.auth" and getattr(dependant.call, "__name__", None) == "get_current_active_user":
            app.dependency_overrides[dependant.call] = lambda: actor
        for child in dependant.dependencies:
            override_auth(child)

    for route in app.routes:
        if isinstance(route, APIRoute):
            override_auth(route.dependant)

    monkeypatch.setattr(auth, "has_permission", lambda user, perm: (
        perm == "parent_dashboard.access" if user.role == UserRole.PARENT else perm in ("codelab.access", "student_portal.view_student")
    ))
    monkeypatch.setattr(codelab, "fetch_student_codelab_progress", fetch)
    monkeypatch.setattr(codelab.cl, "get_course_analytics", analytics)
    with TestClient(app) as client:
        yield client, actor, calls, engine
    engine.dispose()


def test_trainer_direct_progress_scope_and_detailed_fields(api):
    client, actor, calls, _engine = api
    result = client.get("/codelab/students/1/progress")
    assert result.status_code == 200
    assert "no-store" in result.headers["cache-control"]
    body = result.json()
    assert [course["course_id"] for course in body["courses"]] == [29, 30]
    assert body["points_total"] == 999
    assert body["rank_name"] == "global"
    assert [row["id"] for row in body["recent_submissions"]] == [9, 10, 11]
    assert body["courses"][1]["items"][0]["quiz_attempts"][0]["score"] == 100
    assert not body["scope_limited"]
    course = body["courses"][0]
    assert course["required_items_total"] == 2
    assert course["items"][0]["interactive_practice"]["questions"][0]["last_error_answer"] == "Неверно"
    assert course["items"][1]["quiz_attempts"][0]["questions"][0]["correct"] == ["Секретный ответ"]
    for student in (2, 3, 4, 5, 999):
        assert client.get(f"/codelab/students/{student}/progress").status_code == 403
        if student != 999:
            assert client.get(f"/student-portal/admin/students/{student}").status_code == 403
    assert calls == [(1, True)]
    actor.id = 8
    assert client.get("/codelab/students/1/progress").status_code == 403
    assert client.get("/codelab/students/2/progress").status_code == 200
    assert calls[-1] == (2, True)
    assert [c["course_id"] for c in client.get("/codelab/students/6/progress").json()["courses"]] == [29, 30]
    actor.id = 7
    assert [c["course_id"] for c in client.get("/codelab/students/6/progress").json()["courses"]] == [29, 30]
    assert [c["course_id"] for c in client.get("/codelab/students/7/progress").json()["courses"]] == [29, 30]
    assert calls[-1] == (7, True)
    assert client.get("/codelab/admin/courses/29/analytics").status_code == 403


def test_transfer_revokes_old_trainer_and_preserves_every_course(api):
    client, actor, calls, engine = api
    assert client.get("/codelab/students/1/progress").status_code == 200
    actor.id = 8
    assert client.get("/codelab/students/1/progress").status_code == 403
    with engine.begin() as conn:
        conn.execute(GroupStudent.__table__.update().where(GroupStudent.student_id == 1, GroupStudent.group_id == 10).values(left_at=datetime(2026, 12, 22)))
        conn.execute(GroupStudent.__table__.insert(), {"group_id": 11, "student_id": 1, "left_at": None})
    actor.id = 7
    denied = client.get("/codelab/students/1/progress")
    assert denied.status_code == 403
    assert "no-store" in denied.headers["cache-control"]
    assert client.get("/student-portal/admin/students/1").status_code == 403
    with Session(engine) as db:
        assert 1 not in codelab._trainer_student_ids(db, 7)
        assert 1 not in codelab._trainer_student_context(db, 7)
        assert codelab._trainer_student_ids(db, 8) == {1, 2, 6}
    actor.id = 8
    body = client.get("/codelab/students/1/progress").json()
    assert [c["course_id"] for c in body["courses"]] == [29, 30]
    assert body["courses"][1]["items"][0]["quiz_attempts"][0]["score"] == 100
    assert client.get("/codelab/students/7/progress").status_code == 403
    assert calls == [(1, True), (1, True)]


def test_parent_own_child_summary_no_sensitive_fields_even_if_upstream_returns_details(api):
    client, actor, calls, _engine = api
    actor.role, actor.id = UserRole.PARENT, 30
    result = client.get("/codelab/students/1/progress")
    assert result.status_code == 200
    body = result.json()
    assert body["courses"][0]["theory_total"] == 1
    assert body["courses"][0]["items"][1]["quiz_attempts"] == []
    assert body["courses"][0]["items"][0]["interactive_practice"] is None
    assert "Секретный ответ" not in result.text
    assert "личное объяснение" not in result.text
    assert client.get("/codelab/students/2/progress").status_code == 403
    assert client.get("/codelab/students/5/progress").status_code == 403
    assert calls == [(1, False)]


@pytest.mark.parametrize("role", [UserRole.OWNER, UserRole.ADMIN, UserRole.METHODIST])
def test_staff_retains_progress_and_course_analytics(api, role):
    client, actor, calls, _engine = api
    actor.role = role
    assert client.get("/codelab/students/3/progress").status_code == 200
    assert client.get("/codelab/admin/courses/29/analytics").status_code == 200
    assert calls == [(3, True)]


def test_read_only_student_profile_and_list_require_active_membership(api):
    _client, actor, _calls, engine = api
    with Session(engine) as db:
        listed = students._build_students_query(db, actor, None, None, None).all()
        assert {student.id for student in listed} == {1, 6, 7}
        students._ensure_student_read_access(db, actor, db.get(Student, 1))
        for student_id in (2, 3, 4, 5):
            with pytest.raises(HTTPException) as denied:
                students._ensure_student_read_access(db, actor, db.get(Student, student_id))
            assert denied.value.status_code == 403


@pytest.mark.asyncio
async def test_progress_detail_signature_cannot_be_reused_as_summary(monkeypatch):
    calls = []

    class Response:
        status_code = 200

        def raise_for_status(self):
            pass

        def json(self):
            return {}

    class Client:
        def __init__(self, **_kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            pass

        async def get(self, url, **kwargs):
            calls.append((url, kwargs))
            return Response()

    monkeypatch.setattr(codelab_sso, "SSO_KODEX_SHARED_SECRET", "test-secret")
    monkeypatch.setattr(codelab_sso.httpx, "AsyncClient", Client)
    await codelab_sso.fetch_student_codelab_progress(1)
    await codelab_sso.fetch_student_codelab_progress(1, detail=True)
    assert calls[0][1]["params"] == {"summary_v2": "true"}
    assert calls[1][1]["params"] == {"detail": "true"}
    for call, message in zip(calls, ("lp-student-1:training-summary", "lp-student-1:training-detail")):
        assert call[1]["headers"]["X-LP-Signature"] == hmac.new(b"test-secret", message.encode(), hashlib.sha256).hexdigest()


@pytest.mark.asyncio
async def test_old_codelab_fallback_is_legacy_summary_only(monkeypatch):
    calls = []

    class Response:
        def __init__(self, status_code):
            self.status_code = status_code

        def raise_for_status(self):
            pass

        def json(self):
            return {"courses": []}

    class Client:
        def __init__(self, **_kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            pass

        async def get(self, url, **kwargs):
            calls.append((url, kwargs))
            return Response(401 if len(calls) == 1 else 200)

    monkeypatch.setattr(codelab_sso, "SSO_KODEX_SHARED_SECRET", "test-secret")
    monkeypatch.setattr(codelab_sso.httpx, "AsyncClient", Client)
    assert await codelab_sso.fetch_student_codelab_progress(1, detail=True) == {"courses": []}
    assert calls[0][1]["params"] == {"detail": "true"}
    assert "params" not in calls[1][1]
    assert calls[1][1]["headers"]["X-LP-Signature"] == hmac.new(b"test-secret", b"lp-student-1", hashlib.sha256).hexdigest()