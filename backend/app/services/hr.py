"""Employees, Attendance, Leave & Payroll service — Phase 5 (SRS §4.8, §16.2)."""
from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.hr import AttendanceRecord, Employee, LeaveRequest, PayrollLine, PayrollRun
from app.models.tenancy import Business, BusinessSetting
from app.schemas.phase3 import JournalEntryCreate, JournalLineCreate
from app.schemas.phase5 import (
    AttendanceCreate,
    EmployeeCreate,
    LeaveDecisionRequest,
    LeaveRequestCreate,
    PayrollCreate,
    PayrollPayRequest,
)
from app.services import finance as finance_service
from app.services.audit import write_audit


def _maker_checker_enabled(db: Session, business_id: str) -> bool:
    setting = db.scalar(
        select(BusinessSetting).where(
            BusinessSetting.business_id == business_id,
            BusinessSetting.setting_key == "finance_maker_checker",
        )
    )
    return setting is not None and (setting.setting_value or "").lower() == "true"


def list_employees(db: Session, business_id: str) -> list[Employee]:
    return list(
        db.scalars(select(Employee).where(Employee.business_id == business_id).order_by(Employee.full_name)).all()
    )


def create_employee(db: Session, business_id: str, actor_user_id: str, payload: EmployeeCreate) -> Employee:
    emp = Employee(
        business_id=business_id,
        branch_id=payload.branch_id,
        full_name=payload.full_name.strip(),
        job_role=payload.job_role.strip(),
        department=payload.department,
        phone=payload.phone,
        email=str(payload.email) if payload.email else None,
        joining_date=payload.joining_date or date.today(),
        base_salary=payload.base_salary,
        pay_frequency=payload.pay_frequency,
        overtime_hourly_rate=payload.overtime_hourly_rate,
        default_deduction=payload.default_deduction,
    )
    db.add(emp)
    db.flush()
    write_audit(
        db,
        action="hr.employee.create",
        business_id=business_id,
        actor_user_id=actor_user_id,
        entity_type="employee",
        entity_id=emp.id,
        after={"full_name": emp.full_name, "job_role": emp.job_role},
        commit=False,
    )
    db.commit()
    db.refresh(emp)
    return emp


def list_attendance(db: Session, business_id: str, work_date: date | None = None) -> list[AttendanceRecord]:
    stmt = select(AttendanceRecord).where(AttendanceRecord.business_id == business_id)
    if work_date:
        stmt = stmt.where(AttendanceRecord.work_date == work_date)
    return list(db.scalars(stmt.order_by(AttendanceRecord.work_date.desc())).all())


def record_attendance(db: Session, business_id: str, actor_user_id: str, payload: AttendanceCreate) -> AttendanceRecord:
    emp = db.scalar(select(Employee).where(Employee.id == payload.employee_id, Employee.business_id == business_id))
    if emp is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Employee not found")
    wdate = payload.work_date or date.today()
    existing = db.scalar(
        select(AttendanceRecord).where(
            AttendanceRecord.employee_id == emp.id,
            AttendanceRecord.work_date == wdate,
        )
    )
    if existing is not None:
        existing.status = payload.status
        existing.overtime_hours = payload.overtime_hours
        existing.source = payload.source
        existing.notes = payload.notes
        existing.recorded_by = actor_user_id
        db.commit()
        db.refresh(existing)
        return existing

    rec = AttendanceRecord(
        business_id=business_id,
        employee_id=emp.id,
        work_date=wdate,
        status=payload.status,
        check_in_at=datetime.now(timezone.utc) if payload.status in {"present", "late", "half_day"} else None,
        overtime_hours=payload.overtime_hours,
        source=payload.source,
        notes=payload.notes,
        recorded_by=actor_user_id,
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)
    return rec


def list_leaves(db: Session, business_id: str) -> list[LeaveRequest]:
    return list(
        db.scalars(select(LeaveRequest).where(LeaveRequest.business_id == business_id).order_by(LeaveRequest.created_at.desc())).all()
    )


def create_leave(db: Session, business_id: str, actor_user_id: str, payload: LeaveRequestCreate) -> LeaveRequest:
    emp = db.scalar(select(Employee).where(Employee.id == payload.employee_id, Employee.business_id == business_id))
    if emp is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Employee not found")
    if payload.end_date < payload.start_date:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "end_date cannot precede start_date")
    days = Decimal(str((payload.end_date - payload.start_date).days + 1))
    req = LeaveRequest(
        business_id=business_id,
        employee_id=emp.id,
        leave_type=payload.leave_type,
        start_date=payload.start_date,
        end_date=payload.end_date,
        days_count=days,
        reason=payload.reason.strip(),
        created_by=actor_user_id,
    )
    db.add(req)
    db.commit()
    db.refresh(req)
    return req


def decide_leave(
    db: Session, business_id: str, actor_user_id: str, leave_id: str, payload: LeaveDecisionRequest
) -> LeaveRequest:
    req = db.scalar(select(LeaveRequest).where(LeaveRequest.id == leave_id, LeaveRequest.business_id == business_id))
    if req is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Leave request not found")
    if req.status != "pending":
        raise HTTPException(status.HTTP_409_CONFLICT, f"Leave request is already {req.status}")
    req.status = payload.decision
    req.reviewed_by = actor_user_id
    req.reviewed_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(req)
    return req


