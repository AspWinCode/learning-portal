"""Клиент к серверному admin-API Codelab (`/api/lms-admin/*`).

Методист создаёт/публикует курсы, а преподаватель просматривает и оценивает
посылки — из своего аккаунта портала, не заходя в Codelab напрямую (как уже
работает у PixelForge/Kodex). Портал здесь ничего не хранит, только
проксирует запросы.

Подпись — HMAC общим межсистемным секретом SSO_KODEX_SHARED_SECRET (тот же,
что для SSO/enroll/lms-progress). Схема проще, чем у PixelForge (там подписывается
метод+путь+тело+таймстамп): Codelab подписывает только `staff_external_ref`,
как и остальная эта интеграция (см. codelab_sso.py) — весь запрос считается
доверенным, раз портал уже проверил права пользователя на своей стороне.
"""
import hashlib
import hmac
import os
from typing import Any, Dict, List, Optional
from urllib.parse import urlencode

import httpx

from app.services.kodex_sso import SSO_KODEX_SHARED_SECRET

CODELAB_ADMIN_BASE = os.getenv("CODELAB_BASE_URL", "https://codelab.tirskix.space")


class CodelabError(Exception):
    def __init__(self, status_code: int, detail: Any):
        self.status_code = status_code
        self.detail = detail
        super().__init__(str(detail))


def staff_role_for_codelab(user_role: str) -> Optional[str]:
    """Роли портала -> роли Codelab. None — пользователь не должен иметь
    доступа к студии Codelab (эндпоинты и так проверяют permission отдельно,
    это дополнительная проверка на случай нестандартной роли)."""
    return {"methodist": "methodist", "trainer": "teacher", "admin": "admin", "owner": "admin", "manager": "admin"}.get(user_role)


def _staff_params(user) -> Dict[str, str]:
    lms_role = user.effective_role.value if hasattr(user.effective_role, "value") else str(user.effective_role)
    role = staff_role_for_codelab(lms_role)
    if not role:
        raise CodelabError(403, f"Роль {lms_role} не имеет доступа к Codelab Studio")
    return {
        "staff_external_ref": f"lp-user-{user.id}",
        "staff_full_name": user.full_name or user.email or f"user-{user.id}",
        "staff_role": role,
    }


def _sign(external_ref: str) -> str:
    if not SSO_KODEX_SHARED_SECRET:
        raise RuntimeError("SSO_KODEX_SHARED_SECRET не настроен")
    return hmac.new(SSO_KODEX_SHARED_SECRET.encode(), external_ref.encode(), hashlib.sha256).hexdigest()


async def _request(
    method: str, path: str, user, *, json: Any = None,
    extra_params: Optional[Dict[str, str]] = None,
    files: Optional[Any] = None,
    timeout: float = 20,
) -> Any:
    params = _staff_params(user)
    signature = _sign(params["staff_external_ref"])
    if extra_params:
        params.update(extra_params)
    url = f"{CODELAB_ADMIN_BASE}{path}?{urlencode(params)}"

    async with httpx.AsyncClient(timeout=timeout) as client:
        res = await client.request(method, url, json=json, files=files, headers={"X-LP-Signature": signature})

    if not res.is_success:
        try:
            detail = res.json().get("detail", res.text)
        except Exception:
            detail = res.text
        raise CodelabError(res.status_code, detail)

    if res.status_code == 204 or not res.content:
        return None
    return res.json()


async def _request_raw(method: str, path: str, user) -> httpx.Response:
    """Как _request, но не парсит тело как JSON — для скачивания файла
    проекта (см. download_project_file), где нужны байты + заголовки, а не dict."""
    params = _staff_params(user)
    signature = _sign(params["staff_external_ref"])
    url = f"{CODELAB_ADMIN_BASE}{path}?{urlencode(params)}"

    async with httpx.AsyncClient(timeout=30) as client:
        res = await client.request(method, url, headers={"X-LP-Signature": signature})

    if not res.is_success:
        try:
            detail = res.json().get("detail", res.text)
        except Exception:
            detail = res.text
        raise CodelabError(res.status_code, detail)
    return res


# ─── Курсы и дерево ─────────────────────────────────────────────────────────

async def list_courses(user) -> List[dict]:
    return await _request("GET", "/api/lms-admin/courses", user)


async def create_course(user, payload: dict) -> dict:
    return await _request("POST", "/api/lms-admin/courses", user, json=payload)


