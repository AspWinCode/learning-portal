"""Enable the calendar in existing PWA role and owner settings."""

import json

from alembic import op
import sqlalchemy as sa


revision = "0256"
down_revision = "0255"
branch_labels = None
depends_on = None


def _update_settings(value: str | None, add: bool) -> str | None:
    if not value:
        return value
    try:
        settings = json.loads(value)
    except (TypeError, ValueError):
        return value
    if not isinstance(settings, dict):
        return value

    role_modules = settings.get("role_modules")
    if not isinstance(role_modules, dict):
        role_modules = {}
        settings["role_modules"] = role_modules
    for role in ("admin", "owner", "sales"):
        keys = role_modules.get(role)
        if not isinstance(keys, list):
            keys = []
        if add and "calendar" not in keys:
            keys.append("calendar")
        elif not add:
            keys = [key for key in keys if key != "calendar"]
        role_modules[role] = keys

    owner_modules = settings.get("owner_user_modules")
    if isinstance(owner_modules, dict):
        for user_id, keys in owner_modules.items():
            if not isinstance(keys, list):
                keys = []
            if add and "calendar" not in keys:
                keys.append("calendar")
            elif not add:
                keys = [key for key in keys if key != "calendar"]
            owner_modules[user_id] = keys

    return json.dumps(settings, ensure_ascii=False)


def upgrade() -> None:
    bind = op.get_bind()
    row = bind.execute(
        sa.text("SELECT value FROM app_settings WHERE key = :key"),
        {"key": "pwa_role_module_settings"},
    ).first()
    if row:
        bind.execute(
            sa.text("UPDATE app_settings SET value = :value WHERE key = :key"),
            {"key": "pwa_role_module_settings", "value": _update_settings(row[0], True)},
        )


def downgrade() -> None:
    bind = op.get_bind()
    row = bind.execute(
        sa.text("SELECT value FROM app_settings WHERE key = :key"),
        {"key": "pwa_role_module_settings"},
    ).first()
    if row:
        bind.execute(
            sa.text("UPDATE app_settings SET value = :value WHERE key = :key"),
            {"key": "pwa_role_module_settings", "value": _update_settings(row[0], False)},
        )
