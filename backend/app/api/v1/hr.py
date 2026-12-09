"""Employees, Attendance, Leave & Payroll API endpoints — Phase 5 (SRS §4.8)."""
from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import TenantScope, get_business_scope
from app.core.database import get_db
from app.schemas.common import Envelope
from app.schemas.phase5 import (
    AttendanceCreate,
    AttendanceRead,
    EmployeeCreate,
    EmployeeRead,
    LeaveDecisionRequest,
    LeaveRequestCreate,
    LeaveRequestRead,
    PayrollCreate,
    PayrollPayRequest,
    PayrollRunRead,
)
from app.services import hr as hr_service

router = APIRouter(prefix="/hr", tags=["hr"])


@router.get("/employees", response_model=Envelope[list[EmployeeRead]])
def list_employees(
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[list[EmployeeRead]]:
    scope.require_permission("hr.view")
    rows = hr_service.list_employees(db, scope.business_id)
    return Envelope(data=[EmployeeRead.model_validate(r) for r in rows])


@router.post("/employees", response_model=Envelope[EmployeeRead], status_code=status.HTTP_201_CREATED)
def create_employee(
    payload: EmployeeCreate,
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[EmployeeRead]:
    scope.require_permission("hr.create")
    emp = hr_service.create_employee(db, scope.business_id, scope.user.id, payload)
    return Envelope(data=EmployeeRead.model_validate(emp))


@router.get("/attendance", response_model=Envelope[list[AttendanceRead]])
def list_attendance(
    work_date: date | None = Query(default=None),
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[list[AttendanceRead]]:
    scope.require_permission("hr.view")
    rows = hr_service.list_attendance(db, scope.business_id, work_date=work_date)
    return Envelope(data=[AttendanceRead.model_validate(r) for r in rows])


@router.post("/attendance", response_model=Envelope[AttendanceRead], status_code=status.HTTP_201_CREATED)
def record_attendance(
    payload: AttendanceCreate,
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[AttendanceRead]:
    scope.require_permission("hr.create")
    rec = hr_service.record_attendance(db, scope.business_id, scope.user.id, payload)
    return Envelope(data=AttendanceRead.model_validate(rec))


@router.get("/leaves", response_model=Envelope[list[LeaveRequestRead]])
def list_leaves(
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[list[LeaveRequestRead]]:
    scope.require_permission("hr.view")
    rows = hr_service.list_leaves(db, scope.business_id)
    return Envelope(data=[LeaveRequestRead.model_validate(r) for r in rows])


@router.post("/leaves", response_model=Envelope[LeaveRequestRead], status_code=status.HTTP_201_CREATED)
def create_leave(
    payload: LeaveRequestCreate,
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[LeaveRequestRead]:
    scope.require_permission("hr.create")
    req = hr_service.create_leave(db, scope.business_id, scope.user.id, payload)
    return Envelope(data=LeaveRequestRead.model_validate(req))


@router.post("/leaves/{leave_id}/decide", response_model=Envelope[LeaveRequestRead])
def decide_leave(
    leave_id: str,
    payload: LeaveDecisionRequest,
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[LeaveRequestRead]:
    scope.require_permission("hr.approve")
    req = hr_service.decide_leave(db, scope.business_id, scope.user.id, leave_id, payload)
    return Envelope(data=LeaveRequestRead.model_validate(req))


@router.get("/payroll", response_model=Envelope[list[PayrollRunRead]])
def list_payroll(
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[list[PayrollRunRead]]:
    scope.require_permission("hr.view")
    rows = hr_service.list_payroll_runs(db, scope.business_id)
    return Envelope(data=[PayrollRunRead.model_validate(r) for r in rows])


@router.post("/payroll", response_model=Envelope[PayrollRunRead], status_code=status.HTTP_201_CREATED)
def prepare_payroll(
    payload: PayrollCreate,
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[PayrollRunRead]:
    scope.require_permission("hr.create")
    run = hr_service.create_payroll_run(db, scope.business_id, scope.user.id, payload)
    return Envelope(data=PayrollRunRead.model_validate(run))


@router.post("/payroll/{run_id}/approve", response_model=Envelope[PayrollRunRead])
def approve_payroll(
    run_id: str,
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[PayrollRunRead]:
    scope.require_permission("hr.approve")
    run = hr_service.approve_payroll_run(db, scope.business_id, scope.user.id, run_id)
    return Envelope(data=PayrollRunRead.model_validate(run))


@router.post("/payroll/{run_id}/pay", response_model=Envelope[PayrollRunRead])
def pay_payroll(
    run_id: str,
    payload: PayrollPayRequest,
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[PayrollRunRead]:
    scope.require_permission("hr.approve")
    run = hr_service.pay_payroll_run(db, scope.business_id, scope.user.id, run_id, payload)
    return Envelope(data=PayrollRunRead.model_validate(run))
