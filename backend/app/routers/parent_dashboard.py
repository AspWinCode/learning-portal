from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi_cache.decorator import cache
from sqlalchemy.orm import Session

from app import auth
from app.cache import CACHE_NS_PARENT_DASHBOARD
from app.database import get_db
from app.models import Student, TrainerLessonReview, User, UserRole
from app.routers.action_log import log_action
from app.schemas.owner_workspace import (
    OwnerWorkspaceWebPushStatusResponse,
    OwnerWorkspaceWebPushSubscriptionDelete,
    OwnerWorkspaceWebPushSubscriptionUpsert,
)
from app.schemas.parent_dashboard import (
    ParentDashboardPreviewResponse,
    ParentDashboardSummaryResponse,
    ParentNpsPromptStatusResponse,
    ParentNpsResponseOut,
    ParentNpsSubmitRequest,
    ParentQuestionCreate,
    ParentQuestionResponse,
)
from app.schemas.trainer_lesson_reviews import TrainerLessonReviewResponse
from app.services.nps import get_nps_prompt_status, submit_nps_response
from app.services.parent_dashboard import (
    build_parent_dashboard_summary,
    create_parent_question,
    get_parent_web_push_status,
    remove_parent_web_push_subscription,
    upsert_parent_web_push_subscription,
)
from app.utils.datetime import utcnow

router = APIRouter()


def _require_parent(current_user: User) -> None:
    auth.ensure_permission(current_user, "parent_dashboard.access")


@router.get("/preview/{parent_user_id}", response_model=ParentDashboardPreviewResponse)
async def get_parent_dashboard_preview(
    parent_user_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(auth.get_current_active_user),
):
    """Безопасный просмотр кабинета родителя без смены текущей сессии сотрудника."""
    if not auth.has_permission(current_user, "users.access"):
        raise HTTPException(status_code=403, detail="Not enough permissions")
    parent = db.query(User).filter(User.id == parent_user_id).first()
    if parent is None:
        raise HTTPException(status_code=404, detail="Parent not found")
    if auth.resolve_effective_role(parent) != UserRole.PARENT:
        raise HTTPException(status_code=400, detail="Selected user is not a parent")
    return {
        "parent": {"id": parent.id, "full_name": parent.full_name, "email": parent.email},
        "summary": build_parent_dashboard_summary(db, parent.id),
    }


def _parent_dashboard_key_builder(func, namespace="", *, request=None, response=None, args=(), kwargs={}):
    from fastapi_cache import FastAPICache
    user = kwargs.get("current_user")
    user_id = getattr(user, "id", "anon")
    return f"{FastAPICache.get_prefix()}:{CACHE_NS_PARENT_DASHBOARD}:summary:{user_id}"


@router.get("/summary", response_model=ParentDashboardSummaryResponse)
@cache(expire=60, namespace=CACHE_NS_PARENT_DASHBOARD, key_builder=_parent_dashboard_key_builder)
async def get_parent_dashboard_summary(
    db: Session = Depends(get_db),
    current_user: User = Depends(auth.get_current_active_user),
):
    _require_parent(current_user)
    return build_parent_dashboard_summary(db, current_user.id)


@router.get("/lesson-reviews/{student_id}", response_model=list[TrainerLessonReviewResponse])
async def get_parent_lesson_reviews(
    student_id: int,
    parent_user_id: int | None = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(auth.get_current_active_user),
):
    """Оценки за занятия, доступные родителю в кабинете и в режиме предпросмотра."""
    effective_parent_id = current_user.id
    if auth.resolve_effective_role(current_user) != UserRole.PARENT:
        if not parent_user_id or not auth.has_permission(current_user, "users.access"):
            raise HTTPException(status_code=403, detail="Not enough permissions")
        parent = db.query(User).filter(User.id == parent_user_id, User.role == UserRole.PARENT).first()
        if parent is None:
            raise HTTPException(status_code=404, detail="Parent not found")
        effective_parent_id = parent.id
    student = db.query(Student).filter(Student.id == student_id, Student.parent_id == effective_parent_id).first()
    if student is None:
        raise HTTPException(status_code=404, detail="Student not found")
    return (
        db.query(TrainerLessonReview)
        .filter(TrainerLessonReview.student_id == student_id)
        .order_by(TrainerLessonReview.lesson_date.desc(), TrainerLessonReview.start_time.desc())
        .all()
    )


@router.post("/questions", response_model=ParentQuestionResponse)
async def create_dashboard_question(
    payload: ParentQuestionCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(auth.get_current_active_user),
):
    _require_parent(current_user)
    try:
        row = await create_parent_question(
            db,
            parent_user=current_user,
            student_id=payload.student_id,
            topic=payload.topic,
            message=payload.message,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    log_action(db, current_user.id, "create", "parent_question", row.id)
    return row


@router.get("/nps", response_model=ParentNpsPromptStatusResponse)
async def get_parent_nps_prompt(
    db: Session = Depends(get_db),
    current_user: User = Depends(auth.get_current_active_user),
):
    _require_parent(current_user)
    status_data = get_nps_prompt_status(db, parent_id=current_user.id, now=utcnow())
    return status_data


@router.post("/nps", response_model=ParentNpsResponseOut)
async def submit_parent_nps(
    payload: ParentNpsSubmitRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(auth.get_current_active_user),
):
    _require_parent(current_user)
    try:
        row = submit_nps_response(
            db,
            parent_id=current_user.id,
            score=payload.score,
            comment=payload.comment,
            now=utcnow(),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return row


@router.get("/me/web-push", response_model=OwnerWorkspaceWebPushStatusResponse)
async def get_parent_dashboard_web_push_status(
    db: Session = Depends(get_db),
    current_user: User = Depends(auth.get_current_active_user),
):
    _require_parent(current_user)
    return OwnerWorkspaceWebPushStatusResponse.model_validate(
        get_parent_web_push_status(db, current_user.id)
    )


@router.post("/me/web-push/subscriptions", response_model=OwnerWorkspaceWebPushStatusResponse)
async def upsert_parent_dashboard_web_push_subscription(
    payload: OwnerWorkspaceWebPushSubscriptionUpsert,
    db: Session = Depends(get_db),
    current_user: User = Depends(auth.get_current_active_user),
):
    _require_parent(current_user)
    if not payload.endpoint.strip():
        raise HTTPException(status_code=400, detail="Endpoint is required")
    return OwnerWorkspaceWebPushStatusResponse.model_validate(
        upsert_parent_web_push_subscription(
            db,
            user_id=current_user.id,
            endpoint=payload.endpoint.strip(),
            p256dh=payload.p256dh.strip(),
            auth=payload.auth.strip(),
            user_agent=(payload.user_agent or "").strip() or None,
        )
    )


@router.post("/me/web-push/subscriptions/remove", response_model=OwnerWorkspaceWebPushStatusResponse)
async def remove_parent_dashboard_web_push_subscription(
    payload: OwnerWorkspaceWebPushSubscriptionDelete,
    db: Session = Depends(get_db),
    current_user: User = Depends(auth.get_current_active_user),
):
    _require_parent(current_user)
    return OwnerWorkspaceWebPushStatusResponse.model_validate(
        remove_parent_web_push_subscription(
            db,
            user_id=current_user.id,
            endpoint=payload.endpoint.strip(),
        )
    )