def list_payroll_runs(db: Session, business_id: str) -> list[PayrollRun]:
    return list(
        db.scalars(
            select(PayrollRun).where(PayrollRun.business_id == business_id).order_by(PayrollRun.created_at.desc())
        ).all()
    )


def create_payroll_run(db: Session, business_id: str, actor_user_id: str, payload: PayrollCreate) -> PayrollRun:
    emps = list(
        db.scalars(
            select(Employee).where(Employee.business_id == business_id, Employee.employment_status == "active")
        ).all()
    )
    if not emps:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "No active employees found for payroll")

    biz = db.get(Business, business_id)
    run = PayrollRun(
        business_id=business_id,
        period_label=payload.period_label.strip(),
        period_start=payload.period_start,
        period_end=payload.period_end,
        status="draft",
        currency_code=biz.currency_code if biz else "PKR",
        prepared_by=actor_user_id,
    )
    total_gross = Decimal("0")
    total_ded = Decimal("0")
    total_net = Decimal("0")

    for emp in emps:
        att_rows = db.scalars(
            select(AttendanceRecord).where(
                AttendanceRecord.employee_id == emp.id,
                AttendanceRecord.work_date >= payload.period_start,
                AttendanceRecord.work_date <= payload.period_end,
            )
        ).all()
        ot_hours = sum((Decimal(r.overtime_hours) for r in att_rows), Decimal("0"))
        ot_pay = (ot_hours * Decimal(emp.overtime_hourly_rate)).quantize(Decimal("0.0001"))
        bonus = Decimal(payload.bonuses.get(emp.id, Decimal("0")))
        ded = Decimal(emp.default_deduction)
        base = Decimal(emp.base_salary)
        net = max(Decimal("0"), base + ot_pay + bonus - ded)

        run.lines.append(
            PayrollLine(
                employee_id=emp.id,
                employee_name=emp.full_name,
                base_pay=base,
                overtime_pay=ot_pay,
                bonus=bonus,
                deductions=ded,
                net_pay=net,
            )
        )
        total_gross += base + ot_pay + bonus
        total_ded += ded
        total_net += net

    run.total_gross = total_gross
    run.total_deductions = total_ded
    run.total_net = total_net
    db.add(run)
    db.flush()
    write_audit(
        db,
        action="hr.payroll.prepare",
        business_id=business_id,
        actor_user_id=actor_user_id,
        entity_type="payroll_run",
        entity_id=run.id,
        after={"period_label": run.period_label, "total_net": str(run.total_net)},
        commit=False,
    )
    db.commit()
    db.refresh(run)
    return run


def approve_payroll_run(db: Session, business_id: str, actor_user_id: str, run_id: str) -> PayrollRun:
    run = db.scalar(select(PayrollRun).where(PayrollRun.id == run_id, PayrollRun.business_id == business_id))
    if run is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Payroll run not found")
    if run.status != "draft":
        raise HTTPException(status.HTTP_409_CONFLICT, f"Payroll run is already '{run.status}'")
    if _maker_checker_enabled(db, business_id) and run.prepared_by == actor_user_id:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Maker-checker enabled: preparer cannot approve their own payroll run",
        )
    run.status = "approved"
    run.approved_by = actor_user_id
    run.approved_at = datetime.now(timezone.utc)
    write_audit(
        db,
        action="hr.payroll.approve",
        business_id=business_id,
        actor_user_id=actor_user_id,
        entity_type="payroll_run",
        entity_id=run.id,
        commit=False,
    )
    db.commit()
    db.refresh(run)
    return run


def pay_payroll_run(
    db: Session, business_id: str, actor_user_id: str, run_id: str, payload: PayrollPayRequest
) -> PayrollRun:
    run = db.scalar(select(PayrollRun).where(PayrollRun.id == run_id, PayrollRun.business_id == business_id))
    if run is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Payroll run not found")
    if run.status != "approved":
        raise HTTPException(status.HTTP_409_CONFLICT, "Payroll run must be approved before payment")

    amt = Decimal(run.total_net)
    if amt > Decimal("0"):
        by_code = finance_service.ensure_default_chart_of_accounts(db, business_id)
        asset_code = "1000" if payload.method == "cash" else ("1020" if payload.method == "wallet" else "1010")
        finance_service.create_journal_entry(
            db,
            business_id=business_id,
            actor_user_id=actor_user_id,
            can_post=True,
            commit=False,
            payload=JournalEntryCreate(
                entry_date=date.today(),
                reference_type="payroll_run",
                reference_id=run.id,
                description=f"Payroll {run.period_label}",
                post_immediately=True,
                lines=[
                    JournalLineCreate(account_id=by_code["5300"].id, description=f"Salaries {run.period_label}", debit=amt),
                    JournalLineCreate(account_id=by_code[asset_code].id, description=f"Payroll paid ({payload.method})", credit=amt),
                ],
            ),
        )

    run.status = "paid"
    run.paid_at = datetime.now(timezone.utc)
    write_audit(
        db,
        action="hr.payroll.pay",
        business_id=business_id,
        actor_user_id=actor_user_id,
        entity_type="payroll_run",
        entity_id=run.id,
        after={"total_net": str(run.total_net), "method": payload.method},
        commit=False,
    )
    db.commit()
    db.refresh(run)
    return run