async def update_course(user, course_id: int, payload: dict) -> dict:
    return await _request("PUT", f"/api/lms-admin/courses/{course_id}", user, json=payload)


async def archive_course(user, course_id: int, archived: bool) -> dict:
    return await _request("PUT", f"/api/lms-admin/courses/{course_id}/archive", user, json={"archived": archived})


async def delete_course(user, course_id: int) -> None:
    await _request("DELETE", f"/api/lms-admin/courses/{course_id}", user)


async def create_task(user, course_id: int, payload: dict) -> dict:
    return await _request("POST", f"/api/lms-admin/courses/{course_id}/tasks", user, json=payload)


async def get_task(user, task_id: int) -> dict:
    return await _request("GET", f"/api/lms-admin/tasks/{task_id}", user)


async def update_task(user, task_id: int, payload: dict, *, publish: bool = True) -> dict:
    return await _request("PUT", f"/api/lms-admin/tasks/{task_id}", user, json=payload, extra_params={"publish": str(publish).lower()})


async def create_item(user, course_id: int, payload: dict, *, publish: bool = True) -> dict:
    return await _request("POST", f"/api/lms-admin/courses/{course_id}/items", user, json=payload, extra_params={"publish": str(publish).lower()})


async def get_item(user, item_id: int) -> dict:
    """Полное содержимое одного элемента (content/steps/quiz_questions/
    oge_answer) — get_course_tree теперь lean на стороне Codelab, конструктор
    дозапрашивает это при открытии элемента на редактирование."""
    return await _request("GET", f"/api/lms-admin/items/{item_id}", user)


async def update_item(user, item_id: int, payload: dict, *, publish: bool = True) -> dict:
    return await _request("PUT", f"/api/lms-admin/items/{item_id}", user, json=payload, extra_params={"publish": str(publish).lower()})


async def delete_item(user, item_id: int, *, publish: bool = True) -> None:
    await _request("DELETE", f"/api/lms-admin/items/{item_id}", user, extra_params={"publish": str(publish).lower()})


async def archive_item(user, item_id: int, archived: bool, *, publish: bool = True) -> dict:
    return await _request("PUT", f"/api/lms-admin/items/{item_id}/archive", user, json={"archived": archived}, extra_params={"publish": str(publish).lower()})


async def get_course_tree(user, course_id: int) -> Any:
    return await _request("GET", f"/api/lms-admin/courses/{course_id}/tree", user)


async def get_draft_status(user, course_id: int) -> dict:
    return await _request("GET", f"/api/lms-admin/courses/{course_id}/draft-status", user)


async def get_validation(user, course_id: int) -> dict:
    return await _request("GET", f"/api/lms-admin/courses/{course_id}/validation", user)


async def restore_draft(user, course_id: int) -> dict:
    return await _request("POST", f"/api/lms-admin/courses/{course_id}/restore-draft", user)


async def publish_course(user, course_id: int) -> dict:
    return await _request("POST", f"/api/lms-admin/courses/{course_id}/publish", user)


async def unpublish_course(user, course_id: int) -> dict:
    return await _request("POST", f"/api/lms-admin/courses/{course_id}/unpublish", user)


# ─── Посылки (кабинет преподавателя, TCH-001/003/004) ──────────────────────

async def list_course_submissions(user, course_id: int) -> List[dict]:
    return await _request("GET", f"/api/lms-admin/courses/{course_id}/submissions", user)


async def rerun_submissions(user, course_id: int, submission_ids: List[int]) -> dict:
    return await _request(
        "POST", f"/api/lms-admin/courses/{course_id}/submissions/rerun", user,
        json={"submission_ids": submission_ids},
    )


# ─── Эксплуатационный статус (ADM-004) ──────────────────────────────────────

async def get_system_status(user) -> dict:
    return await _request("GET", "/api/lms-admin/admin/status", user)


async def grade_submission(user, course_id: int, submission_id: int, score: float, comment: str) -> dict:
    # course_id в пути — Codelab проверяет, что посылка правда из этого
    # курса (RBAC-002); заодно позволяет LMS дёшево проверить группу
    # тренера ДО вызова, см. codelab.py router.
    return await _request(
        "PUT", f"/api/lms-admin/courses/{course_id}/submissions/{submission_id}/grade", user,
        json={"score": score, "comment": comment},
    )


# ─── Аналитика курса (ANA-001/002/005) ──────────────────────────────────────

