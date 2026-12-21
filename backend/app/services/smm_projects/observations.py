"""Read channel posts without sending or enabling publication credentials."""
import json
import os
import sys
from datetime import datetime, timezone

import httpx
from lxml import html

def source_map(channel):
    return json.loads(os.environ["SMM_" + channel.upper() + "_SOURCES"])


def telegram_page(page, name):
    doc = html.fromstring(page)
    for post in doc.xpath("//*[@data-post]"):
        source, _, mid = post.get("data-post").partition("/")
        if source != name or not mid.isdecimal():
            continue
        times = post.xpath(".//a[@class='tgme_widget_message_date']/time/@datetime")
        views = post.xpath(".//span[@class='tgme_widget_message_views']/text()")
        if times and views and views[0].strip().isdecimal():
            yield [name, mid, times[0], int(views[0])]


def fetch_telegram(name):
    with httpx.Client(timeout=20) as client:
        before = None
        for _ in range(25):
            page = client.get("https://t.me/s/" + name, params={"before": before} if before else {})
            rows = list(telegram_page(page.raise_for_status().text, name))
            if not rows:
                if before is None:
                    raise ValueError(f"No public counters for {name}")
                break
            yield from rows
            oldest = min(int(r[1]) for r in rows)
            if oldest <= 1 or oldest == before:
                break
            before = oldest


def save(db, channel, rows):
    from app.models import SmmObservation, SmmProject
    mapping = source_map(channel)
    projects = {p.code: p.id for p in db.query(SmmProject).filter_by(is_active=True)}
    now = datetime.now(timezone.utc)
    seen = set()
    for source, mid, stamp, views in rows:
        published = datetime.fromisoformat(stamp)
        if not published.tzinfo or published > now or type(views) is not int or views < 0:
            raise ValueError("Invalid observation")
        key = (projects[mapping[source]], channel, source, mid)
        if key in seen:
            continue
        seen.add(key)
        row = db.get(SmmObservation, key)
        if row is None:
            row = SmmObservation(project_id=key[0], channel=channel, source=source,
                                 external_id=mid, published_at=published)
            db.add(row)
        row.metrics_updated_at = now
        row.metrics_json = {"views": views}
        row.history = {**(row.history or {}), now.date().isoformat(): views}
    if not seen:
        raise ValueError("Empty feed")
    db.commit()
    print(channel, len(seen))


def collect_max(db):
    from app.models import SmmProject
    from app.services.smm_projects.channels import get_channel_config
    sources = source_map("max")
    project = db.query(SmmProject).filter_by(code=os.environ["SMM_MAX_BOT_PROJECT"], is_active=True).one()
    config = get_channel_config(db, project, "max")
    if not config or sources.get(str(config["chat_id"])) != project.code:
        raise ValueError("Unexpected MAX source")
    with httpx.Client(headers={"Authorization": config["token"]}, timeout=20) as client:
        for source in sources:
            rows = []
            params = {"chat_id": source, "count": 100}
            for _ in range(20):
                messages = client.get("https://platform-api2.max.ru/messages",
                                      params=params).raise_for_status().json()["messages"]
                for msg in messages:
                    views = (msg.get("stat") or {}).get("views")
                    if views is None or str(msg["recipient"]["chat_id"]) != source:
                        continue
                    stamp = datetime.fromtimestamp(msg["timestamp"] / 1000, timezone.utc)
                    rows.append([source, msg["body"]["mid"], stamp.isoformat(), views])
                if len(messages) < 100:
                    break
                until = min(m["timestamp"] for m in messages) // 1000
                if until == params.get("to"):
                    break
                params["to"] = until
            save(db, "max", rows)


if __name__ == "__main__":
    if sys.argv[1] == "fetch":
        print(json.dumps(list(fetch_telegram(sys.argv[2]))))
    else:
        from app.database import SessionLocal
        with SessionLocal() as session:
            if sys.argv[1] == "max":
                collect_max(session)
            elif sys.argv[1] == "telegram":
                save(session, "telegram", json.load(sys.stdin))
