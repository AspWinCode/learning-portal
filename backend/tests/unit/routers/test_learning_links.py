from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.database import get_db
from app.models import ActionLog, AppSetting
from app.routers import settings

PATH = "/learning-links"
EXISTING = {"id": "existing", "name": "Понедельник", "url": "https://example.test/mon"}
NEW = {"id": "", "name": "Суббота", "url": "https://example.test/sat"}


@pytest.fixture
def learning_links():
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    with engine.begin() as conn:
        AppSetting.__table__.create(conn)
        ActionLog.__table__.create(conn)
        # Match PostgreSQL's integer constraint; ordinary SQLite accepts text in this column.
        conn.exec_driver_sql("""
            CREATE TRIGGER action_log_requires_integer BEFORE INSERT ON action_logs
            WHEN NEW.entity_id IS NOT NULL AND typeof(NEW.entity_id) != 'integer'
            BEGIN SELECT RAISE(ABORT, 'entity_id must be an integer'); END
        """)
    app = FastAPI()
    app.include_router(settings.router)

    def test_db():
        with Session(engine) as db:
            yield db

    app.dependency_overrides[get_db] = test_db
    for route in app.routes:
        if isinstance(route, APIRoute) and route.path == PATH:
            for dependency in route.dependant.dependencies:
                if dependency.name == "current_user":
                    app.dependency_overrides[dependency.call] = lambda: SimpleNamespace(id=1)
    with TestClient(app, raise_server_exceptions=False) as client:
        yield client, engine
    engine.dispose()


def test_create_update_and_remove_learning_link_with_audit(learning_links):
    client, engine = learning_links
    first = client.post(PATH, json={"items": [EXISTING]})
    assert first.status_code == 200
    assert first.json()["items"] == [EXISTING]

    second = client.post(PATH, json={"items": [EXISTING, NEW]})
    assert second.status_code == 200
    items = second.json()["items"]
    assert items[0] == EXISTING
    assert items[1]["id"] and items[1]["name"] == NEW["name"]
    assert client.get(PATH).json()["items"] == items
    assert client.post(PATH, json={"items": [items[1]]}).status_code == 200
    assert client.get(PATH).json()["items"] == [items[1]]

    with Session(engine) as db:
        setting = db.query(AppSetting).filter_by(key=settings.LEARNING_LINKS_KEY).one()
        events = db.query(ActionLog).order_by(ActionLog.id).all()
        assert [event.entity_id for event in events] == [setting.id] * 3
        assert [event.details for event in events] == [
            {"key": settings.LEARNING_LINKS_KEY, "count": n} for n in (1, 2, 1)
        ]


@pytest.mark.parametrize("initial", [[], [EXISTING]])
def test_audit_failure_does_not_save_partial_change(learning_links, monkeypatch, initial):
    client, _ = learning_links
    if initial:
        assert client.post(PATH, json={"items": initial}).status_code == 200

    def fail_audit(*args, **kwargs):
        raise RuntimeError("audit unavailable")

    monkeypatch.setattr(settings, "log_action", fail_audit)
    assert client.post(PATH, json={"items": [NEW]}).status_code == 500
    assert client.get(PATH).json()["items"] == initial
