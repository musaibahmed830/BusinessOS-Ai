"""AI assistant orchestration service — Phase 4 (SRS §5, §15.3).

Safety guarantees:
- AI never writes directly to production tables; confirmed actions execute validated
  domain services (sales_service, finance_service, inventory_service).
- Every query enforces tenant isolation and user RBAC permissions.
- Ambiguous commands (e.g. multiple customers named 'Ali', unclear transaction type,
  or ambiguous date) ask focused clarifications instead of guessing.
- Every parse/validation/execution logs a ToolExecution record + AuditEvent on commit.
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
import json
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import TenantScope
from app.models.ai import AIActionDraft, Conversation, Message, ToolExecution, Transcript
from app.models.audit import AuditEvent
from app.models.catalogue import Customer, Product
from app.models.finance import Account
from app.models.tenancy import Branch, BusinessSetting, Warehouse
from app.schemas.phase2 import (
    CategoryCreate,
    CustomerCreate,
    InitialPaymentCreate,
    ProductCreate,
    SalesInvoiceCreate,
    SalesInvoiceLineCreate,
    StockTransferCreate,
    StockTransferLineCreate,
)
from app.schemas.phase3 import ExpenseCreate
from app.schemas.phase4 import (
    AIActionDraftRead,
    AICommandRequest,
    AICommandResponse,
    AIDraftUpdateRequest,
    AIMessageRead,
    ClarificationOption,
)
from app.schemas.phase5 import (
    EmployeeCreate,
    LeadCreate,
    ProjectCreate,
    PurchaseOrderCreate,
    PurchaseOrderLineCreate,
    SupplierCreate,
    TaskCreate,
)
from app.services import catalogue as catalogue_service
from app.services import crm as crm_service
from app.services import finance as finance_service
from app.services import hr as hr_service
from app.services import inventory as inventory_service
from app.services import purchases as purchase_service
from app.services import sales as sales_service
from app.services import tasks as task_service
from app.services import tenancy as tenancy_service
from app.services.ai_providers import ParsedIntent, get_intent_parser
from app.services.audit import write_audit


def _serialize_draft(draft: AIActionDraft | None) -> AIActionDraftRead | None:
    if draft is None:
        return None
    opts_raw = json.loads(draft.clarification_options_json) if draft.clarification_options_json else []
    return AIActionDraftRead(
        id=draft.id,
        conversation_id=draft.conversation_id,
        intent_class=draft.intent_class,
        action_type=draft.action_type,
        status=draft.status,
        payload=json.loads(draft.payload_json or "{}"),
        summary_text=draft.summary_text,
        clarification_question=draft.clarification_question,
        clarification_options=[ClarificationOption(**o) for o in opts_raw],
        confidence=Decimal(draft.confidence),
        requires_confirmation=draft.requires_confirmation,
        result_entity_type=draft.result_entity_type,
        result_entity_id=draft.result_entity_id,
        created_at=draft.created_at,
    )


def _serialize_message(db: Session, msg: Message) -> AIMessageRead:
    draft = db.get(AIActionDraft, msg.draft_id) if msg.draft_id else None
    meta = json.loads(msg.metadata_json) if msg.metadata_json else {}
    return AIMessageRead(
        id=msg.id,
        role=msg.role,
        content=msg.content,
        intent_class=msg.intent_class,
        draft=_serialize_draft(draft),
        metadata=meta,
        created_at=msg.created_at,
    )


def _log_tool(
    db: Session,
    *,
    business_id: str,
    user_id: str,
    model_version: str,
    tool_name: str,
    arguments: dict[str, Any],
    validation_result: str,
    outcome: str,
    draft_id: str | None = None,
    result: dict[str, Any] | None = None,
    error_message: str | None = None,
) -> None:
    db.add(
        ToolExecution(
            business_id=business_id,
            user_id=user_id,
            draft_id=draft_id,
            model_version=model_version,
            tool_name=tool_name,
            arguments_json=json.dumps(arguments, default=str),
            validation_result=validation_result,
            outcome=outcome,
            result_json=json.dumps(result, default=str) if result else None,
            error_message=error_message,
        )
    )


def list_conversations(db: Session, scope: TenantScope) -> list[Conversation]:
    return list(
        db.scalars(
            select(Conversation)
            .where(
                Conversation.business_id == scope.business_id,
                Conversation.user_id == scope.user.id,
            )
            .order_by(Conversation.updated_at.desc())
            .limit(30)
        ).all()
    )


def get_conversation_messages(
    db: Session, scope: TenantScope, conversation_id: str
) -> list[AIMessageRead]:
    conv = db.scalar(
        select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.business_id == scope.business_id,
            Conversation.user_id == scope.user.id,
        )
    )
    if conv is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Conversation not found")
    msgs = db.scalars(
        select(Message)
        .where(Message.conversation_id == conv.id, Message.business_id == scope.business_id)
        .order_by(Message.created_at.asc())
    ).all()
    return [_serialize_message(db, m) for m in msgs]


def list_tool_executions(db: Session, scope: TenantScope) -> list[ToolExecution]:
    return list(
        db.scalars(
            select(ToolExecution)
            .where(ToolExecution.business_id == scope.business_id)
            .order_by(ToolExecution.created_at.desc())
            .limit(100)
        ).all()
    )


def process_command(
    db: Session, scope: TenantScope, payload: AICommandRequest
) -> AICommandResponse:
    business_id = scope.business_id
    assert business_id is not None

    if payload.conversation_id:
        conv = db.scalar(
            select(Conversation).where(
                Conversation.id == payload.conversation_id,
                Conversation.business_id == business_id,
                Conversation.user_id == scope.user.id,
            )
        )
        if conv is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Conversation not found")
    else:
        conv = Conversation(
            business_id=business_id,
            user_id=scope.user.id,
            title=payload.text.strip()[:60],
            language=payload.language,
            retain_audio=payload.retain_audio,
        )
        db.add(conv)
        db.flush()

    transcript = Transcript(
        business_id=business_id,
        conversation_id=conv.id,
        user_id=scope.user.id,
        raw_text=payload.raw_transcript or payload.text,
        edited_text=payload.text if payload.raw_transcript and payload.raw_transcript != payload.text else None,
        language=payload.language,
        confidence=payload.confidence,
        stt_provider=payload.stt_provider,
        audio_retained=payload.retain_audio,
    )
    db.add(transcript)
    db.flush()

    user_msg = Message(
        business_id=business_id,
        conversation_id=conv.id,
        role="user",
        content=payload.text.strip(),
        transcript_id=transcript.id,
    )
    db.add(user_msg)
    db.flush()

    parsed = get_intent_parser().parse(payload.text, payload.language)

    # Check if this reply resolves the most recent needs_clarification draft in this conversation
    follow_up_res = _try_resolve_pending_clarification(
        db, scope=scope, conv=conv, raw_text=payload.text.strip(), parsed=parsed
    )
    if follow_up_res is not None:
        assistant_text, intent_class, draft, meta = follow_up_res
    else:
        assistant_text, intent_class, draft, meta = _execute_or_draft(
            db, scope=scope, conv=conv, parsed=parsed, input_confidence=payload.confidence
        )

    assistant_msg = Message(
        business_id=business_id,
        conversation_id=conv.id,
        role="assistant",
        content=assistant_text,
        intent_class=intent_class,
        draft_id=draft.id if draft else None,
        metadata_json=json.dumps(meta, default=str) if meta else None,
    )
    db.add(assistant_msg)
    conv.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(user_msg)
    db.refresh(assistant_msg)

    return AICommandResponse(
        conversation_id=conv.id,
        user_message=_serialize_message(db, user_msg),
        assistant_message=_serialize_message(db, assistant_msg),
    )


def _execute_or_draft(
    db: Session,
    *,
    scope: TenantScope,
    conv: Conversation,
    parsed: ParsedIntent,
    input_confidence: Decimal,
) -> tuple[str, str, AIActionDraft | None, dict[str, Any]]:
    business_id = scope.business_id
    assert business_id is not None

    # 0. Conversational / Help replies
    if parsed.intent_class == "chat":
        if parsed.action_type == "help":
            reply = (
                "Assalam-o-Alaikum! I understand every section of BusinessOS AI in English, Roman Urdu & اردو:\n"
                "• Overview: 'Aaj ka summary' or 'How is my business?'\n"
                "• Sales & POS: 'Aaj kitni sale hui?', 'Show invoices', 'Ali ko 12,000 ki invoice bana do'\n"
                "• Inventory & Categories: 'Categories dikhao', 'Products list', 'Low stock', 'Add category Beverages', 'Add product Shampoo 350'\n"
                "• Finance: 'Profit this month', 'Balance sheet', 'Cash balance', 'Aaj ke kharche', 'Kal 3,500 ka petrol expense add karo'\n"
                "• Purchases: 'Suppliers dikhao', 'Payables', 'Open POs', 'Supplier add kro Metro', 'Create PO'\n"
                "• CRM & Leads: 'Customers dikhao', 'Leads pipeline', 'Customer add kro Ali naam ka', 'Lead add kro Bilal 50000'\n"
                "• HR & Payroll: 'Employees list', 'Aaj ki attendance', 'Leaves', 'Payroll status', 'Add employee Sara 40000'\n"
                "• Work & Settings: 'My tasks', 'Projects', 'Pending approvals', 'Branches & warehouses', 'Active features'"
            )
        else:
            reply = (
                "I didn't match a specific business action yet. Try asking about any section — for example:\n"
                "• 'Aaj ka overview dikhao' (Briefing)\n"
                "• 'Categories dikhao' / 'Products list' / 'Low stock'\n"
                "• 'Employees list' / 'My tasks' / 'Suppliers dikhao'\n"
                "• 'Customer add kro Ali naam ka' / 'Add category Cosmetics'"
            )
        return reply, "chat", None, {}

    # 1. External action (WhatsApp / SMS reminder) — disabled in Phase 4 (§15.3)
    if parsed.intent_class == "external":
        _log_tool(
            db,
            business_id=business_id,
            user_id=scope.user.id,
            model_version=parsed.model_version,
            tool_name="external.send_reminder",
            arguments=parsed.entities,
            validation_result="rejected",
            outcome="blocked",
            error_message="WhatsApp/SMS integration is not configured",
        )
        return (
            "WhatsApp/SMS reminder integration is not configured yet. No message was sent.",
            "blocked",
            None,
            {"integration_active": False},
        )

    # 2. Read/query intents (enforce RBAC strictly — §15.3)
    if parsed.intent_class == "query":
        return _handle_query(db, scope=scope, parsed=parsed)

    # 3. Ambiguous / clarification needed
    if parsed.intent_class == "clarify":
        if parsed.action_type == "create_customer":
            return _build_customer_draft(db, scope=scope, conv=conv, parsed=parsed, input_confidence=input_confidence)
        if parsed.action_type == "create_product":
            return _build_product_draft(db, scope=scope, conv=conv, parsed=parsed, input_confidence=input_confidence)
        if parsed.action_type == "create_category":
            return _build_category_draft(db, scope=scope, conv=conv, parsed=parsed, input_confidence=input_confidence)
        if parsed.action_type == "create_supplier":
            return _build_supplier_draft(db, scope=scope, conv=conv, parsed=parsed, input_confidence=input_confidence)
        if parsed.action_type == "create_employee":
            return _build_employee_draft(db, scope=scope, conv=conv, parsed=parsed, input_confidence=input_confidence)
        amt = parsed.entities.get("amount")
        target = parsed.entities.get("target_name")
        if "transaction_type" in parsed.ambiguous_fields:
            question = (
                f"Should I prepare a Sale Invoice or an Expense"
                f"{f' for {target}' if target else ''}"
                f"{f' of {amt}' if amt else ''}?"
            )
            options = [
                {"id": "opt-sale", "label": "Sale Invoice", "field": "action_type", "value": "create_sale_invoice"},
                {"id": "opt-exp", "label": "Expense", "field": "action_type", "value": "create_expense"},
            ]
        elif "amount" in parsed.ambiguous_fields:
            question = "Please specify the amount (in numbers) for this entry."
            options = []
        else:
            question = "Please confirm the date (YYYY-MM-DD) — DD/MM formats can be ambiguous."
            options = []

        draft = AIActionDraft(
            business_id=business_id,
            conversation_id=conv.id,
            user_id=scope.user.id,
            intent_class="clarify",
            action_type=parsed.action_type,
            status="needs_clarification",
            payload_json=json.dumps(parsed.entities, default=str),
            summary_text=question,
            clarification_question=question,
            clarification_options_json=json.dumps(options),
            confidence=min(parsed.confidence, input_confidence),
        )
        db.add(draft)
        db.flush()
        _log_tool(
            db,
            business_id=business_id,
            user_id=scope.user.id,
            draft_id=draft.id,
            model_version=parsed.model_version,
            tool_name=f"draft.{parsed.action_type}",
            arguments=parsed.entities,
            validation_result="clarify",
            outcome="pending",
        )
        return question, "clarify", draft, {}

    # 4. Draft creation intents
    if parsed.action_type == "create_category":
        return _build_category_draft(db, scope=scope, conv=conv, parsed=parsed, input_confidence=input_confidence)
    if parsed.action_type == "create_customer":
        return _build_customer_draft(db, scope=scope, conv=conv, parsed=parsed, input_confidence=input_confidence)
    if parsed.action_type == "create_product":
        return _build_product_draft(db, scope=scope, conv=conv, parsed=parsed, input_confidence=input_confidence)
    if parsed.action_type == "create_supplier":
        return _build_supplier_draft(db, scope=scope, conv=conv, parsed=parsed, input_confidence=input_confidence)
    if parsed.action_type == "create_purchase_order":
        return _build_purchase_order_draft(db, scope=scope, conv=conv, parsed=parsed, input_confidence=input_confidence)
    if parsed.action_type == "create_lead":
        return _build_lead_draft(db, scope=scope, conv=conv, parsed=parsed, input_confidence=input_confidence)
    if parsed.action_type == "create_employee":
        return _build_employee_draft(db, scope=scope, conv=conv, parsed=parsed, input_confidence=input_confidence)
    if parsed.action_type == "create_project":
        return _build_project_draft(db, scope=scope, conv=conv, parsed=parsed, input_confidence=input_confidence)
    if parsed.action_type == "create_task":
        return _build_task_draft(db, scope=scope, conv=conv, parsed=parsed, input_confidence=input_confidence)
    if parsed.action_type == "create_expense":
        return _build_expense_draft(db, scope=scope, conv=conv, parsed=parsed, input_confidence=input_confidence)
    if parsed.action_type == "create_sale_invoice":
        return _build_sale_draft(db, scope=scope, conv=conv, parsed=parsed, input_confidence=input_confidence)
    if parsed.action_type == "create_stock_transfer":
        return _build_transfer_draft(db, scope=scope, conv=conv, parsed=parsed, input_confidence=input_confidence)

    return "I didn't recognise that business command. Try asking for today's sales, adding a customer/product, or recording an expense.", "clarify", None, {}


def _handle_query(
    db: Session, *, scope: TenantScope, parsed: ParsedIntent
) -> tuple[str, str, AIActionDraft | None, dict[str, Any]]:
    business_id = scope.business_id
    assert business_id is not None

    if parsed.action_type == "sales_summary":
        if not (scope.has_permission("sales.view") or scope.has_permission("dashboard.view")):
            _log_tool(
                db,
                business_id=business_id,
                user_id=scope.user.id,
                model_version=parsed.model_version,
                tool_name="sales.summary",
                arguments=parsed.entities,
                validation_result="permission_denied",
                outcome="blocked",
            )
            return "Permission denied: you need sales.view permission to view sales totals.", "blocked", None, {}
        date_range = parsed.entities.get("range", "today")
        summary = sales_service.get_dashboard_summary(db, business_id, date_range=date_range)
        text = (
            f"Sales summary ({date_range}):\n"
            f"• Gross sales: {summary.currency_code} {summary.gross_sales:.2f} (before discounts/returns)\n"
            f"• Net sales: {summary.currency_code} {summary.net_sales:.2f} (after discounts/refunds)\n"
            f"• Collections: {summary.currency_code} {summary.collections:.2f} across {summary.invoice_count} invoice(s)."
        )
        _log_tool(
            db,
            business_id=business_id,
            user_id=scope.user.id,
            model_version=parsed.model_version,
            tool_name="sales.summary",
            arguments=parsed.entities,
            validation_result="ok",
            outcome="success",
            result={"invoice_count": summary.invoice_count, "net_sales": str(summary.net_sales)},
        )
        return text, "query", None, {"route": "/sales/invoices"}

    if parsed.action_type == "profit_summary":
        if not scope.has_permission("finance.view"):
            _log_tool(
                db,
                business_id=business_id,
                user_id=scope.user.id,
                model_version=parsed.model_version,
                tool_name="finance.pnl",
                arguments=parsed.entities,
                validation_result="permission_denied",
                outcome="blocked",
            )
            return "Permission denied: you need finance.view permission to view profit figures.", "blocked", None, {}
        end = date.today()
        start = end.replace(day=1)
        pnl = finance_service.get_profit_and_loss(db, business_id, start, end)
        text = (
            f"Profit & Loss ({start} to {end}, from posted GL entries):\n"
            f"• Income: {pnl.currency_code} {pnl.total_income:.2f}\n"
            f"• Expenses: {pnl.currency_code} {pnl.total_expenses:.2f}\n"
            f"• Net profit: {pnl.currency_code} {pnl.net_profit:.2f}"
        )
        _log_tool(
            db,
            business_id=business_id,
            user_id=scope.user.id,
            model_version=parsed.model_version,
            tool_name="finance.pnl",
            arguments={"start": start.isoformat(), "end": end.isoformat()},
            validation_result="ok",
            outcome="success",
        )
        return text, "query", None, {"route": "/finance"}

    if parsed.action_type == "overdue_receivables":
        if not (scope.has_permission("sales.view") or scope.has_permission("finance.view")):
            _log_tool(
                db,
                business_id=business_id,
                user_id=scope.user.id,
                model_version=parsed.model_version,
                tool_name="finance.receivables",
                arguments={},
                validation_result="permission_denied",
                outcome="blocked",
            )
            return "Permission denied: requires sales.view or finance.view.", "blocked", None, {}
        ar = finance_service.get_receivables_ageing(db, business_id)
        if not ar.items:
            text = "No unpaid customer invoices right now."
        else:
            lines = [
                f"• {it.customer_name} ({it.invoice_number}): {ar.currency_code} {it.balance_due:.2f} ({it.days_outstanding}d)"
                for it in ar.items[:10]
            ]
            text = f"Receivables total: {ar.currency_code} {ar.total_receivable:.2f}\n" + "\n".join(lines)
        _log_tool(
            db,
            business_id=business_id,
            user_id=scope.user.id,
            model_version=parsed.model_version,
            tool_name="finance.receivables",
            arguments={},
            validation_result="ok",
            outcome="success",
        )
        return text, "query", None, {"route": "/finance"}

    if parsed.action_type == "payables_summary":
        if not scope.has_permission("purchase.view"):
            return "Permission denied: requires purchase.view.", "blocked", None, {}
        rep = purchase_service.get_payables_summary(db, business_id)
        if not rep.items:
            text = "No unpaid supplier bills right now."
        else:
            lines = [f"• {it['supplier_name']} ({it['bill_number']}): {rep.currency_code} {it['balance_due']}" for it in rep.items[:10]]
            text = f"Supplier payables total: {rep.currency_code} {rep.total_payable:.2f}\n" + "\n".join(lines)
        return text, "query", None, {"route": "/purchases"}

    if parsed.action_type == "pending_approvals":
        items = task_service.list_pending_approvals(db, scope)
        if not items:
            return "No pending approvals right now.", "query", None, {}
        lines = [f"• {it.title}: {it.subtitle}" for it in items[:10]]
        return f"{len(items)} pending approval(s):\n" + "\n".join(lines), "query", None, {}

    if parsed.action_type == "business_briefing":
        summary = sales_service.get_dashboard_summary(db, business_id, date_range=parsed.entities.get("range", "today"))
        parts = [
            f"Business Overview ({summary.currency_code}):",
            f"• Sales (today): Gross {summary.currency_code} {summary.gross_sales:.2f} · Net {summary.currency_code} {summary.net_sales:.2f} ({summary.invoice_count} invoice(s))",
            f"• Collections: {summary.currency_code} {summary.collections:.2f}",
        ]
        if scope.has_permission("finance.view"):
            end = date.today()
            pnl = finance_service.get_profit_and_loss(db, business_id, end.replace(day=1), end)
            ar = finance_service.get_receivables_ageing(db, business_id)
            parts.append(f"• Profit MTD: {pnl.currency_code} {pnl.net_profit:.2f} · Receivables: {ar.currency_code} {ar.total_receivable:.2f}")
        if scope.has_permission("purchase.view"):
            ap = purchase_service.get_payables_summary(db, business_id)
            parts.append(f"• Supplier payables: {ap.currency_code} {ap.total_payable:.2f}")
        if scope.has_permission("inventory.view"):
            parts.append(f"• Low-stock alerts: {summary.low_stock_count} · Active products: {summary.product_count}")
        approvals = task_service.list_pending_approvals(db, scope)
        parts.append(f"• Pending approvals: {len(approvals)}")
        return "\n".join(parts), "query", None, {}

    if parsed.action_type == "list_invoices":
        if not scope.has_permission("sales.view"):
            return "Permission denied: requires sales.view.", "blocked", None, {}
        invs = sales_service.list_invoices(db, business_id)
        if not invs:
            return "No sales invoices recorded yet.", "query", None, {"route": "/sales/invoices"}
        lines = [f"• {i.invoice_number} ({i.status}): {i.total:.2f} (Due: {i.balance_due:.2f})" for i in invs[:10]]
        return f"{len(invs)} invoice(s) found:\n" + "\n".join(lines), "query", None, {"route": "/sales/invoices"}

    if parsed.action_type == "list_categories":
        if not (scope.has_permission("inventory.view") or scope.has_permission("sales.view")):
            return "Permission denied: requires inventory.view.", "blocked", None, {}
        cats = catalogue_service.list_categories(db, business_id)
        if not cats:
            return "No categories created yet. Say 'Add category Beverages' to create one.", "query", None, {"route": "/inventory"}
        return f"{len(cats)} category/categories:\n" + "\n".join(f"• {c.name}" for c in cats[:20]), "query", None, {"route": "/inventory"}

    if parsed.action_type == "list_products":
        if not (scope.has_permission("inventory.view") or scope.has_permission("sales.view")):
            return "Permission denied: requires inventory.view.", "blocked", None, {}
        prods = catalogue_service.list_products(db, business_id)
        if not prods:
            return "No products in catalogue yet. Say 'Add product Shampoo 350' to create one.", "query", None, {"route": "/inventory"}
        lines = [f"• {p.name}: Sale {p.sale_price:.2f} (Cost {p.cost_price:.2f})" for p in prods[:12]]
        return f"{len(prods)} product(s):\n" + "\n".join(lines), "query", None, {"route": "/inventory"}

    if parsed.action_type == "stock_overview":
        if not scope.has_permission("inventory.view"):
            return "Permission denied: requires inventory.view.", "blocked", None, {}
        bals = inventory_service.list_stock_balances(db, business_id)
        if not bals:
            return "No warehouse stock movements recorded yet.", "query", None, {"route": "/inventory"}
        lines = [f"• {b.product_name} ({b.warehouse_name}): {b.quantity:.1f}{' [LOW]' if b.is_low_stock else ''}" for b in bals[:12]]
        return f"Stock across {len(bals)} record(s):\n" + "\n".join(lines), "query", None, {"route": "/inventory"}

    if parsed.action_type == "list_expenses":
        if not scope.has_permission("finance.view"):
            return "Permission denied: requires finance.view.", "blocked", None, {}
        exps = finance_service.list_expenses(db, business_id)
        if not exps:
            return "No expenses recorded yet.", "query", None, {"route": "/finance"}
        total = sum((Decimal(e.amount) for e in exps), Decimal("0"))
        lines = [f"• {e.expense_date}: {e.description} — {e.currency_code} {e.amount:.2f}" for e in exps[:10]]
        return f"{len(exps)} expense(s), total {exps[0].currency_code} {total:.2f}:\n" + "\n".join(lines), "query", None, {"route": "/finance"}

    if parsed.action_type == "cash_bank_summary":
        if not scope.has_permission("finance.view"):
            return "Permission denied: requires finance.view.", "blocked", None, {}
        banks = finance_service.list_bank_accounts(db, business_id)
        end = date.today()
        cf = finance_service.get_cash_flow(db, business_id, end.replace(day=1), end)
        lines = [f"• {b.name} ({b.account_kind}): {b.currency_code} {b.balance:.2f}" for b in banks]
        lines.append(f"• MTD Cash Flow: In {cf.currency_code} {cf.inflows:.2f} / Out {cf.outflows:.2f} (Net {cf.net_cash_flow:.2f})")
        return "Cash & Bank Summary:\n" + "\n".join(lines), "query", None, {"route": "/finance"}

    if parsed.action_type == "balance_sheet_summary":
        if not scope.has_permission("finance.view"):
            return "Permission denied: requires finance.view.", "blocked", None, {}
        bs = finance_service.get_balance_sheet(db, business_id)
        text = (
            f"Balance Sheet ({bs.currency_code}, {'Balanced' if bs.is_balanced else 'Check Ledger'}):\n"
            f"• Total Assets: {bs.currency_code} {bs.total_assets:.2f}\n"
            f"• Total Liabilities: {bs.currency_code} {bs.total_liabilities:.2f}\n"
            f"• Total Equity (incl. net profit): {bs.currency_code} {bs.total_equity:.2f}"
        )
        return text, "query", None, {"route": "/finance"}

    if parsed.action_type == "list_suppliers":
        if not scope.has_permission("purchase.view"):
            return "Permission denied: requires purchase.view.", "blocked", None, {}
        sups = purchase_service.list_suppliers(db, business_id)
        if not sups:
            return "No suppliers added yet. Say 'Add supplier Metro Traders' to create one.", "query", None, {"route": "/purchases"}
        lines = [f"• {s.name}{f' ({s.phone})' if s.phone else ''} · Terms {s.payment_terms_days}d" for s in sups[:12]]
        return f"{len(sups)} supplier(s):\n" + "\n".join(lines), "query", None, {"route": "/purchases"}

    if parsed.action_type == "list_purchase_orders":
        if not scope.has_permission("purchase.view"):
            return "Permission denied: requires purchase.view.", "blocked", None, {}
        pos = purchase_service.list_purchase_orders(db, business_id)
        if not pos:
            return "No purchase orders created yet.", "query", None, {"route": "/purchases"}
        lines = [f"• {p.po_number} ({p.status}): {p.currency_code} {p.total:.2f}" for p in pos[:10]]
        return f"{len(pos)} purchase order(s):\n" + "\n".join(lines), "query", None, {"route": "/purchases"}

    if parsed.action_type == "list_customers":
        if not (scope.has_permission("crm.view") or scope.has_permission("sales.view")):
            return "Permission denied: requires crm.view or sales.view.", "blocked", None, {}
        custs = catalogue_service.list_customers(db, business_id)
        if not custs:
            return "No customers yet. Say 'Customer add kro Ali naam ka' to create one.", "query", None, {"route": "/customers"}
        lines = [f"• {c.name}{f' ({c.phone})' if c.phone else ''}" for c in custs[:15]]
        return f"{len(custs)} customer(s):\n" + "\n".join(lines), "query", None, {"route": "/customers"}

    if parsed.action_type == "list_leads":
        if not scope.has_permission("crm.view"):
            return "Permission denied: requires crm.view.", "blocked", None, {}
        leads = crm_service.list_leads(db, business_id)
        if not leads:
            return "No CRM leads yet. Say 'Add lead Bilal Mart 50000' to create one.", "query", None, {"route": "/customers"}
        lines = [f"• {l.title} ({l.contact_name}) · {l.stage} · Est {l.expected_value:.0f}" for l in leads[:10]]
        return f"{len(leads)} CRM lead(s):\n" + "\n".join(lines), "query", None, {"route": "/customers"}

    if parsed.action_type == "list_employees":
        if not scope.has_permission("hr.view"):
            return "Permission denied: requires hr.view.", "blocked", None, {}
        emps = hr_service.list_employees(db, business_id)
        if not emps:
            return "No employees added yet. Say 'Add employee Sara 40000' to create one.", "query", None, {"route": "/hr"}
        lines = [f"• {e.full_name} ({e.job_role}) · Base {e.base_salary:.0f}" for e in emps[:15]]
        return f"{len(emps)} employee(s):\n" + "\n".join(lines), "query", None, {"route": "/hr"}

    if parsed.action_type == "attendance_summary":
        if not scope.has_permission("hr.view"):
            return "Permission denied: requires hr.view.", "blocked", None, {}
        recs = hr_service.list_attendance(db, business_id, work_date=date.today())
        if not recs:
            return "No attendance marked yet for today.", "query", None, {"route": "/hr"}
        counts: dict[str, int] = {}
        for r in recs:
            counts[r.status] = counts.get(r.status, 0) + 1
        summary_line = ", ".join(f"{k}: {v}" for k, v in counts.items())
        return f"Today's attendance ({len(recs)} marked): {summary_line}", "query", None, {"route": "/hr"}

    if parsed.action_type == "leave_summary":
        if not scope.has_permission("hr.view"):
            return "Permission denied: requires hr.view.", "blocked", None, {}
        lrs = hr_service.list_leaves(db, business_id)
        if not lrs:
            return "No leave requests found.", "query", None, {"route": "/hr"}
        lines = [f"• {l.leave_type} ({l.status}): {l.start_date} -> {l.end_date} ({l.days_count}d)" for l in lrs[:10]]
        return f"{len(lrs)} leave request(s):\n" + "\n".join(lines), "query", None, {"route": "/hr"}

    if parsed.action_type == "payroll_summary":
        if not scope.has_permission("hr.view"):
            return "Permission denied: requires hr.view.", "blocked", None, {}
        runs = hr_service.list_payroll_runs(db, business_id)
        if not runs:
            return "No payroll runs prepared yet.", "query", None, {"route": "/hr"}
        lines = [f"• {r.period_label} ({r.status}): Net {r.currency_code} {r.total_net:.2f}" for r in runs[:8]]
        return f"{len(runs)} payroll run(s):\n" + "\n".join(lines), "query", None, {"route": "/hr"}

    if parsed.action_type == "list_tasks":
        ts = task_service.list_tasks(db, business_id)
        if not ts:
            return "No tasks yet. Say 'Add task Check generator' to create one.", "query", None, {"route": "/tasks"}
        lines = [f"• [{t.status}] {t.title} ({t.priority})" for t in ts[:12]]
        return f"{len(ts)} task(s):\n" + "\n".join(lines), "query", None, {"route": "/tasks"}

    if parsed.action_type == "list_projects":
        ps = task_service.list_projects(db, business_id)
        if not ps:
            return "No projects yet. Say 'Add project Office Setup 100000' to create one.", "query", None, {"route": "/tasks"}
        lines = [f"• {p.name} ({p.status}) · Budget {p.budget:.0f}" for p in ps[:10]]
        return f"{len(ps)} project(s):\n" + "\n".join(lines), "query", None, {"route": "/tasks"}

    if parsed.action_type == "list_branches_warehouses":
        brs = list(db.scalars(select(Branch).where(Branch.business_id == business_id)).all())
        whs = list(db.scalars(select(Warehouse).where(Warehouse.business_id == business_id)).all())
        lines = [f"• Branches ({len(brs)}): " + (", ".join(b.name for b in brs) or "None")]
        lines.append(f"• Warehouses ({len(whs)}): " + (", ".join(w.name for w in whs) or "None"))
        return "\n".join(lines), "query", None, {}

    if parsed.action_type == "settings_overview":
        rows = db.scalars(select(BusinessSetting).where(BusinessSetting.business_id == business_id)).all()
        smap = {r.setting_key: r.setting_value for r in rows}
        features = [
            ("Sales & POS", smap.get("feature_sales", "true")),
            ("Inventory", smap.get("feature_inventory", "true")),
            ("CRM & Leads", smap.get("feature_crm", "true")),
            ("Finance", smap.get("feature_finance", "true")),
            ("Purchases", smap.get("feature_purchases", "true")),
            ("HR & Payroll", smap.get("feature_hr", "true")),
            ("Tasks & Projects", smap.get("feature_tasks", "true")),
            ("AI Assistant", smap.get("feature_ai_assistant", "true")),
        ]
        lines = [f"• {name}: {'ON' if str(v).lower() == 'true' else 'OFF'}" for name, v in features]
        return "Module Feature Controls (change in Profile & Settings):\n" + "\n".join(lines), "query", None, {}

    if parsed.action_type == "audit_summary":
        if not scope.has_permission("audit.view"):
            return "Permission denied: requires audit.view.", "blocked", None, {}
        evts = list(
            db.scalars(select(AuditEvent).where(AuditEvent.business_id == business_id).order_by(AuditEvent.created_at.desc()).limit(10)).all()
        )
        if not evts:
            return "No audit events recorded yet.", "query", None, {}
        return "Recent activity:\n" + "\n".join(f"• {e.action} ({e.entity_type or ''})" for e in evts), "query", None, {}

    if parsed.action_type == "low_stock":
        if not scope.has_permission("inventory.view"):
            _log_tool(
                db,
                business_id=business_id,
                user_id=scope.user.id,
                model_version=parsed.model_version,
                tool_name="inventory.low_stock",
                arguments={},
                validation_result="permission_denied",
                outcome="blocked",
            )
            return "Permission denied: requires inventory.view.", "blocked", None, {}
        low = inventory_service.list_stock_balances(db, business_id, low_stock_only=True)
        if not low:
            text = "All tracked products are above their reorder level."
        else:
            lines = [f"• {b.product_name} ({b.warehouse_name}): {b.quantity:.1f} left (reorder ≤ {b.reorder_level:.0f})" for b in low[:10]]
            text = f"{len(low)} low-stock item(s):\n" + "\n".join(lines)
        _log_tool(
            db,
            business_id=business_id,
            user_id=scope.user.id,
            model_version=parsed.model_version,
            tool_name="inventory.low_stock",
            arguments={},
            validation_result="ok",
            outcome="success",
        )
        return text, "query", None, {"route": "/inventory"}

    # Natural-language search across ALL permitted sections (products, categories, customers, suppliers, leads, employees, tasks)
    q = parsed.entities.get("query", "")
    ql = q.lower()
    parts: list[str] = []
    if scope.has_permission("inventory.view") or scope.has_permission("sales.view"):
        prods = catalogue_service.list_products(db, business_id, query=q)
        if prods:
            parts.append("Products: " + ", ".join(f"{p.name} ({p.sale_price:.2f})" for p in prods[:5]))
        cats = [c for c in catalogue_service.list_categories(db, business_id) if ql in c.name.lower()]
        if cats:
            parts.append("Categories: " + ", ".join(c.name for c in cats[:5]))
    if scope.has_permission("crm.view") or scope.has_permission("sales.view"):
        custs = catalogue_service.list_customers(db, business_id, query=q)
        if custs:
            parts.append("Customers: " + ", ".join(c.name for c in custs[:5]))
    if scope.has_permission("crm.view"):
        leads = [l for l in crm_service.list_leads(db, business_id) if ql in l.title.lower() or ql in l.contact_name.lower()]
        if leads:
            parts.append("Leads: " + ", ".join(f"{l.title} ({l.stage})" for l in leads[:5]))
    if scope.has_permission("purchase.view"):
        sups = purchase_service.list_suppliers(db, business_id, query=q)
        if sups:
            parts.append("Suppliers: " + ", ".join(s.name for s in sups[:5]))
    if scope.has_permission("hr.view"):
        emps = [e for e in hr_service.list_employees(db, business_id) if ql in e.full_name.lower()]
        if emps:
            parts.append("Employees: " + ", ".join(f"{e.full_name} ({e.job_role})" for e in emps[:5]))
    matched_tasks = [t for t in task_service.list_tasks(db, business_id) if ql in t.title.lower()]
    if matched_tasks:
        parts.append("Tasks: " + ", ".join(f"{t.title} [{t.status}]" for t in matched_tasks[:5]))

    _log_tool(
        db,
        business_id=business_id,
        user_id=scope.user.id,
        model_version=parsed.model_version,
        tool_name="search.global",
        arguments={"query": q},
        validation_result="ok",
        outcome="success",
    )
    return (
        "\n".join(parts)
        if parts
        else f"No matching records found for '{q}'. Try asking for 'Products list', 'Categories', 'Sales today', or say 'help'."
    ), "query", None, {}


def _build_expense_draft(
    db: Session,
    *,
    scope: TenantScope,
    conv: Conversation,
    parsed: ParsedIntent,
    input_confidence: Decimal,
) -> tuple[str, str, AIActionDraft | None, dict[str, Any]]:
    business_id = scope.business_id
    assert business_id is not None
    if not scope.has_permission("finance.create"):
        _log_tool(
            db,
            business_id=business_id,
            user_id=scope.user.id,
            model_version=parsed.model_version,
            tool_name="draft.create_expense",
            arguments=parsed.entities,
            validation_result="permission_denied",
            outcome="blocked",
        )
        return "Permission denied: you need finance.create to record expenses.", "blocked", None, {}

    by_code = finance_service.ensure_default_chart_of_accounts(db, business_id)
    desc = parsed.entities.get("description") or "Expense"
    low = desc.lower()
    cat_code = "5200" if any(w in low for w in ("rent", "electric", "utility", "gas", "bill")) else (
        "5300" if any(w in low for w in ("salary", "wage")) else "5100"
    )
    payload = {
        "expense_date": parsed.entities.get("expense_date") or date.today().isoformat(),
        "category_account_id": by_code[cat_code].id,
        "category_label": f"{cat_code} · {by_code[cat_code].name}",
        "paid_from_account_id": by_code["1000"].id,
        "paid_from_label": f"1000 · {by_code['1000'].name}",
        "amount": parsed.entities.get("amount"),
        "description": desc,
    }
    summary = (
        f"Expense draft: {payload['amount']} on {payload['expense_date']} "
        f"({payload['category_label']} from {payload['paid_from_label']}) — {desc}"
    )
    draft = AIActionDraft(
        business_id=business_id,
        conversation_id=conv.id,
        user_id=scope.user.id,
        intent_class="draft",
        action_type="create_expense",
        status="draft",
        payload_json=json.dumps(payload),
        summary_text=summary,
        confidence=min(parsed.confidence, input_confidence),
    )
    db.add(draft)
    db.flush()
    _log_tool(
        db,
        business_id=business_id,
        user_id=scope.user.id,
        draft_id=draft.id,
        model_version=parsed.model_version,
        tool_name="draft.create_expense",
        arguments=payload,
        validation_result="ok",
        outcome="pending",
    )
    return f"Prepared an expense draft. Review and confirm below:\n{summary}", "draft", draft, {}


def _build_sale_draft(
    db: Session,
    *,
    scope: TenantScope,
    conv: Conversation,
    parsed: ParsedIntent,
    input_confidence: Decimal,
) -> tuple[str, str, AIActionDraft | None, dict[str, Any]]:
    business_id = scope.business_id
    assert business_id is not None
    if not scope.has_permission("sales.create"):
        _log_tool(
            db,
            business_id=business_id,
            user_id=scope.user.id,
            model_version=parsed.model_version,
            tool_name="draft.create_sale_invoice",
            arguments=parsed.entities,
            validation_result="permission_denied",
            outcome="blocked",
        )
        return "Permission denied: you need sales.create to create invoices.", "blocked", None, {}

    hint = parsed.entities.get("customer_hint")
    matched_customers: list[Customer] = []
    if hint:
        matched_customers = catalogue_service.list_customers(db, business_id, query=hint)

    prods = catalogue_service.list_products(db, business_id)
    desc_low = (parsed.entities.get("description") or "").lower()
    matched_prod = next((p for p in prods if p.name.lower() in desc_low), prods[0] if prods else None)
    amt = parsed.entities.get("amount") or (str(matched_prod.sale_price) if matched_prod and matched_prod.sale_price > 0 else None)
    qty = parsed.entities.get("quantity") or "1"

    payload: dict[str, Any] = {
        "customer_id": matched_customers[0].id if len(matched_customers) == 1 else None,
        "customer_name": matched_customers[0].name if len(matched_customers) == 1 else (hint or "Walk-in"),
        "product_id": matched_prod.id if matched_prod else None,
        "product_name": matched_prod.name if matched_prod else None,
        "quantity": qty,
        "unit_price": amt,
        "payment_method": "cash",
        "paid_amount": amt or "0",
        "description": parsed.entities.get("description") or "Voice invoice",
    }

    # Ambiguous customer match (e.g. multiple "Ali" customers — §15.3 mandatory QA!)
    if len(matched_customers) > 1:
        options = [
            {"id": c.id, "label": f"{c.name}{f' ({c.phone})' if c.phone else ''}", "field": "customer_id", "value": c.id}
            for c in matched_customers[:6]
        ]
        q = f"Multiple customers matched '{hint}'. Which customer should this invoice be for?"
        draft = AIActionDraft(
            business_id=business_id,
            conversation_id=conv.id,
            user_id=scope.user.id,
            intent_class="clarify",
            action_type="create_sale_invoice",
            status="needs_clarification",
            payload_json=json.dumps(payload),
            summary_text=q,
            clarification_question=q,
            clarification_options_json=json.dumps(options),
            confidence=Decimal("0.60"),
        )
        db.add(draft)
        db.flush()
        _log_tool(
            db,
            business_id=business_id,
            user_id=scope.user.id,
            draft_id=draft.id,
            model_version=parsed.model_version,
            tool_name="draft.create_sale_invoice",
            arguments=payload,
            validation_result="clarify",
            outcome="pending",
        )
        return q, "clarify", draft, {}

    summary = (
        f"Invoice draft for {payload['customer_name']}: "
        f"{qty} × {payload['product_name'] or 'item (select product)'} · Amount {amt or 'TBD'}"
    )
    draft = AIActionDraft(
        business_id=business_id,
        conversation_id=conv.id,
        user_id=scope.user.id,
        intent_class="draft",
        action_type="create_sale_invoice",
        status="draft",
        payload_json=json.dumps(payload),
        summary_text=summary,
        confidence=min(parsed.confidence, input_confidence),
    )
    db.add(draft)
    db.flush()
    _log_tool(
        db,
        business_id=business_id,
        user_id=scope.user.id,
        draft_id=draft.id,
        model_version=parsed.model_version,
        tool_name="draft.create_sale_invoice",
        arguments=payload,
        validation_result="ok",
        outcome="pending",
    )
    return f"Prepared an invoice draft. Review and confirm below:\n{summary}", "draft", draft, {}


def _build_transfer_draft(
    db: Session,
    *,
    scope: TenantScope,
    conv: Conversation,
    parsed: ParsedIntent,
    input_confidence: Decimal,
) -> tuple[str, str, AIActionDraft | None, dict[str, Any]]:
    business_id = scope.business_id
    assert business_id is not None
    if not scope.has_permission("inventory.create"):
        return "Permission denied: requires inventory.create.", "blocked", None, {}

    warehouses = list(
        db.scalars(select(Warehouse).where(Warehouse.business_id == business_id).order_by(Warehouse.name)).all()
    )
    products = catalogue_service.list_products(db, business_id)
    from_hint = (parsed.entities.get("from_warehouse_hint") or "").lower()
    to_hint = (parsed.entities.get("to_warehouse_hint") or "").lower()

    from_wh = next((w for w in warehouses if from_hint and from_hint in w.name.lower()), warehouses[0] if warehouses else None)
    to_wh = next((w for w in warehouses if to_hint and to_hint in w.name.lower()), warehouses[1] if len(warehouses) > 1 else None)
    prod = products[0] if products else None

    payload = {
        "from_warehouse_id": from_wh.id if from_wh else None,
        "from_warehouse_name": from_wh.name if from_wh else None,
        "to_warehouse_id": to_wh.id if to_wh else None,
        "to_warehouse_name": to_wh.name if to_wh else None,
        "product_id": prod.id if prod else None,
        "product_name": prod.name if prod else None,
        "quantity": parsed.entities.get("quantity") or "1",
    }
    summary = (
        f"Transfer draft: {payload['quantity']} × {payload['product_name'] or 'product'} "
        f"from {payload['from_warehouse_name'] or '?'} → {payload['to_warehouse_name'] or '?'}"
    )
    draft = AIActionDraft(
        business_id=business_id,
        conversation_id=conv.id,
        user_id=scope.user.id,
        intent_class="draft",
        action_type="create_stock_transfer",
        status="draft",
        payload_json=json.dumps(payload),
        summary_text=summary,
        confidence=min(parsed.confidence, input_confidence),
    )
    db.add(draft)
    db.flush()
    return f"Prepared a stock transfer draft. Review and confirm below:\n{summary}", "draft", draft, {}


def _build_customer_draft(
    db: Session,
    *,
    scope: TenantScope,
    conv: Conversation,
    parsed: ParsedIntent,
    input_confidence: Decimal,
) -> tuple[str, str, AIActionDraft | None, dict[str, Any]]:
    business_id = scope.business_id
    assert business_id is not None
    if not (scope.has_permission("crm.create") or scope.has_permission("sales.create")):
        _log_tool(
            db,
            business_id=business_id,
            user_id=scope.user.id,
            model_version=parsed.model_version,
            tool_name="draft.create_customer",
            arguments=parsed.entities,
            validation_result="permission_denied",
            outcome="blocked",
        )
        return "Permission denied: requires crm.create or sales.create to add customers.", "blocked", None, {}

    name = (parsed.entities.get("name") or "").strip() or None
    phone = parsed.entities.get("phone")
    payload = {
        "name": name or "",
        "phone": phone or "",
    }
    needs_name = name is None
    summary = f"Customer draft: {name}{f' ({phone})' if phone else ''}" if name else "What is the customer's name? Reply with the name or tap Edit below."
    draft = AIActionDraft(
        business_id=business_id,
        conversation_id=conv.id,
        user_id=scope.user.id,
        intent_class="clarify" if needs_name else "draft",
        action_type="create_customer",
        status="needs_clarification" if needs_name else "draft",
        payload_json=json.dumps(payload),
        summary_text=summary,
        clarification_question=summary if needs_name else None,
        clarification_options_json="[]",
        confidence=min(parsed.confidence, input_confidence),
    )
    db.add(draft)
    db.flush()
    _log_tool(
        db,
        business_id=business_id,
        user_id=scope.user.id,
        draft_id=draft.id,
        model_version=parsed.model_version,
        tool_name="draft.create_customer",
        arguments=payload,
        validation_result="clarify" if needs_name else "ok",
        outcome="pending",
    )
    if needs_name:
        return summary, "clarify", draft, {}
    return f"Prepared a customer draft. Review and confirm below:\n{summary}", "draft", draft, {}


def _build_product_draft(
    db: Session,
    *,
    scope: TenantScope,
    conv: Conversation,
    parsed: ParsedIntent,
    input_confidence: Decimal,
) -> tuple[str, str, AIActionDraft | None, dict[str, Any]]:
    business_id = scope.business_id
    assert business_id is not None
    if not scope.has_permission("inventory.create"):
        _log_tool(
            db,
            business_id=business_id,
            user_id=scope.user.id,
            model_version=parsed.model_version,
            tool_name="draft.create_product",
            arguments=parsed.entities,
            validation_result="permission_denied",
            outcome="blocked",
        )
        return "Permission denied: requires inventory.create to add products.", "blocked", None, {}

    name = (parsed.entities.get("name") or "").strip() or None
    sale_price = str(parsed.entities.get("sale_price") or "0")
    payload = {
        "name": name or "",
        "sale_price": sale_price,
        "cost_price": "0",
    }
    needs_name = name is None
    summary = f"Product draft: {name} (Sale price: {sale_price})" if name else "What is the product name? Reply with the name or tap Edit below."
    draft = AIActionDraft(
        business_id=business_id,
        conversation_id=conv.id,
        user_id=scope.user.id,
        intent_class="clarify" if needs_name else "draft",
        action_type="create_product",
        status="needs_clarification" if needs_name else "draft",
        payload_json=json.dumps(payload),
        summary_text=summary,
        clarification_question=summary if needs_name else None,
        clarification_options_json="[]",
        confidence=min(parsed.confidence, input_confidence),
    )
    db.add(draft)
    db.flush()
    _log_tool(
        db,
        business_id=business_id,
        user_id=scope.user.id,
        draft_id=draft.id,
        model_version=parsed.model_version,
        tool_name="draft.create_product",
        arguments=payload,
        validation_result="clarify" if needs_name else "ok",
        outcome="pending",
    )
    if needs_name:
        return summary, "clarify", draft, {}
    return f"Prepared a product draft. Review and confirm below:\n{summary}", "draft", draft, {}


def _build_supplier_draft(
    db: Session,
    *,
    scope: TenantScope,
    conv: Conversation,
    parsed: ParsedIntent,
    input_confidence: Decimal,
) -> tuple[str, str, AIActionDraft | None, dict[str, Any]]:
    business_id = scope.business_id
    assert business_id is not None
    if not scope.has_permission("purchase.create"):
        return "Permission denied: requires purchase.create to add suppliers.", "blocked", None, {}
    name = (parsed.entities.get("name") or "").strip() or None
    phone = parsed.entities.get("phone")
    payload = {"name": name or "", "phone": phone or ""}
    needs_name = name is None
    summary = f"Supplier draft: {name}{f' ({phone})' if phone else ''}" if name else "What is the supplier name?"
    draft = AIActionDraft(
        business_id=business_id,
        conversation_id=conv.id,
        user_id=scope.user.id,
        intent_class="clarify" if needs_name else "draft",
        action_type="create_supplier",
        status="needs_clarification" if needs_name else "draft",
        payload_json=json.dumps(payload),
        summary_text=summary,
        clarification_question=summary if needs_name else None,
        clarification_options_json="[]",
        confidence=min(parsed.confidence, input_confidence),
    )
    db.add(draft)
    db.flush()
    return (summary if needs_name else f"Prepared supplier draft:\n{summary}"), ("clarify" if needs_name else "draft"), draft, {}


def _build_lead_draft(
    db: Session,
    *,
    scope: TenantScope,
    conv: Conversation,
    parsed: ParsedIntent,
    input_confidence: Decimal,
) -> tuple[str, str, AIActionDraft | None, dict[str, Any]]:
    business_id = scope.business_id
    assert business_id is not None
    if not scope.has_permission("crm.create"):
        return "Permission denied: requires crm.create to add leads.", "blocked", None, {}
    payload = {
        "title": parsed.entities.get("title") or "New Lead",
        "contact_name": parsed.entities.get("contact_name") or "Prospect",
        "phone": parsed.entities.get("phone") or "",
        "expected_value": parsed.entities.get("expected_value") or "0",
    }
    summary = f"Lead draft: {payload['title']} (Est. value: {payload['expected_value']})"
    draft = AIActionDraft(
        business_id=business_id,
        conversation_id=conv.id,
        user_id=scope.user.id,
        intent_class="draft",
        action_type="create_lead",
        status="draft",
        payload_json=json.dumps(payload),
        summary_text=summary,
        clarification_options_json="[]",
        confidence=min(parsed.confidence, input_confidence),
    )
    db.add(draft)
    db.flush()
    return f"Prepared CRM lead draft:\n{summary}", "draft", draft, {}


def _build_task_draft(
    db: Session,
    *,
    scope: TenantScope,
    conv: Conversation,
    parsed: ParsedIntent,
    input_confidence: Decimal,
) -> tuple[str, str, AIActionDraft | None, dict[str, Any]]:
    business_id = scope.business_id
    assert business_id is not None
    payload = {
        "title": parsed.entities.get("title") or "Follow up",
        "priority": parsed.entities.get("priority") or "medium",
    }
    summary = f"Task draft: {payload['title']} ({payload['priority']} priority)"
    draft = AIActionDraft(
        business_id=business_id,
        conversation_id=conv.id,
        user_id=scope.user.id,
        intent_class="draft",
        action_type="create_task",
        status="draft",
        payload_json=json.dumps(payload),
        summary_text=summary,
        clarification_options_json="[]",
        confidence=min(parsed.confidence, input_confidence),
    )
    db.add(draft)
    db.flush()
    return f"Prepared task draft:\n{summary}", "draft", draft, {}


def _build_category_draft(
    db: Session,
    *,
    scope: TenantScope,
    conv: Conversation,
    parsed: ParsedIntent,
    input_confidence: Decimal,
) -> tuple[str, str, AIActionDraft | None, dict[str, Any]]:
    business_id = scope.business_id
    assert business_id is not None
    if not scope.has_permission("inventory.create"):
        return "Permission denied: requires inventory.create to create categories.", "blocked", None, {}
    name = (parsed.entities.get("name") or "").strip() or None
    payload = {"name": name or ""}
    needs_name = name is None
    summary = f"Category draft: {name}" if name else "What should the category name be?"
    draft = AIActionDraft(
        business_id=business_id,
        conversation_id=conv.id,
        user_id=scope.user.id,
        intent_class="clarify" if needs_name else "draft",
        action_type="create_category",
        status="needs_clarification" if needs_name else "draft",
        payload_json=json.dumps(payload),
        summary_text=summary,
        clarification_question=summary if needs_name else None,
        clarification_options_json="[]",
        confidence=min(parsed.confidence, input_confidence),
    )
    db.add(draft)
    db.flush()
    if needs_name:
        return summary, "clarify", draft, {}
    return f"Prepared category draft. Review and confirm below:\n{summary}", "draft", draft, {}


def _build_purchase_order_draft(
    db: Session,
    *,
    scope: TenantScope,
    conv: Conversation,
    parsed: ParsedIntent,
    input_confidence: Decimal,
) -> tuple[str, str, AIActionDraft | None, dict[str, Any]]:
    business_id = scope.business_id
    assert business_id is not None
    if not scope.has_permission("purchase.create"):
        return "Permission denied: requires purchase.create to create purchase orders.", "blocked", None, {}

    suppliers = purchase_service.list_suppliers(db, business_id)
    prods = catalogue_service.list_products(db, business_id)
    hint = str(parsed.entities.get("supplier_hint") or parsed.entities.get("raw_text") or "").lower()
    matched_supplier = next((s for s in suppliers if s.name.lower() in hint), suppliers[0] if suppliers else None)
    matched_prod = next((p for p in prods if p.name.lower() in hint), prods[0] if prods else None)

    qty = str(parsed.entities.get("quantity") or "1")
    unit_cost = str(parsed.entities.get("unit_cost") or (matched_prod.cost_price if matched_prod else "0"))
    payload = {
        "supplier_id": matched_supplier.id if matched_supplier else None,
        "supplier_name": matched_supplier.name if matched_supplier else "",
        "product_id": matched_prod.id if matched_prod else None,
        "product_name": matched_prod.name if matched_prod else "",
        "quantity": qty,
        "unit_cost": unit_cost,
        "raw_text": parsed.entities.get("raw_text"),
    }
    missing = not (matched_supplier and matched_prod)
    summary = (
        f"Purchase Order draft: {matched_supplier.name if matched_supplier else '?'} — "
        f"{qty} × {matched_prod.name if matched_prod else '?'} @ {unit_cost}"
    )
    clarify_msg = (
        "Add at least one supplier and product first (or tap Edit to select supplier/product)."
        if missing
        else None
    )
    draft = AIActionDraft(
        business_id=business_id,
        conversation_id=conv.id,
        user_id=scope.user.id,
        intent_class="clarify" if missing else "draft",
        action_type="create_purchase_order",
        status="needs_clarification" if missing else "draft",
        payload_json=json.dumps(payload),
        summary_text=summary,
        clarification_question=clarify_msg,
        clarification_options_json="[]",
        confidence=min(parsed.confidence, input_confidence),
    )
    db.add(draft)
    db.flush()
    if missing:
        return f"{summary}\n{clarify_msg}", "clarify", draft, {}
    return f"Prepared purchase order draft. Review and confirm below:\n{summary}", "draft", draft, {}


def _build_employee_draft(
    db: Session,
    *,
    scope: TenantScope,
    conv: Conversation,
    parsed: ParsedIntent,
    input_confidence: Decimal,
) -> tuple[str, str, AIActionDraft | None, dict[str, Any]]:
    business_id = scope.business_id
    assert business_id is not None
    if not scope.has_permission("hr.create"):
        return "Permission denied: requires hr.create to add employees.", "blocked", None, {}
    full_name = (parsed.entities.get("full_name") or "").strip() or None
    job_role = str(parsed.entities.get("job_role") or "Staff")
    base_salary = str(parsed.entities.get("base_salary") or "0")
    payload = {
        "full_name": full_name or "",
        "job_role": job_role,
        "base_salary": base_salary,
    }
    needs_name = full_name is None
    summary = (
        f"Employee draft: {full_name} ({job_role}, salary {base_salary})"
        if full_name
        else "What is the employee's full name?"
    )
    draft = AIActionDraft(
        business_id=business_id,
        conversation_id=conv.id,
        user_id=scope.user.id,
        intent_class="clarify" if needs_name else "draft",
        action_type="create_employee",
        status="needs_clarification" if needs_name else "draft",
        payload_json=json.dumps(payload),
        summary_text=summary,
        clarification_question=summary if needs_name else None,
        clarification_options_json="[]",
        confidence=min(parsed.confidence, input_confidence),
    )
    db.add(draft)
    db.flush()
    if needs_name:
        return summary, "clarify", draft, {}
    return f"Prepared employee draft. Review and confirm below:\n{summary}", "draft", draft, {}


def _build_project_draft(
    db: Session,
    *,
    scope: TenantScope,
    conv: Conversation,
    parsed: ParsedIntent,
    input_confidence: Decimal,
) -> tuple[str, str, AIActionDraft | None, dict[str, Any]]:
    business_id = scope.business_id
    assert business_id is not None
    payload = {
        "name": (parsed.entities.get("name") or "New Project").strip(),
        "budget": str(parsed.entities.get("budget") or "0"),
    }
    summary = f"Project draft: {payload['name']} (Budget: {payload['budget']})"
    draft = AIActionDraft(
        business_id=business_id,
        conversation_id=conv.id,
        user_id=scope.user.id,
        intent_class="draft",
        action_type="create_project",
        status="draft",
        payload_json=json.dumps(payload),
        summary_text=summary,
        clarification_options_json="[]",
        confidence=min(parsed.confidence, input_confidence),
    )
    db.add(draft)
    db.flush()
    return f"Prepared project draft. Review and confirm below:\n{summary}", "draft", draft, {}


def _try_resolve_pending_clarification(
    db: Session,
    *,
    scope: TenantScope,
    conv: Conversation,
    raw_text: str,
    parsed: ParsedIntent,
) -> tuple[str, str, AIActionDraft | None, dict[str, Any]] | None:
    """Resolve an open needs_clarification draft when user answers cleanly in follow-up chat."""
    # Do not hijack explicit new commands (help, sales summary, new drafts, etc.)
    if parsed.intent_class in {"external"} or (
        parsed.intent_class == "query" and parsed.action_type != "search"
    ) or parsed.intent_class == "draft" or parsed.action_type == "help":
        return None

    pending = db.scalar(
        select(AIActionDraft)
        .where(
            AIActionDraft.conversation_id == conv.id,
            AIActionDraft.business_id == scope.business_id,
            AIActionDraft.status == "needs_clarification",
        )
        .order_by(AIActionDraft.created_at.desc())
    )
    if pending is None:
        return None

    data = json.loads(pending.payload_json or "{}")
    words = raw_text.strip().split()
    if pending.action_type in {"create_customer", "create_product", "create_supplier", "create_category"} and not data.get("name") and 1 <= len(words) <= 5:
        clean_name = raw_text.strip().title()
        data["name"] = clean_name
        pending.payload_json = json.dumps(data, default=str)
        pending.status = "draft"
        pending.intent_class = "draft"
        pending.clarification_question = None
        if pending.action_type == "create_customer":
            pending.summary_text = f"Customer draft: {clean_name}"
        elif pending.action_type == "create_supplier":
            pending.summary_text = f"Supplier draft: {clean_name}"
        elif pending.action_type == "create_category":
            pending.summary_text = f"Category draft: {clean_name}"
        else:
            pending.summary_text = f"Product draft: {clean_name} (Sale price: {data.get('sale_price', '0')})"
        db.flush()
        return f"Got it — updated draft. Review and confirm below:\n{pending.summary_text}", "draft", pending, {}
    if pending.action_type == "create_employee" and not data.get("full_name") and 1 <= len(words) <= 5:
        clean_name = raw_text.strip().title()
        data["full_name"] = clean_name
        pending.payload_json = json.dumps(data, default=str)
        pending.status = "draft"
        pending.intent_class = "draft"
        pending.clarification_question = None
        pending.summary_text = f"Employee draft: {clean_name} ({data.get('job_role', 'Staff')}, salary {data.get('base_salary', '0')})"
        db.flush()
        return f"Got it — updated draft. Review and confirm below:\n{pending.summary_text}", "draft", pending, {}

    return None


def update_draft(
    db: Session, scope: TenantScope, draft_id: str, payload: AIDraftUpdateRequest
) -> AIActionDraft:
    draft = db.scalar(
        select(AIActionDraft).where(
            AIActionDraft.id == draft_id,
            AIActionDraft.business_id == scope.business_id,
        )
    )
    if draft is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Draft not found")
    if draft.status in {"confirmed", "cancelled", "blocked"}:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Draft is already {draft.status}")

    data = json.loads(draft.payload_json or "{}")
    data.update(payload.payload_updates)
    if payload.action_type:
        draft.action_type = payload.action_type
        if draft.action_type == "create_expense" and "expense_date" not in data:
            by_code = finance_service.ensure_default_chart_of_accounts(db, scope.business_id)
            data.setdefault("expense_date", date.today().isoformat())
            data.setdefault("category_account_id", by_code["5100"].id)
            data.setdefault("paid_from_account_id", by_code["1000"].id)
            data.setdefault("description", data.get("raw_text") or "Voice expense")
        elif draft.action_type == "create_sale_invoice":
            data.setdefault("unit_price", data.get("amount"))
            data.setdefault("quantity", "1")
            data.setdefault("payment_method", "cash")
            data.setdefault("paid_amount", data.get("amount") or "0")

    if "customer_id" in payload.payload_updates and payload.payload_updates["customer_id"]:
        cust = db.scalar(
            select(Customer).where(
                Customer.id == payload.payload_updates["customer_id"],
                Customer.business_id == scope.business_id,
            )
        )
        if cust:
            data["customer_name"] = cust.name

    draft.payload_json = json.dumps(data, default=str)
    if draft.action_type == "create_supplier":
        sname = str(data.get("name") or "").strip()
        phone = str(data.get("phone") or "").strip()
        if sname:
            draft.status = "draft"
            draft.intent_class = "draft"
            draft.clarification_question = None
            draft.summary_text = f"Supplier draft: {sname}{f' ({phone})' if phone else ''}"
    elif draft.action_type == "create_customer":
        cname = str(data.get("name") or "").strip()
        phone = str(data.get("phone") or "").strip()
        if cname:
            draft.status = "draft"
            draft.intent_class = "draft"
            draft.clarification_question = None
            draft.summary_text = f"Customer draft: {cname}{f' ({phone})' if phone else ''}"
    elif draft.action_type == "create_product":
        pname = str(data.get("name") or "").strip()
        sprice = str(data.get("sale_price") or "0").strip()
        if pname:
            draft.status = "draft"
            draft.intent_class = "draft"
            draft.clarification_question = None
            draft.summary_text = f"Product draft: {pname} (Sale price: {sprice})"
    elif draft.action_type == "create_category":
        cname = str(data.get("name") or "").strip()
        if cname:
            draft.status = "draft"
            draft.intent_class = "draft"
            draft.clarification_question = None
            draft.summary_text = f"Category draft: {cname}"
    elif draft.action_type == "create_employee":
        ename = str(data.get("full_name") or "").strip()
        if ename:
            draft.status = "draft"
            draft.intent_class = "draft"
            draft.clarification_question = None
            draft.summary_text = f"Employee draft: {ename} ({data.get('job_role') or 'Staff'}, salary {data.get('base_salary') or '0'})"
    elif draft.action_type == "create_project":
        pname = str(data.get("name") or "").strip()
        if pname:
            draft.status = "draft"
            draft.intent_class = "draft"
            draft.clarification_question = None
            draft.summary_text = f"Project draft: {pname} (Budget: {data.get('budget') or '0'})"
    elif draft.action_type == "create_purchase_order":
        if data.get("supplier_id") and data.get("product_id"):
            draft.status = "draft"
            draft.intent_class = "draft"
            draft.clarification_question = None
        draft.summary_text = (
            f"Purchase Order draft: {data.get('supplier_name') or data.get('supplier_id') or '?'} — "
            f"{data.get('quantity') or '1'} × {data.get('product_name') or data.get('product_id') or '?'}"
        )
    elif draft.action_type == "create_expense":
        if draft.status == "needs_clarification":
            draft.status = "draft"
            draft.intent_class = "draft"
            draft.clarification_question = None
        draft.summary_text = (
            f"Expense draft: {data.get('amount') or '?'} on {data.get('expense_date') or date.today().isoformat()} "
            f"— {data.get('description') or 'Expense'}"
        )
    elif draft.action_type == "create_sale_invoice":
        if draft.status == "needs_clarification":
            draft.status = "draft"
            draft.intent_class = "draft"
            draft.clarification_question = None
        draft.summary_text = (
            f"Invoice draft for {data.get('customer_name') or 'Walk-in'}: "
            f"{data.get('quantity') or '1'} × {data.get('product_name') or 'item'} · Amount {data.get('unit_price') or data.get('amount') or 'TBD'}"
        )
    elif draft.status == "needs_clarification" and draft.action_type != "clarify":
        draft.status = "draft"
        draft.intent_class = "draft"
        draft.clarification_question = None
        draft.summary_text = f"Updated {draft.action_type} draft — ready to confirm"
    db.commit()
    db.refresh(draft)
    return draft


def confirm_draft(db: Session, scope: TenantScope, draft_id: str) -> AIActionDraft:
    business_id = scope.business_id
    assert business_id is not None

    draft = db.scalar(
        select(AIActionDraft).where(
            AIActionDraft.id == draft_id,
            AIActionDraft.business_id == business_id,
        )
    )
    if draft is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Draft not found")
    if draft.status == "confirmed":
        return draft
    if draft.status == "needs_clarification":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Clarification is required before confirming")
    if draft.status in {"cancelled", "blocked"}:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Cannot confirm a {draft.status} draft")

    data = json.loads(draft.payload_json or "{}")

    if draft.action_type == "create_supplier":
        scope.require_permission("purchase.create")
        name = str(data.get("name") or "").strip()
        if not name:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Supplier name is required")
        sup = purchase_service.create_supplier(
            db,
            business_id,
            scope.user.id,
            SupplierCreate(name=name, phone=str(data.get("phone") or "").strip() or None),
        )
        draft.result_entity_type = "supplier"
        draft.result_entity_id = sup.id

    elif draft.action_type == "create_lead":
        scope.require_permission("crm.create")
        ld = crm_service.create_lead(
            db,
            business_id,
            scope.user.id,
            LeadCreate(
                title=str(data.get("title") or "New Lead"),
                contact_name=str(data.get("contact_name") or "Prospect"),
                phone=str(data.get("phone") or "").strip() or None,
                expected_value=Decimal(str(data.get("expected_value") or "0")),
            ),
        )
        draft.result_entity_type = "lead"
        draft.result_entity_id = ld.id

    elif draft.action_type == "create_task":
        t = task_service.create_task(
            db,
            business_id,
            scope.user.id,
            TaskCreate(title=str(data.get("title") or "Task"), priority=str(data.get("priority") or "medium")),
        )
        draft.result_entity_type = "task"
        draft.result_entity_id = t.id

    elif draft.action_type == "create_category":
        scope.require_permission("inventory.create")
        name = str(data.get("name") or "").strip()
        if not name:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Category name is required")
        cat = catalogue_service.create_category(db, business_id, CategoryCreate(name=name))
        draft.result_entity_type = "category"
        draft.result_entity_id = cat.id

    elif draft.action_type == "create_purchase_order":
        scope.require_permission("purchase.create")
        supplier_id = data.get("supplier_id")
        product_id = data.get("product_id")
        if not (supplier_id and product_id):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Supplier and product are required for a Purchase Order")
        po = purchase_service.create_purchase_order(
            db,
            business_id,
            scope.user.id,
            PurchaseOrderCreate(
                supplier_id=str(supplier_id),
                notes=str(data.get("raw_text") or "Created via AI assistant"),
                lines=[
                    PurchaseOrderLineCreate(
                        product_id=str(product_id),
                        quantity_ordered=Decimal(str(data.get("quantity") or "1")),
                        unit_cost=Decimal(str(data.get("unit_cost") or "0")),
                    )
                ],
            ),
        )
        draft.result_entity_type = "purchase_order"
        draft.result_entity_id = po.id

    elif draft.action_type == "create_employee":
        scope.require_permission("hr.create")
        full_name = str(data.get("full_name") or "").strip()
        if not full_name:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Employee full name is required")
        emp = hr_service.create_employee(
            db,
            business_id,
            scope.user.id,
            EmployeeCreate(
                full_name=full_name,
                job_role=str(data.get("job_role") or "Staff"),
                base_salary=Decimal(str(data.get("base_salary") or "0")),
            ),
        )
        draft.result_entity_type = "employee"
        draft.result_entity_id = emp.id

    elif draft.action_type == "create_project":
        proj = task_service.create_project(
            db,
            business_id,
            scope.user.id,
            ProjectCreate(
                name=str(data.get("name") or "New Project"),
                budget=Decimal(str(data.get("budget") or "0")),
            ),
        )
        draft.result_entity_type = "project"
        draft.result_entity_id = proj.id

    elif draft.action_type == "create_customer":
        if not (scope.has_permission("crm.create") or scope.has_permission("sales.create")):
            scope.require_permission("crm.create")
        name = str(data.get("name") or "").strip()
        if not name:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Customer name is required")
        cust = catalogue_service.create_customer(
            db,
            business_id,
            scope.user.id,
            CustomerCreate(
                name=name,
                phone=str(data.get("phone") or "").strip() or None,
                email=str(data.get("email") or "").strip() or None,
                notes="Created via AI assistant",
            ),
        )
        draft.result_entity_type = "customer"
        draft.result_entity_id = cust.id

    elif draft.action_type == "create_product":
        scope.require_permission("inventory.create")
        name = str(data.get("name") or "").strip()
        if not name:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Product name is required")
        prod = catalogue_service.create_product(
            db,
            business_id,
            scope.user.id,
            ProductCreate(
                name=name,
                sale_price=Decimal(str(data.get("sale_price") or "0")),
                cost_price=Decimal(str(data.get("cost_price") or "0")),
                sku=str(data.get("sku") or "").strip() or None,
                description="Created via AI assistant",
            ),
        )
        draft.result_entity_type = "product"
        draft.result_entity_id = prod.id

    elif draft.action_type == "create_expense":
        scope.require_permission("finance.create")
        if not data.get("amount"):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Expense amount is required")
        exp = finance_service.create_expense(
            db,
            business_id,
            scope.user.id,
            ExpenseCreate(
                expense_date=date.fromisoformat(str(data["expense_date"])),
                category_account_id=str(data["category_account_id"]),
                paid_from_account_id=str(data["paid_from_account_id"]),
                amount=Decimal(str(data["amount"])),
                vendor_name=data.get("vendor_name"),
                description=str(data.get("description") or "AI expense"),
            ),
        )
        draft.result_entity_type = "expense"
        draft.result_entity_id = exp.id

    elif draft.action_type == "create_sale_invoice":
        scope.require_permission("sales.create")
        prod_id = data.get("product_id")
        if not prod_id:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Please select a product before confirming invoice")
        qty = Decimal(str(data.get("quantity") or "1"))
        unit_price = Decimal(str(data["unit_price"])) if data.get("unit_price") else None
        paid_amt = Decimal(str(data.get("paid_amount") or "0"))
        method = str(data.get("payment_method") or "cash")
        payments = [InitialPaymentCreate(method=method, amount=paid_amt)] if paid_amt > 0 and method != "credit" else []
        inv = sales_service.create_invoice(
            db,
            business_id=business_id,
            actor_user_id=scope.user.id,
            payload=SalesInvoiceCreate(
                customer_id=data.get("customer_id"),
                invoice_type="invoice",
                notes=data.get("description"),
                lines=[SalesInvoiceLineCreate(product_id=str(prod_id), quantity=qty, unit_price=unit_price)],
                payments=payments,
            ),
            can_override_negative=scope.has_permission("inventory.approve"),
        )
        draft.result_entity_type = "sales_invoice"
        draft.result_entity_id = inv.id

    elif draft.action_type == "create_stock_transfer":
        scope.require_permission("inventory.create")
        if not (data.get("from_warehouse_id") and data.get("to_warehouse_id") and data.get("product_id")):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Source warehouse, destination warehouse, and product are required")
        tr = inventory_service.create_transfer(
            db,
            business_id,
            scope.user.id,
            StockTransferCreate(
                from_warehouse_id=str(data["from_warehouse_id"]),
                to_warehouse_id=str(data["to_warehouse_id"]),
                lines=[StockTransferLineCreate(product_id=str(data["product_id"]), quantity=Decimal(str(data.get("quantity") or "1")))],
                notes="Created via AI assistant",
            ),
        )
        draft.result_entity_type = "stock_transfer"
        draft.result_entity_id = tr.id
    else:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Unsupported action type: {draft.action_type}")

    draft.status = "confirmed"
    draft.confirmed_by = scope.user.id
    draft.confirmed_at = datetime.now(timezone.utc)
    _log_tool(
        db,
        business_id=business_id,
        user_id=scope.user.id,
        draft_id=draft.id,
        model_version="confirmed",
        tool_name=f"commit.{draft.action_type}",
        arguments=data,
        validation_result="ok",
        outcome="success",
        result={"entity_type": draft.result_entity_type, "entity_id": draft.result_entity_id},
    )
    write_audit(
        db,
        action=f"ai.confirm.{draft.action_type}",
        business_id=business_id,
        actor_user_id=scope.user.id,
        entity_type=draft.result_entity_type,
        entity_id=draft.result_entity_id,
        after={"draft_id": draft.id},
        commit=False,
    )
    db.commit()
    db.refresh(draft)
    return draft


def cancel_draft(db: Session, scope: TenantScope, draft_id: str) -> AIActionDraft:
    draft = db.scalar(
        select(AIActionDraft).where(
            AIActionDraft.id == draft_id,
            AIActionDraft.business_id == scope.business_id,
        )
    )
    if draft is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Draft not found")
    if draft.status == "confirmed":
        raise HTTPException(status.HTTP_409_CONFLICT, "Confirmed draft cannot be cancelled")
    draft.status = "cancelled"
    db.commit()
    db.refresh(draft)
    return draft
