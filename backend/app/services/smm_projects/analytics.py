"""Read-only publication analytics for a project's SMM accounts."""
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from statistics import median

from sqlalchemy import and_
from sqlalchemy.orm import Load, Session

from app.models import SmmObservation, SmmContent, SmmContentPlanItem, SmmPublication, SmmPublicationStatus

COUNTERS = ("views", "reach", "likes", "comments", "saved", "shares", "reposts")
CHANNELS = ("instagram", "telegram", "max", "vk", "zen")
MIN_POSTS = 3
MAX_ROWS = 4000


def _utc(value):
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


def _measured(publication):
    raw = publication.metrics_json if isinstance(publication.metrics_json, dict) else {}
    return {key: raw[key] for key in COUNTERS if type(raw.get(key)) is int and raw[key] >= 0}


def summarize(rows, now, metric="auto"):
    by_channel = defaultdict(list)
    seen = set()
    for publication, content, item in rows:
        identity = publication.external_url or publication.external_id
        if identity:
            key = (publication.channel, identity)
            if key in seen:
                continue
            seen.add(key)
        data = content.input_json if content and isinstance(content.input_json, dict) else {}
        tags = {
            "format": (item.content_format if item else None) or data.get("content_format"),
            "rubric": (item.rubric if item else None) or data.get("rubric"),
            "genre": (item.genre if item else None) or data.get("genre"),
        }
        by_channel[publication.channel].append((publication, _measured(publication), tags))
    result = []
    for channel in dict.fromkeys((*CHANNELS, *sorted(by_channel))):
        posts = by_channel[channel]
        primary = ("reach" if channel == "instagram" else "views") if metric == "auto" else metric
        totals = {}
        for key in COUNTERS:
            samples = [metrics[key] for _, metrics, _ in posts if key in metrics]
            if samples:
                totals[key] = {"total": sum(samples), "posts": len(samples)}
        measured = [(pub, values, tags) for pub, values, tags in posts if values]
        updated = max((_utc(pub.metrics_updated_at) for pub, _, _ in measured if pub.metrics_updated_at), default=None)
        slices = []
        suggestions = []
        for dimension in ("genre", "rubric", "format"):
            groups = defaultdict(list)
            for pub, values, tags in posts:
                label = tags[dimension]
                if not isinstance(label, str) or not label.strip():
                    continue
                groups[label.strip()].append(
                    values.get(primary)
                    if pub.metrics_updated_at
                    and _utc(pub.published_at) + timedelta(days=7) <= _utc(pub.metrics_updated_at) <= now
                    else None
                )
            segments = []
            for label, values in groups.items():
                sample = [value for value in values if value is not None]
                segments.append({
                    "dimension": dimension,
                    "label": label,
                    "posts": len(values),
                    "measured_posts": len(sample),
                    "median": median(sample) if sample else None,
                })
            segments.sort(key=lambda row: (
                row["measured_posts"] >= MIN_POSTS,
                row["median"] if row["median"] is not None else -1,
                row["measured_posts"],
            ), reverse=True)
            slices.extend(segments[:12])
            eligible = [row for row in segments if row["measured_posts"] >= MIN_POSTS]
            if len(eligible) >= 2:
                baseline = median([row["median"] for row in eligible[1:]])
                if baseline > 0 and eligible[0]["median"] >= 1.2 * baseline:
                    suggestions.append({**eligible[0], "baseline": baseline})
        result.append({
            "channel": channel, "posts": len(posts), "metrics_posts": len(measured),
            "updated_at": updated, "totals": totals, "primary_metric": primary,
            "slices": slices, "suggestions": suggestions,
        })
    return result


def project_analytics(db: Session, project_id: int, days: int, metric: str = "auto"):
    now = datetime.now(timezone.utc)
    since = now - timedelta(days=days)
    rows = (
        db.query(SmmPublication, SmmContent, SmmContentPlanItem)
        .options(
            Load(SmmPublication).load_only(
                SmmPublication.channel, SmmPublication.external_id, SmmPublication.external_url,
                SmmPublication.published_at, SmmPublication.metrics_json, SmmPublication.metrics_updated_at,
            ),
            Load(SmmContent).load_only(SmmContent.input_json),
            Load(SmmContentPlanItem).load_only(
                SmmContentPlanItem.content_format, SmmContentPlanItem.genre, SmmContentPlanItem.rubric,
            ),
        )
        .outerjoin(SmmContent, and_(
            SmmContent.id == SmmPublication.content_id,
            SmmContent.project_id == SmmPublication.project_id,
        ))
        .outerjoin(SmmContentPlanItem, SmmContentPlanItem.id == SmmContent.plan_item_id)
        .filter(
            SmmPublication.project_id == project_id,
            SmmPublication.status == SmmPublicationStatus.SUCCESS.value,
            SmmPublication.published_at >= since,
            SmmPublication.published_at <= now,
        )
        .order_by(SmmPublication.published_at.desc(), SmmPublication.id.desc())
        .limit(MAX_ROWS + 1)
        .all()
    )
    observations = (
        db.query(SmmObservation)
        .options(Load(SmmObservation).defer(SmmObservation.history))
        .filter(SmmObservation.project_id == project_id,
                SmmObservation.published_at.between(since, now))
        .order_by(SmmObservation.published_at.desc(), SmmObservation.external_id.desc())
        .limit(MAX_ROWS + 1).all()
    )
    native = {(pub.channel, pub.external_id): i for i, (pub, _, _) in enumerate(rows)
              if pub.external_id}
    for observation in observations:
        index = native.get((observation.channel, observation.external_id))
        if index is not None:
            pub, content, item = rows[index]
            if not observation.external_url or not pub.external_url or observation.external_url == pub.external_url:
                if not pub.metrics_updated_at or _utc(pub.metrics_updated_at) < _utc(observation.metrics_updated_at):
                    rows[index] = (observation, content, item)
                continue
        rows.append((observation, None, None))
    rows.sort(key=lambda row: _utc(row[0].published_at), reverse=True)
    limited = len(rows) > MAX_ROWS
    channels = summarize(rows[:MAX_ROWS], now, metric)
    if limited:
        for channel in channels:
            channel["suggestions"] = []
    return {"days": days, "since": since, "until": now, "limited": limited, "channels": channels}
