from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from app.services.smm_projects.analytics import summarize

NOW = datetime(2026, 12, 19, tzinfo=timezone.utc)


def post(channel, external_id, metrics, *, rubric="Советы", age=14, collected=0):
    return (
        SimpleNamespace(
            channel=channel, external_id=external_id, external_url=None,
            published_at=NOW - timedelta(days=age),
            metrics_updated_at=NOW - timedelta(days=collected) if metrics is not None else None,
            metrics_json=metrics,
        ),
        SimpleNamespace(input_json={}),
        SimpleNamespace(rubric=rubric, content_format="Пост", genre="Образовательный"),
    )


def by_channel(result, channel):
    return next(row for row in result if row["channel"] == channel)


def test_counts_keep_true_zero_missing_and_duplicates_separate():
    rows = [
        post("max", "a", {"views": 0, "likes": True, "comments": -1, "token": 7}),
        post("max", "a", {"views": 400}),
        post("max", "b", None),
        post("telegram", "a", None),
    ]
    report = summarize(rows, NOW)
    assert by_channel(report, "max")["totals"] == {"views": {"total": 0, "posts": 1}}
    assert by_channel(report, "max")["posts"] == 2
    assert by_channel(report, "max")["metrics_posts"] == 1
    assert by_channel(report, "telegram")["totals"] == {}
    assert by_channel(report, "telegram")["posts"] == 1


@pytest.mark.parametrize("channel,metric", [("max", "views"), ("instagram", "reach"), ("instagram", "saved")])
def test_suggests_only_with_comparable_samples_and_mature_observations(channel, metric):
    rows = [
        post(channel, f"{label}_{i}", {metric: value}, rubric=label)
        for label, numbers in [("Советы", [70, 120, 900]), ("Закулисье", [65, 75, 85])]
        for i, value in enumerate(numbers)
    ]
    rows += [
        post(channel, "new", {metric: 9000}, rubric="Закулисье", age=1),
        post(channel, "old_sample", {metric: 9000}, rubric="Закулисье", collected=9),
        post(channel, "wrong_metric", {"likes": 9000}, rubric="Советы"),
        post(channel, "single", {metric: 9000}, rubric="Один пост"),
        post("vk", "other_channel", {metric: 9000}),
    ]
    report = by_channel(summarize(rows, NOW, metric), channel)
    assert report["suggestions"] == [
        {"dimension": "rubric", "label": "Советы", "posts": 4,
         "measured_posts": 3, "median": 120, "baseline": 75},
    ]


def test_instagram_does_not_substitute_views_for_missing_reach():
    report = by_channel(summarize([post("instagram", "a", {"views": 88})], NOW), "instagram")
    assert report["primary_metric"] == "reach"
    assert report["totals"] == {"views": {"total": 88, "posts": 1}}
    assert not report["suggestions"]


def test_query_filters_project_status_and_publication_date(monkeypatch):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    from app.models import SmmObservation, SmmContent, SmmContentPlanItem, SmmPublication
    from app.services.smm_projects import analytics

    engine = create_engine("sqlite://")
    with engine.begin() as conn:
        for model in (SmmObservation, SmmContentPlanItem, SmmContent, SmmPublication):
            model.__table__.create(conn)
    with Session(engine) as db:
        db.add(SmmContent(id=1, project_id=1, input_json={"content_format": "Карусель"}))
        for index, (project, status, age, views) in enumerate([
            (1, "success", 10, 123), (2, "success", 10, 999),
            (1, "error", 10, 456), (1, "success", 40, 789), (1, "success", -1, 567),
        ]):
            db.add(SmmPublication(
                project_id=project, content_id=1, channel="max", status=status,
                text_snapshot="Not part of the report", idempotency_key=f"test:{index}",
                published_at=NOW - timedelta(days=age), metrics_updated_at=NOW,
                metrics_json={"views": views},
            ))
        db.commit()

        class TestDatetime(datetime):
            @classmethod
            def now(cls, tz=None):
                return NOW.astimezone(tz)

        monkeypatch.setattr(analytics, "datetime", TestDatetime)
        report = analytics.project_analytics(db, project_id=1, days=30)
        result = by_channel(report["channels"], "max")
        assert result["posts"] == 1
        assert result["totals"] == {"views": {"total": 123, "posts": 1}}
        assert result["slices"][0]["label"] == "Карусель"
    engine.dispose()


def test_external_feed_updates_without_duplicate_posts(monkeypatch):
    monkeypatch.setenv("SMM_TELEGRAM_SOURCES", '{"demo_feed":"demo_project"}')
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.models import SmmObservation, SmmProject, SmmContent, SmmContentPlanItem, SmmPublication
    from app.services.smm_projects.analytics import project_analytics
    from app.services.smm_projects.observations import save, telegram_page

    engine = create_engine("sqlite://")
    with engine.begin() as conn:
        for model in (SmmProject, SmmObservation, SmmContentPlanItem, SmmContent, SmmPublication):
            model.__table__.create(conn)
    stamp = datetime.now(timezone.utc) - timedelta(days=8)
    page = f"""<div data-post="demo_feed/10"><a class="tgme_widget_message_date">
        <time datetime="{stamp.isoformat()}"></time></a>
        <span class="tgme_widget_message_views">34</span></div>"""
    with Session(engine) as db:
        db.add(SmmProject(id=2, code="demo_project", name="Academy"))
        db.add(SmmContent(id=1, project_id=2, input_json={"content_format": "Text"}))
        db.add(SmmPublication(project_id=2, content_id=1, channel="telegram", external_id="10",
                              status="success", published_at=stamp, text_snapshot="", idempotency_key="a"))
        db.commit()
        save(db, "telegram", telegram_page(page, "demo_feed"))
        save(db, "telegram", telegram_page(page.replace(">34<", ">40<"), "demo_feed"))
        assert db.query(SmmObservation).count() == 1
        report = by_channel(project_analytics(db, 2, 30)["channels"], "telegram")
        assert report["posts"] == 1
        assert report["totals"]["views"]["total"] == 40
        assert report["slices"][0]["label"] == "Text"
        assert by_channel(project_analytics(db, 1, 30)["channels"], "telegram")["posts"] == 0