async def get_course_analytics(user, course_id: int) -> dict:
    return await _request("GET", f"/api/lms-admin/courses/{course_id}/analytics", user)


async def preview_import_tasks(user, course_id: int, filename: str, data: bytes, task_type: str) -> dict:
    return await _request("POST", f"/api/lms-admin/courses/{course_id}/import-tasks/preview", user,
                          files={"file": (filename, data, "text/csv")}, extra_params={"task_type": task_type})


async def import_tasks(user, course_id: int, filename: str, data: bytes, task_type: str, publish: bool = False) -> dict:
    return await _request("POST", f"/api/lms-admin/courses/{course_id}/import-tasks", user,
                          files={"file": (filename, data, "text/csv")},
                          extra_params={"task_type": task_type, "publish": str(publish).lower()})


# ─── Пользователи Codelab: блокировка/сессии/история входов (IAM-004) ──────

async def list_codelab_users(user, q: Optional[str] = None) -> List[dict]:
    return await _request("GET", "/api/lms-admin/admin/users", user, extra_params={"q": q} if q else None)


async def set_codelab_user_blocked(user, codelab_user_id: int, blocked: bool) -> dict:
    return await _request(
        "PUT", f"/api/lms-admin/admin/users/{codelab_user_id}/block", user,
        json={"blocked": blocked},
    )


async def terminate_codelab_user_sessions(user, codelab_user_id: int) -> dict:
    return await _request("POST", f"/api/lms-admin/admin/users/{codelab_user_id}/terminate-sessions", user)


async def get_codelab_user_login_history(user, codelab_user_id: int) -> List[dict]:
    return await _request("GET", f"/api/lms-admin/admin/users/{codelab_user_id}/login-history", user)


# ─── Загрузка файлов для rich-text редактора (EDT-002/008) ──────────────────

async def upload_file(user, filename: str, content_type: str, data: bytes) -> dict:
    return await _request(
        "POST", "/api/lms-admin/uploads", user,
        files={"file": (filename, data, content_type or "application/octet-stream")},
    )


async def preview_import_package(user, course_id: int, package_filename: str, package_data: bytes, assets: List[tuple[str, bytes, str]]) -> dict:
    files = [("package", (package_filename, package_data, "application/json"))]
    files.extend(("assets", (filename, data, content_type or "application/octet-stream")) for filename, data, content_type in assets)
    return await _request(
        "POST", f"/api/lms-admin/courses/{course_id}/import-package/preview", user,
        files=files, timeout=180,
    )


async def import_package(user, course_id: int, package_filename: str, package_data: bytes, assets: List[tuple[str, bytes, str]], publish: bool = False) -> dict:
    files = [("package", (package_filename, package_data, "application/json"))]
    files.extend(("assets", (filename, data, content_type or "application/octet-stream")) for filename, data, content_type in assets)
    return await _request(
        "POST", f"/api/lms-admin/courses/{course_id}/import-package", user,
        files=files, extra_params={"publish": str(publish).lower()}, timeout=180,
    )


# ─── Проект с ручной проверкой (файлы ученика) ──────────────────────────────

async def list_project_submissions(user, course_id: int, item_id: int) -> List[dict]:
    return await _request("GET", f"/api/lms-admin/courses/{course_id}/projects/{item_id}/submissions", user)


async def get_project_submission(user, submission_id: int) -> dict:
    return await _request("GET", f"/api/lms-admin/projects/submissions/{submission_id}", user)


async def download_project_file(user, file_id: int) -> httpx.Response:
    return await _request_raw("GET", f"/api/lms-admin/projects/files/{file_id}/download", user)


async def comment_project_file(user, file_id: int, body: str) -> dict:
    return await _request("POST", f"/api/lms-admin/projects/files/{file_id}/comments", user, json={"body": body})


async def review_project_submission(user, submission_id: int, decision: str, score: Optional[float], comment: str) -> dict:
    return await _request(
        "PUT", f"/api/lms-admin/projects/submissions/{submission_id}/review", user,
        json={"decision": decision, "score": score, "comment": comment},
    )


async def remind_project_submission(user, submission_id: int) -> dict:
    return await _request("POST", f"/api/lms-admin/projects/submissions/{submission_id}/remind", user)


async def remind_course_student(user, course_id: int, student_id: int, reason: Optional[str] = None) -> dict:
    return await _request(
        "POST", f"/api/lms-admin/courses/{course_id}/students/{student_id}/remind", user,
        json={"reason": reason} if reason else {},
    )
