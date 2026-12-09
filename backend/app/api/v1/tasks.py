"""Tasks, Projects, Unified Approvals Inbox & Global Search — Phase 5 (SRS §4.9, §4.13)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import TenantScope, get_business_scope
from app.core.database import get_db
from app.models.catalogue import Customer, Product
from app.models.crm import Lead
from app.models.purchases import Supplier
from app.models.sales import SalesInvoice
from app.models.tasks import Project, Task
from app.schemas.common import Envelope
from app.schemas.phase5 import (
    ApprovalItemRead,
    GlobalSearchHit,
    ProjectCreate,
    ProjectRead,
    TaskCreate,
    TaskRead,
    TaskUpdate,
)
from app.services import tasks as task_service

router = APIRouter(tags=["tasks_and_search"])


@router.get("/tasks/projects", response_model=Envelope[list[ProjectRead]])
def list_projects(
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[list[ProjectRead]]:
    rows = task_service.list_projects(db, scope.business_id)
    return Envelope(data=[ProjectRead.model_validate(r) for r in rows])


@router.post("/tasks/projects", response_model=Envelope[ProjectRead], status_code=status.HTTP_201_CREATED)
def create_project(
    payload: ProjectCreate,
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[ProjectRead]:
    proj = task_service.create_project(db, scope.business_id, scope.user.id, payload)
    return Envelope(data=ProjectRead.model_validate(proj))


@router.get("/tasks/items", response_model=Envelope[list[TaskRead]])
def list_tasks(
    project_id: str | None = Query(default=None),
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[list[TaskRead]]:
    rows = task_service.list_tasks(db, scope.business_id, project_id=project_id)
    return Envelope(data=[TaskRead.model_validate(r) for r in rows])


@router.post("/tasks/items", response_model=Envelope[TaskRead], status_code=status.HTTP_201_CREATED)
def create_task(
    payload: TaskCreate,
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[TaskRead]:
    t = task_service.create_task(db, scope.business_id, scope.user.id, payload)
    return Envelope(data=TaskRead.model_validate(t))


@router.patch("/tasks/items/{task_id}", response_model=Envelope[TaskRead])
def update_task(
    task_id: str,
    payload: TaskUpdate,
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[TaskRead]:
    t = task_service.update_task(db, scope.business_id, scope.user.id, task_id, payload)
    return Envelope(data=TaskRead.model_validate(t))


@router.get("/approvals", response_model=Envelope[list[ApprovalItemRead]])
def list_approvals(
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[list[ApprovalItemRead]]:
    return Envelope(data=task_service.list_pending_approvals(db, scope))


@router.get("/search", response_model=Envelope[list[GlobalSearchHit]])
def global_search(
    q: str = Query(min_length=1, max_length=100),
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[list[GlobalSearchHit]]:
    business_id = scope.business_id
    assert business_id is not None
    pat = f"%{q.strip()}%"
    hits: list[GlobalSearchHit] = []

    if scope.has_permission("crm.view") or scope.has_permission("sales.view"):
        for c in db.scalars(
            select(Customer).where(Customer.business_id == business_id, Customer.name.ilike(pat)).limit(6)
        ).all():
            hits.append(GlobalSearchHit(kind="customer", id=c.id, title=c.name, subtitle=c.phone or c.email, route="/customers"))

    if scope.has_permission("crm.view"):
        for ld in db.scalars(
            select(Lead).where(Lead.business_id == business_id, Lead.title.ilike(pat) | Lead.contact_name.ilike(pat)).limit(6)
        ).all():
            hits.append(GlobalSearchHit(kind="lead", id=ld.id, title=ld.title, subtitle=f"{ld.contact_name} · {ld.stage}", route="/customers"))

    if scope.has_permission("inventory.view") or scope.has_permission("sales.view"):
        for p in db.scalars(
            select(Product).where(Product.business_id == business_id, Product.name.ilike(pat)).limit(6)
        ).all():
            hits.append(GlobalSearchHit(kind="product", id=p.id, title=p.name, subtitle=f"Sale: {p.sale_price}", route="/inventory"))

    if scope.has_permission("sales.view"):
        for inv in db.scalars(
            select(SalesInvoice).where(SalesInvoice.business_id == business_id, SalesInvoice.invoice_number.ilike(pat)).limit(6)
        ).all():
            hits.append(GlobalSearchHit(kind="invoice", id=inv.id, title=inv.invoice_number, subtitle=f"Total: {inv.total}", route=f"/sales/invoices/{inv.id}"))

    if scope.has_permission("purchase.view"):
        for s in db.scalars(
            select(Supplier).where(Supplier.business_id == business_id, Supplier.name.ilike(pat)).limit(6)
        ).all():
            hits.append(GlobalSearchHit(kind="supplier", id=s.id, title=s.name, subtitle=s.phone, route="/purchases"))

    for t in db.scalars(
        select(Task).where(Task.business_id == business_id, Task.title.ilike(pat)).limit(6)
    ).all():
        hits.append(GlobalSearchHit(kind="task", id=t.id, title=t.title, subtitle=f"{t.priority} · {t.status}", route="/tasks"))

    for pr in db.scalars(
        select(Project).where(Project.business_id == business_id, Project.name.ilike(pat)).limit(4)
    ).all():
        hits.append(GlobalSearchHit(kind="project", id=pr.id, title=pr.name, subtitle=pr.status, route="/tasks"))

    return Envelope(data=hits)
