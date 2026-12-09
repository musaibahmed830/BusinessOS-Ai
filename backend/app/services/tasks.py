"""Projects, Tasks & Unified Approvals Inbox service — Phase 5 (SRS §4.9)."""
from __future__ import annotations

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import TenantScope
from app.models.finance import JournalEntry
from app.models.hr import LeaveRequest, PayrollRun
from app.models.purchases import PurchaseOrder
from app.models.tasks import Project, Task
from app.schemas.phase5 import ApprovalItemRead, ProjectCreate, TaskCreate, TaskUpdate
from app.services.audit import write_audit


def list_projects(db: Session, business_id: str) -> list[Project]:
    return list(
        db.scalars(select(Project).where(Project.business_id == business_id).order_by(Project.created_at.desc())).all()
    )


def create_project(db: Session, business_id: str, actor_user_id: str, payload: ProjectCreate) -> Project:
    proj = Project(
        business_id=business_id,
        name=payload.name.strip(),
        description=payload.description,
        budget=payload.budget,
        start_date=payload.start_date,
        due_date=payload.due_date,
        customer_id=payload.customer_id,
        created_by=actor_user_id,
    )
    db.add(proj)
    db.flush()
    write_audit(
        db,
        action="tasks.project.create",
        business_id=business_id,
        actor_user_id=actor_user_id,
        entity_type="project",
        entity_id=proj.id,
        after={"name": proj.name},
        commit=False,
    )
    db.commit()
    db.refresh(proj)
    return proj


def list_tasks(db: Session, business_id: str, project_id: str | None = None) -> list[Task]:
    stmt = select(Task).where(Task.business_id == business_id)
    if project_id:
        stmt = stmt.where(Task.project_id == project_id)
    return list(db.scalars(stmt.order_by(Task.created_at.desc())).all())


def create_task(db: Session, business_id: str, actor_user_id: str, payload: TaskCreate) -> Task:
    task = Task(
        business_id=business_id,
        project_id=payload.project_id,
        title=payload.title.strip(),
        description=payload.description,
        priority=payload.priority,
        due_date=payload.due_date,
        assignee_user_id=payload.assignee_user_id or actor_user_id,
        created_by=actor_user_id,
    )
    db.add(task)
    db.flush()
    write_audit(
        db,
        action="tasks.task.create",
        business_id=business_id,
        actor_user_id=actor_user_id,
        entity_type="task",
        entity_id=task.id,
        after={"title": task.title, "priority": task.priority},
        commit=False,
    )
    db.commit()
    db.refresh(task)
    return task


def update_task(db: Session, business_id: str, actor_user_id: str, task_id: str, payload: TaskUpdate) -> Task:
    task = db.scalar(select(Task).where(Task.id == task_id, Task.business_id == business_id))
    if task is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Task not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(task, k, v)
    db.commit()
    db.refresh(task)
    return task


def list_pending_approvals(db: Session, scope: TenantScope) -> list[ApprovalItemRead]:
    business_id = scope.business_id
    assert business_id is not None
    items: list[ApprovalItemRead] = []

    if scope.has_permission("purchase.approve"):
        for po in db.scalars(
            select(PurchaseOrder).where(PurchaseOrder.business_id == business_id, PurchaseOrder.status == "draft")
        ).all():
            items.append(
                ApprovalItemRead(
                    entity_type="purchase_order",
                    entity_id=po.id,
                    title=f"Approve PO {po.po_number}",
                    subtitle=f"{po.currency_code} {po.total:.2f}",
                    status=po.status,
                    requested_by=po.created_by,
                    created_at=po.created_at,
                )
            )

    if scope.has_permission("hr.approve"):
        for lr in db.scalars(
            select(LeaveRequest).where(LeaveRequest.business_id == business_id, LeaveRequest.status == "pending")
        ).all():
            items.append(
                ApprovalItemRead(
                    entity_type="leave_request",
                    entity_id=lr.id,
                    title=f"Leave Request ({lr.leave_type})",
                    subtitle=f"{lr.start_date} → {lr.end_date} ({lr.days_count}d)",
                    status=lr.status,
                    requested_by=lr.created_by,
                    created_at=lr.created_at,
                )
            )
        for run in db.scalars(
            select(PayrollRun).where(PayrollRun.business_id == business_id, PayrollRun.status == "draft")
        ).all():
            items.append(
                ApprovalItemRead(
                    entity_type="payroll_run",
                    entity_id=run.id,
                    title=f"Payroll Run {run.period_label}",
                    subtitle=f"Net: {run.currency_code} {run.total_net:.2f}",
                    status=run.status,
                    requested_by=run.prepared_by,
                    created_at=run.created_at,
                )
            )

    if scope.has_permission("finance.approve"):
        for je in db.scalars(
            select(JournalEntry).where(JournalEntry.business_id == business_id, JournalEntry.status == "draft")
        ).all():
            items.append(
                ApprovalItemRead(
                    entity_type="journal_entry",
                    entity_id=je.id,
                    title=f"Post Journal {je.entry_number}",
                    subtitle=je.description,
                    status=je.status,
                    requested_by=je.created_by,
                    created_at=je.created_at,
                )
            )

    items.sort(key=lambda x: x.created_at, reverse=True)
    return items
