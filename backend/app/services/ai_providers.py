"""Replaceable AI provider adapters — STT, Intelligent Multi-Section Intent Parser, TTS (SRS §5.3, §8.2)."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
import json
import re
from typing import Any

import httpx

from app.core.config import get_settings

settings = get_settings()


@dataclass
class TranscriptResult:
    text: str
    language: str
    confidence: Decimal
    provider: str


@dataclass
class ParsedIntent:
    intent_class: str  # query | draft | external | clarify | chat
    action_type: str
    entities: dict[str, Any] = field(default_factory=dict)
    ambiguous_fields: list[str] = field(default_factory=list)
    confidence: Decimal = Decimal("0.92")
    model_version: str = "rule-ur-en-v2"


class STTProvider(ABC):
    @abstractmethod
    def transcribe(self, audio_bytes: bytes, filename: str, language_hint: str = "en") -> TranscriptResult:
        """Convert audio bytes into a transcript."""


class LocalWhisperSTTProvider(STTProvider):
    """Optional faster-whisper adapter when installed; otherwise reports unavailable."""

    def transcribe(self, audio_bytes: bytes, filename: str, language_hint: str = "en") -> TranscriptResult:
        if settings.stt_provider != "faster_whisper":
            raise RuntimeError(
                "Server STT is not configured (STT_PROVIDER=none). Use on-device microphone STT or configure faster-whisper."
            )
        try:
            from faster_whisper import WhisperModel  # type: ignore
        except ImportError as exc:
            raise RuntimeError("faster-whisper package is not installed on server") from exc

        import tempfile

        model = WhisperModel("base", device="cpu", compute_type="int8")
        with tempfile.NamedTemporaryFile(suffix=f"_{filename}") as tmp:
            tmp.write(audio_bytes)
            tmp.flush()
            segments, info = model.transcribe(tmp.name, language=None if language_hint == "roman_ur" else language_hint)
            text = " ".join(seg.text.strip() for seg in segments).strip()
            prob = Decimal(str(round(getattr(info, "language_probability", 0.9), 4)))
            return TranscriptResult(
                text=text,
                language=getattr(info, "language", language_hint) or language_hint,
                confidence=prob,
                provider="faster-whisper-base",
            )


class IntentParserProvider(ABC):
    @abstractmethod
    def parse(self, text: str, language: str = "en") -> ParsedIntent:
        """Parse natural language command into a structured intent."""


class TTSProvider(ABC):
    @abstractmethod
    def synthesize(self, text: str, language: str = "en") -> bytes | None:
        """Optional server TTS synthesis (mobile uses native OS TTS by default)."""


class NoopTTSProvider(TTSProvider):
    def synthesize(self, text: str, language: str = "en") -> bytes | None:
        return None


# ---------------------------------------------------------------------------
# Roman Urdu / Urdu / English deterministic parser across ALL app sections
# ---------------------------------------------------------------------------

_CREATE_VERBS = (
    "add", "create", "new", "make", "open", "prepare", "record", "log", "save", "register",
    "hire", "bana", "banao", "kro", "karo", "kr", "kar", "daal", "dal", "likh", "شامل", "بنا",
)

_TARGET_STOP_WORDS = {
    "for", "of", "amount", "rs", "pkr", "ki", "ka", "ke", "ko", "invoice", "sale",
    "add", "kro", "karo", "kr", "kar", "bana", "banao", "do", "de", "daal", "dal",
    "name", "naam", "nam", "named", "with", "new", "ik", "ek", "a", "an", "the",
    "customer", "product", "item", "supplier", "vendor", "category", "lead", "task",
    "project", "employee", "staff", "please", "pls", "se", "from", "to", "po", "order",
}

_SEARCH_NOISE_WORDS = {
    "show", "me", "all", "list", "find", "search", "check", "what", "is", "are", "the",
    "of", "for", "a", "an", "my", "our", "in", "on", "tell", "about", "dikhao", "batao",
    "kon", "kaun", "kitne", "kitni", "kya", "hai", "hain", "ki", "ka", "ke", "ko",
    "mere", "meri", "mera", "price", "rate", "detail", "details", "dhundo", "please",
}


def _extract_amount(text: str) -> Decimal | None:
    low = text.lower()
    m_lakh = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:lakh|lac|لاکھ)\b", low)
    if m_lakh:
        val = Decimal(m_lakh.group(1).replace(",", ""))
        return (val * Decimal("100000")).quantize(Decimal("0.01"))

    m_hazar = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:hazar|hazaar|k|ہزار)\b", low)
    if m_hazar:
        val = Decimal(m_hazar.group(1).replace(",", ""))
        return (val * Decimal("1000")).quantize(Decimal("0.01"))

    cleaned = re.sub(r"\+?\d[\d\s-]{8,16}\d", " ", low)
    cleaned = re.sub(r"\b\d{1,2}[/-]\d{1,2}(?:[/-]\d{2,4})?\b", " ", cleaned)
    nums = re.findall(r"\b\d[\d,]*(?:\.\d+)?\b", cleaned)
    if not nums:
        return None
    parsed = [Decimal(n.replace(",", "")) for n in nums]
    return max(parsed)


def _extract_quantity(text: str) -> Decimal | None:
    low = text.lower()
    m = re.search(
        r"\b(\d+(?:\.\d+)?)\s*(?:bags?|pcs?|pieces?|units?|boxes?|cartons?|ctn|kg|litres?|l|bori|packets?|bottles?|packs?|عدد|بوری)\b",
        low,
    )
    if m:
        return Decimal(m.group(1))
    return None


def _extract_date(text: str) -> tuple[date, bool]:
    low = text.lower()
    today = date.today()
    m_slash = re.search(r"\b(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?\b", low)
    if m_slash and m_slash.group(3) is None:
        return today, True
    if any(w in low for w in ("kal", "yesterday", "گزشتہ", "کل")):
        return today - timedelta(days=1), False
    return today, False


def _extract_phone(text: str) -> str | None:
    m = re.search(r"(\+?\d[\d\s-]{8,16}\d)", text)
    if not m:
        return None
    digits = re.sub(r"[\s-]+", "", m.group(1))
    return digits if 9 <= len(digits) <= 15 else None


def _extract_target_name(text: str) -> str | None:
    m = re.search(r"\b([A-Za-z][A-Za-z0-9_-]{1,30})\s+ko\b", text, re.IGNORECASE)
    if m:
        candidate = m.group(1).strip()
        if candidate.lower() not in _TARGET_STOP_WORDS | {"kal", "aaj", "mujhe", "is", "us"}:
            return candidate
    m2 = re.search(r"\b(?:customer|to|for|supplier|vendor)\s+([A-Za-z][A-Za-z0-9 _-]{1,40})", text, re.IGNORECASE)
    if m2:
        words = m2.group(1).strip().split()
        kept = [w for w in words[:2] if w.lower() not in _TARGET_STOP_WORDS]
        if kept:
            return " ".join(kept)
    return None


def _extract_named_entity(text: str, entity_kind: str) -> str | None:
    cleaned = re.sub(r"\+?\d[\d\s-]{8,16}\d", " ", text)
    cleaned = re.sub(r"\b\d+(?:[.,]\d+)?\s*(?:lakh|lac|hazar|hazaar|k|rs|pkr|rupay|rupees)\b", " ", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\b\d[\d,]*(?:\.\d+)?\b", " ", cleaned)

    m_ka = re.search(
        r"\b([A-Za-z][A-Za-z0-9_-]{1,30}(?:\s+[A-Za-z][A-Za-z0-9_-]{1,20})?)\s+(?:name|naam|nam)\s+(?:ka|ki|ke|wala)\b",
        cleaned,
        re.IGNORECASE,
    )
    if m_ka:
        tokens = [t for t in m_ka.group(1).split() if t.lower() not in _TARGET_STOP_WORDS]
        if tokens:
            return " ".join(tokens).title()

    m_named = re.search(
        r"\b(?:with\s+)?(?:name|naam|nam|named)\s*(?:is|:)?\s+([A-Za-z][A-Za-z0-9 _-]{1,40})",
        cleaned,
        re.IGNORECASE,
    )
    if m_named:
        tokens = []
        for t in m_named.group(1).split():
            if t.lower() in _TARGET_STOP_WORDS:
                continue
            tokens.append(t)
            if len(tokens) >= 3:
                break
        if tokens:
            return " ".join(tokens).title()

    extra_strip = {
        "client", "grahak", "cheez", "samaan", "catalogue", "catalog", "inventory",
        "stock", "save", "register", "hire", "prepare", "record", "mein", "me", "se",
        "pe", "par", "price", "rate", "cost", "sale", "salary", "budget", "role",
        "rs", "pkr", "rupay", "rupees", "with", "of", "the", "create", "make", "open",
        "purchase", "order", "categories", "worker", "member",
        entity_kind,
    }
    words = re.findall(r"[A-Za-z0-9_-]+", cleaned)
    kept = [w for w in words if w.lower() not in _TARGET_STOP_WORDS and w.lower() not in extra_strip]
    if kept:
        return " ".join(kept[:4]).title()
    return None


def _clean_search_terms(text: str) -> str:
    words = re.findall(r"[A-Za-z0-9_-]+", text)
    kept = [w for w in words if w.lower() not in _SEARCH_NOISE_WORDS]
    return " ".join(kept).strip() or text.strip()


def _has_any(low: str, phrases: tuple[str, ...]) -> bool:
    for p in phrases:
        if re.search(rf"(?<![a-z0-9]){re.escape(p)}(?![a-z0-9])", low):
            return True
    return False


class RuleBasedIntentParser(IntentParserProvider):
    """Comprehensive English/Urdu/Roman-Urdu parser covering all app categories & sections."""

    def parse(self, text: str, language: str = "en") -> ParsedIntent:
        low = text.lower().strip()
        amount = _extract_amount(text)
        qty = _extract_quantity(text)
        parsed_date, date_ambiguous = _extract_date(text)
        date_range = "month" if any(w in low for w in ("month", "mahine", "mahina", "مہینے")) else (
            "week" if any(w in low for w in ("week", "hafta", "ہفتے")) else "today"
        )
        is_create = _has_any(low, _CREATE_VERBS)

        # 0. Greetings & capability guide
        if re.fullmatch(
            r"(?:hi|hello|hey|aoa|salam|assalam(?:\s*o\s*alaikum)?|help|start|kya haal(?: hai)?|how are you)[!.?\s]*",
            low,
        ) or any(w in low for w in ("what can you do", "kya kar sakte", "kya kr skte", "commands", "madad", "capabilities")):
            return ParsedIntent(intent_class="chat", action_type="help", entities={"raw_text": text}, confidence=Decimal("0.98"))

        # 1. External action (WhatsApp / SMS reminder) -> policy blocked
        if any(w in low for w in ("whatsapp", "sms", "reminder bhejo", "send reminder", "message bhejo")):
            return ParsedIntent(
                intent_class="external",
                action_type="send_reminder",
                entities={"target_name": _extract_target_name(text), "raw_text": text},
            )

        # 2. Executive Business Briefing / Dashboard overview
        if any(
            w in low
            for w in (
                "briefing", "overview", "aaj ka summary", "summary suna", "daily summary",
                "business kaisa", "how is my business", "how is business", "aaj ka hisab", "dashboard",
            )
        ):
            return ParsedIntent(intent_class="query", action_type="business_briefing", entities={"range": date_range})

        # 3. Create drafts first when creation intent is clear
        if _has_any(low, ("category", "categories")) and is_create:
            name = _extract_named_entity(text, "category")
            return ParsedIntent(
                intent_class="draft" if name else "clarify",
                action_type="create_category",
                entities={"name": name, "raw_text": text},
                ambiguous_fields=[] if name else ["category_name"],
                confidence=Decimal("0.92") if name else Decimal("0.75"),
            )

        if _has_any(low, ("customer", "client", "grahak", "گاہک")) and is_create and not _has_any(low, ("invoice", "sale", "bill")):
            name = _extract_named_entity(text, "customer")
            phone = _extract_phone(text)
            return ParsedIntent(
                intent_class="draft" if name else "clarify",
                action_type="create_customer",
                entities={"name": name, "phone": phone, "raw_text": text},
                ambiguous_fields=[] if name else ["customer_name"],
                confidence=Decimal("0.92") if name else Decimal("0.75"),
            )

        if _has_any(low, ("product", "item", "cheez", "samaan", "مصنوعات")) and is_create and not _has_any(low, ("invoice", "sale", "order", "po")):
            name = _extract_named_entity(text, "product")
            return ParsedIntent(
                intent_class="draft" if name else "clarify",
                action_type="create_product",
                entities={
                    "name": name,
                    "sale_price": str(amount) if amount is not None else "0",
                    "raw_text": text,
                },
                ambiguous_fields=[] if name else ["product_name"],
                confidence=Decimal("0.92") if name else Decimal("0.75"),
            )

        if _has_any(low, ("supplier", "vendor")) and is_create and not _has_any(low, ("order", "po", "bill")):
            name = _extract_named_entity(text, "supplier")
            phone = _extract_phone(text)
            return ParsedIntent(
                intent_class="draft" if name else "clarify",
                action_type="create_supplier",
                entities={"name": name, "phone": phone, "raw_text": text},
                ambiguous_fields=[] if name else ["supplier_name"],
                confidence=Decimal("0.92") if name else Decimal("0.75"),
            )

        if _has_any(low, ("purchase order", "po")) and is_create:
            return ParsedIntent(
                intent_class="draft",
                action_type="create_purchase_order",
                entities={
                    "supplier_hint": _extract_target_name(text),
                    "quantity": str(qty or Decimal("1")),
                    "unit_cost": str(amount) if amount is not None else None,
                    "raw_text": text,
                },
                confidence=Decimal("0.88"),
            )

        if _has_any(low, ("lead", "enquiry", "inquiry", "opportunity")) and is_create:
            name = _extract_named_entity(text, "lead")
            phone = _extract_phone(text)
            return ParsedIntent(
                intent_class="draft",
                action_type="create_lead",
                entities={
                    "title": name or "New Lead",
                    "contact_name": name or "Prospect",
                    "phone": phone,
                    "expected_value": str(amount) if amount is not None else "0",
                    "raw_text": text,
                },
                confidence=Decimal("0.88") if name else Decimal("0.72"),
            )

        if _has_any(low, ("employee", "staff", "worker")) and is_create:
            name = _extract_named_entity(text, "employee")
            return ParsedIntent(
                intent_class="draft" if name else "clarify",
                action_type="create_employee",
                entities={
                    "full_name": name,
                    "job_role": "Staff",
                    "base_salary": str(amount) if amount is not None else "0",
                    "raw_text": text,
                },
                ambiguous_fields=[] if name else ["employee_name"],
                confidence=Decimal("0.90") if name else Decimal("0.75"),
            )

        if _has_any(low, ("project",)) and is_create:
            name = _extract_named_entity(text, "project")
            return ParsedIntent(
                intent_class="draft",
                action_type="create_project",
                entities={
                    "name": name or "New Project",
                    "budget": str(amount) if amount is not None else "0",
                    "raw_text": text,
                },
                confidence=Decimal("0.88") if name else Decimal("0.75"),
            )

        if _has_any(low, ("task", "todo", "kaam", "remind me")) and is_create:
            title = _extract_named_entity(text, "task")
            return ParsedIntent(
                intent_class="draft",
                action_type="create_task",
                entities={"title": title or text.strip(), "priority": "medium", "raw_text": text},
                confidence=Decimal("0.90") if title else Decimal("0.75"),
            )

        if any(w in low for w in ("transfer", "bhejo", "shift", "move stock", "منتقل")):
            m_wh = re.search(
                r"([A-Za-z0-9 _-]+?)\s+(?:se|from)\s+.*?\s+(?:to|->)?\s*([A-Za-z0-9 _-]+?)\s*(?:bhejo|transfer|shift|$)",
                text,
                re.IGNORECASE,
            )
            entities: dict[str, Any] = {"quantity": str(qty or Decimal("1")), "raw_text": text}
            if m_wh:
                entities["from_warehouse_hint"] = m_wh.group(1).strip()
                entities["to_warehouse_hint"] = m_wh.group(2).strip()
            return ParsedIntent(
                intent_class="draft",
                action_type="create_stock_transfer",
                entities=entities,
                ambiguous_fields=["date"] if date_ambiguous else [],
            )

        # Expense draft vs expense query
        if any(w in low for w in ("expense", "expenses", "kharcha", "kharch", "kharche", "petrol", "rent", "خرچہ")):
            if amount is None and not is_create and any(
                q in low for q in ("show", "list", "total", "kitna", "kitne", "dikhao", "batao", "all", "today", "aaj", "month")
            ):
                return ParsedIntent(intent_class="query", action_type="list_expenses", entities={"range": date_range})
            ambiguous: list[str] = []
            if amount is None:
                ambiguous.append("amount")
            if date_ambiguous:
                ambiguous.append("date")
            return ParsedIntent(
                intent_class="draft" if not ambiguous else "clarify",
                action_type="create_expense",
                entities={
                    "amount": str(amount) if amount is not None else None,
                    "expense_date": parsed_date.isoformat(),
                    "description": text.strip(),
                },
                ambiguous_fields=ambiguous,
            )

        # Sales Invoice draft vs Invoice/Sales queries
        if any(w in low for w in ("invoice", "invoices", "parchi", "sale", "sales", "farokht", "bikri", "فروخت")):
            if amount is None and not is_create:
                if any(w in low for w in ("list", "recent", "dikhao", "show", "bills", "all")):
                    return ParsedIntent(intent_class="query", action_type="list_invoices", entities={})
                return ParsedIntent(intent_class="query", action_type="sales_summary", entities={"range": date_range})
            if amount is not None or is_create:
                ambiguous = []
                if amount is None:
                    ambiguous.append("amount")
                if date_ambiguous:
                    ambiguous.append("date")
                return ParsedIntent(
                    intent_class="draft" if not ambiguous else "clarify",
                    action_type="create_sale_invoice",
                    entities={
                        "customer_hint": _extract_target_name(text),
                        "amount": str(amount) if amount is not None else None,
                        "quantity": str(qty or Decimal("1")),
                        "description": text.strip(),
                    },
                    ambiguous_fields=ambiguous,
                )

        # 4. Read/Query intents covering EVERY app section & category
        if any(w in low for w in ("balance sheet", "assets", "liabilities", "trial balance", "equity")):
            return ParsedIntent(intent_class="query", action_type="balance_sheet_summary", entities={})

        if any(w in low for w in ("cash flow", "cash balance", "bank balance", "cash in hand", "mere paas", "paise kitne")):
            return ParsedIntent(intent_class="query", action_type="cash_bank_summary", entities={})

        if any(w in low for w in ("profit", "munafa", "p&l", "loss", "نفع", "منافع")):
            return ParsedIntent(intent_class="query", action_type="profit_summary", entities={"range": date_range})

        if any(w in low for w in ("payable", "payables", "supplier bill", "supplier bills", "dena hai", "dene hain", "supplier balance")):
            return ParsedIntent(intent_class="query", action_type="payables_summary", entities={})

        if any(w in low for w in ("overdue", "baqi", "udhaar", "receivable", "receivables", "lena hai", "owes me", "باقی")):
            return ParsedIntent(intent_class="query", action_type="overdue_receivables", entities={})

        if any(w in low for w in ("pending approval", "approvals", "approval", "manzoori")):
            return ParsedIntent(intent_class="query", action_type="pending_approvals", entities={})

        if _has_any(low, ("category", "categories")):
            return ParsedIntent(intent_class="query", action_type="list_categories", entities={})

        if any(w in low for w in ("low stock", "kam stock")):
            return ParsedIntent(intent_class="query", action_type="low_stock", entities={})

        if _has_any(low, ("stock", "inventory", "اسٹاک")):
            return ParsedIntent(intent_class="query", action_type="stock_overview", entities={})

        if _has_any(low, ("product", "products", "catalogue", "catalog", "items")):
            return ParsedIntent(intent_class="query", action_type="list_products", entities={})

        if _has_any(low, ("purchase order", "purchase orders", "po", "pos", "purchases")):
            return ParsedIntent(intent_class="query", action_type="list_purchase_orders", entities={})

        if _has_any(low, ("supplier", "suppliers", "vendor", "vendors")):
            return ParsedIntent(intent_class="query", action_type="list_suppliers", entities={})

        if _has_any(low, ("lead", "leads", "pipeline", "enquiries", "inquiries")):
            return ParsedIntent(intent_class="query", action_type="list_leads", entities={})

        if _has_any(low, ("customer", "customers", "client", "clients")):
            return ParsedIntent(intent_class="query", action_type="list_customers", entities={})

        if _has_any(low, ("attendance", "present", "absent", "hazri")):
            return ParsedIntent(intent_class="query", action_type="attendance_summary", entities={})

        if _has_any(low, ("leave", "leaves", "chutti")):
            return ParsedIntent(intent_class="query", action_type="leave_summary", entities={})

        if _has_any(low, ("payroll", "salary", "salaries", "tankhwa")):
            return ParsedIntent(intent_class="query", action_type="payroll_summary", entities={})

        if _has_any(low, ("employee", "employees", "staff", "hr", "workers")):
            return ParsedIntent(intent_class="query", action_type="list_employees", entities={})

        if _has_any(low, ("project", "projects")):
            return ParsedIntent(intent_class="query", action_type="list_projects", entities={})

        if _has_any(low, ("task", "tasks", "todo")):
            return ParsedIntent(intent_class="query", action_type="list_tasks", entities={})

        if _has_any(low, ("branch", "branches", "warehouse", "warehouses", "godown")):
            return ParsedIntent(intent_class="query", action_type="list_branches_warehouses", entities={})

        if _has_any(low, ("setting", "settings", "feature", "features", "modules")):
            return ParsedIntent(intent_class="query", action_type="settings_overview", entities={})

        if _has_any(low, ("activity", "audit", "history", "logs")):
            return ParsedIntent(intent_class="query", action_type="audit_summary", entities={})

        # 5. Ambiguous entry with a numeric amount -> must clarify Sale Invoice vs Expense
        if amount is not None:
            return ParsedIntent(
                intent_class="clarify",
                action_type="clarify",
                entities={
                    "target_name": _extract_target_name(text),
                    "amount": str(amount),
                    "raw_text": text,
                },
                ambiguous_fields=["transaction_type"],
                confidence=Decimal("0.45"),
            )

        # 6. Smart entity search across ALL sections (strips noise words first!)
        cleaned_q = _clean_search_terms(text)
        if cleaned_q and len(cleaned_q.split()) <= 3:
            return ParsedIntent(
                intent_class="query",
                action_type="search",
                entities={"query": cleaned_q, "raw_text": text},
                confidence=Decimal("0.75"),
            )

        return ParsedIntent(
            intent_class="chat",
            action_type="unrecognized",
            entities={"raw_text": text},
            confidence=Decimal("0.55"),
        )


class OllamaIntentParser(IntentParserProvider):
    """Optional self-hosted Ollama intent parser with strict fallback to RuleBasedIntentParser."""

    def __init__(self) -> None:
        self._fallback = RuleBasedIntentParser()

    def parse(self, text: str, language: str = "en") -> ParsedIntent:
        if settings.ai_provider != "ollama":
            return self._fallback.parse(text, language)
        prompt = (
            "Classify this business command into JSON with keys "
            "intent_class (query|draft|external|clarify|chat), action_type, entities. "
            f"Command ({language}): {text}"
        )
        try:
            resp = httpx.post(
                f"{settings.ollama_base_url}/api/generate",
                json={"model": settings.ollama_model, "prompt": prompt, "format": "json", "stream": False},
                timeout=8.0,
            )
            if resp.status_code == 200:
                data = json.loads(resp.json().get("response", "{}"))
                if data.get("intent_class") in {"query", "draft", "external", "clarify", "chat"} and data.get("action_type"):
                    return ParsedIntent(
                        intent_class=data["intent_class"],
                        action_type=data["action_type"],
                        entities=data.get("entities") or {},
                        model_version=f"ollama:{settings.ollama_model}",
                    )
        except Exception:
            pass
        return self._fallback.parse(text, language)


def get_stt_provider() -> STTProvider:
    return LocalWhisperSTTProvider()


def get_intent_parser() -> IntentParserProvider:
    return OllamaIntentParser() if settings.ai_provider == "ollama" else RuleBasedIntentParser()
