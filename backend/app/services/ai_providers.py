"""Replaceable AI provider adapters — STT, Intent Parser, TTS (SRS §5.3, §8.2)."""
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
    intent_class: str  # query | draft | external | clarify
    action_type: str  # sales_summary | profit_summary | overdue_receivables | low_stock | search | create_expense | create_sale_invoice | create_stock_transfer | send_reminder | clarify
    entities: dict[str, Any] = field(default_factory=dict)
    ambiguous_fields: list[str] = field(default_factory=list)
    confidence: Decimal = Decimal("0.92")
    model_version: str = "rule-ur-en-v1"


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
# Roman Urdu / Urdu / English deterministic parser (Appendix A + §5.3)
# ---------------------------------------------------------------------------

def _extract_amount(text: str) -> Decimal | None:
    low = text.lower()
    # "1.5 lakh" / "2 lac"
    m_lakh = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:lakh|lac|لاکھ)\b", low)
    if m_lakh:
        val = Decimal(m_lakh.group(1).replace(",", ""))
        return (val * Decimal("100000")).quantize(Decimal("0.01"))

    # "5 hazar" / "5k"
    m_hazar = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:hazar|hazaar|k|ہزار)\b", low)
    if m_hazar:
        val = Decimal(m_hazar.group(1).replace(",", ""))
        return (val * Decimal("1000")).quantize(Decimal("0.01"))

    # Standalone number (ignore small dates like 15/06)
    cleaned = re.sub(r"\b\d{1,2}[/-]\d{1,2}(?:[/-]\d{2,4})?\b", " ", low)
    nums = re.findall(r"\b\d[\d,]*(?:\.\d+)?\b", cleaned)
    if not nums:
        return None
    # Prefer the largest number when quantity + price are both present
    parsed = [Decimal(n.replace(",", "")) for n in nums]
    return max(parsed)


def _extract_quantity(text: str) -> Decimal | None:
    low = text.lower()
    m = re.search(
        r"\b(\d+(?:\.\d+)?)\s*(?:bags?|pcs?|pieces?|units?|boxes?|cartons?|ctn|kg|litres?|l|bori|packets?|عدد|بوری)\b",
        low,
    )
    if m:
        return Decimal(m.group(1))
    return None


def _extract_date(text: str) -> tuple[date, bool]:
    low = text.lower()
    today = date.today()
    # Explicit slash date e.g. 15/06 is ambiguous (DD/MM vs MM/DD, §5.3)
    m_slash = re.search(r"\b(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?\b", low)
    if m_slash and m_slash.group(3) is None:
        return today, True
    if any(w in low for w in ("kal", "yesterday", "گزشتہ", "کل")):
        return today - timedelta(days=1), False
    return today, False


_TARGET_STOP_WORDS = {
    "for", "of", "amount", "rs", "pkr", "ki", "ka", "ke", "ko", "invoice", "sale",
    "add", "kro", "karo", "kr", "kar", "bana", "banao", "do", "de", "daal", "dal",
    "name", "naam", "nam", "named", "with", "new", "ik", "ek", "a", "an", "the",
    "customer", "product", "item", "please", "pls",
}


def _extract_phone(text: str) -> str | None:
    m = re.search(r"(\+?\d[\d\s-]{8,16}\d)", text)
    if not m:
        return None
    digits = re.sub(r"[\s-]+", "", m.group(1))
    return digits if 9 <= len(digits) <= 15 else None


def _extract_target_name(text: str) -> str | None:
    # Patterns like "Ali ko ...", "for Ali", "customer Ali"
    m = re.search(r"\b([A-Za-z][A-Za-z0-9_-]{1,30})\s+ko\b", text, re.IGNORECASE)
    if m:
        candidate = m.group(1).strip()
        if candidate.lower() not in _TARGET_STOP_WORDS | {"kal", "aaj", "mujhe", "is", "us"}:
            return candidate
    m2 = re.search(r"\b(?:customer|to|for)\s+([A-Za-z][A-Za-z0-9 _-]{1,40})", text, re.IGNORECASE)
    if m2:
        words = m2.group(1).strip().split()
        kept = [w for w in words[:2] if w.lower() not in _TARGET_STOP_WORDS]
        if kept:
            return " ".join(kept)
    return None


def _extract_named_entity(text: str, entity_kind: str) -> str | None:
    """Extract customer/product name from English or Roman Urdu phrasing."""
    # Remove phone & price chunks first so they don't pollute names
    cleaned = re.sub(r"\+?\d[\d\s-]{8,16}\d", " ", text)
    cleaned = re.sub(r"\b\d+(?:[.,]\d+)?\s*(?:lakh|lac|hazar|hazaar|k|rs|pkr|rupay|rupees)\b", " ", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\b\d[\d,]*(?:\.\d+)?\b", " ", cleaned)

    # Pattern 1: "... ali name ka" / "... musaib nam ka"
    m_ka = re.search(
        r"\b([A-Za-z][A-Za-z0-9_-]{1,30}(?:\s+[A-Za-z][A-Za-z0-9_-]{1,20})?)\s+(?:name|naam|nam)\s+(?:ka|ki|ke|wala)\b",
        cleaned,
        re.IGNORECASE,
    )
    if m_ka:
        tokens = [t for t in m_ka.group(1).split() if t.lower() not in _TARGET_STOP_WORDS]
        if tokens:
            return " ".join(tokens).title()

    # Pattern 2: "with name shampoo" / "named Ali Khan" / "name: Ali"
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

    # Pattern 3: Strip known command keywords/filler and see if entity name remains
    extra_strip = {
        "client", "grahak", "cheez", "samaan", "catalogue", "catalog", "inventory",
        "stock", "save", "register", "mein", "me", "se", "pe", "par", "price", "rate",
        "cost", "sale", "rs", "pkr", "rupay", "rupees", "with", "of", "the",
        entity_kind,
    }
    words = re.findall(r"[A-Za-z0-9_-]+", cleaned)
    kept = [w for w in words if w.lower() not in _TARGET_STOP_WORDS and w.lower() not in extra_strip]
    if kept:
        return " ".join(kept[:4]).title()
    return None


class RuleBasedIntentParser(IntentParserProvider):
    """Deterministic English/Urdu/Roman-Urdu parser covering all SRS §5 & Appendix A flows."""

    def parse(self, text: str, language: str = "en") -> ParsedIntent:
        low = text.lower().strip()
        amount = _extract_amount(text)
        qty = _extract_quantity(text)
        parsed_date, date_ambiguous = _extract_date(text)
        date_range = "month" if any(w in low for w in ("month", "mahine", "mahina", "مہینے")) else (
            "week" if any(w in low for w in ("week", "hafta", "ہفتے")) else "today"
        )

        # 0. Conversational greetings & help ("hi", "salam", "help", "what can you do")
        if re.fullmatch(
            r"(?:hi|hello|hey|aoa|salam|assalam(?:\s*o\s*alaikum)?|help|start|kya haal(?: hai)?|how are you)[!.?\s]*",
            low,
        ) or any(w in low for w in ("what can you do", "kya kar sakte", "kya kr skte", "commands", "madad")):
            return ParsedIntent(
                intent_class="chat",
                action_type="help",
                entities={"raw_text": text},
                confidence=Decimal("0.98"),
            )

        # 1. External action (WhatsApp / SMS reminder) -> must check consent & integration
        if any(w in low for w in ("whatsapp", "sms", "reminder bhejo", "send reminder", "message bhejo")):
            return ParsedIntent(
                intent_class="external",
                action_type="send_reminder",
                entities={"target_name": _extract_target_name(text), "raw_text": text},
            )

        # 2. Read/query: Supplier payables vs Overdue receivables
        if any(w in low for w in ("payable", "payables", "supplier balance", "dena hai", "dene hain")):
            return ParsedIntent(
                intent_class="query",
                action_type="payables_summary",
                entities={},
            )

        if any(w in low for w in ("pending approval", "approvals", "approval", "manzoori")):
            return ParsedIntent(
                intent_class="query",
                action_type="pending_approvals",
                entities={},
            )

        if any(w in low for w in ("overdue", "baqi", "udhaar", "receivable", "lena hai", "باقی")):
            return ParsedIntent(
                intent_class="query",
                action_type="overdue_receivables",
                entities={},
            )

        # 3. Read/query: Profit / P&L
        if any(w in low for w in ("profit", "munafa", "p&l", "loss", "نفع", "منافع")):
            return ParsedIntent(
                intent_class="query",
                action_type="profit_summary",
                entities={"range": date_range},
            )

        # 4. Read/query: Low stock / inventory check
        if any(w in low for w in ("low stock", "kam stock", "stock check", "inventory", "اسٹاک")) and not any(
            w in low for w in ("transfer", "bhejo", "shift", "move")
        ):
            return ParsedIntent(
                intent_class="query",
                action_type="low_stock",
                entities={},
            )

        # 5. Read/query: Sales summary / daily briefing
        if any(
            w in low
            for w in (
                "kitni sale",
                "total sale",
                "today's sale",
                "sales summary",
                "summary suna",
                "aaj ka summary",
                "daily summary",
                "فروخت",
                "خلاصہ",
            )
        ):
            return ParsedIntent(
                intent_class="query",
                action_type="sales_summary",
                entities={"range": date_range},
            )

        # 5b. Draft: Create Customer ("ik customer add kro ali name ka", "add a customer")
        create_verbs = ("add", "create", "new", "bana", "banao", "kro", "karo", "kr", "daal", "save", "register", "شامل", "بنا")
        if any(w in low for w in ("customer", "client", "grahak", "گاہک")) and any(v in low for v in create_verbs):
            name = _extract_named_entity(text, "customer")
            phone = _extract_phone(text)
            ambiguous = [] if name else ["customer_name"]
            return ParsedIntent(
                intent_class="draft" if name else "clarify",
                action_type="create_customer",
                entities={"name": name, "phone": phone, "raw_text": text},
                ambiguous_fields=ambiguous,
                confidence=Decimal("0.92") if name else Decimal("0.75"),
            )

        # 5c. Draft: Create Product ("product add kr do shampoo", "add product with name shampoo")
        if any(w in low for w in ("product", "item", "cheez", "samaan", "مصنوعات")) and any(v in low for v in create_verbs):
            name = _extract_named_entity(text, "product")
            ambiguous = [] if name else ["product_name"]
            return ParsedIntent(
                intent_class="draft" if name else "clarify",
                action_type="create_product",
                entities={
                    "name": name,
                    "sale_price": str(amount) if amount is not None else "0",
                    "raw_text": text,
                },
                ambiguous_fields=ambiguous,
                confidence=Decimal("0.92") if name else Decimal("0.75"),
            )

        # 5d. Draft: Create Supplier ("supplier add kro Al-Noor naam ka", "add supplier Metro")
        if any(w in low for w in ("supplier", "vendor", "spplier")) and any(v in low for v in create_verbs):
            name = _extract_named_entity(text, "supplier")
            phone = _extract_phone(text)
            ambiguous = [] if name else ["supplier_name"]
            return ParsedIntent(
                intent_class="draft" if name else "clarify",
                action_type="create_supplier",
                entities={"name": name, "phone": phone, "raw_text": text},
                ambiguous_fields=ambiguous,
                confidence=Decimal("0.92") if name else Decimal("0.75"),
            )

        # 5e. Draft: Create CRM Lead ("lead add kro Bilal Mart 50000", "add lead ...")
        if any(w in low for w in ("lead", "enquiry", "inquiry", "opportunity")) and any(v in low for v in create_verbs):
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
                confidence=Decimal("0.88") if name else Decimal("0.70"),
            )

        # 5f. Draft: Create Task ("task add kro check generator", "add task follow up")
        if any(w in low for w in ("task", "todo", "kaam")) and any(v in low for v in create_verbs):
            title = _extract_named_entity(text, "task")
            return ParsedIntent(
                intent_class="draft",
                action_type="create_task",
                entities={"title": title or text.strip(), "priority": "medium", "raw_text": text},
                confidence=Decimal("0.90") if title else Decimal("0.75"),
            )

        # 6. Draft: Stock transfer ("Warehouse A se 20 bags Warehouse B bhejo")
        if any(w in low for w in ("transfer", "bhejo", "shift", "move stock", "منتقل")):
            m_wh = re.search(
                r"([A-Za-z0-9 _-]+?)\s+(?:se|from)\s+.*?\s+(?:to|->)?\s*([A-Za-z0-9 _-]+?)\s*(?:bhejo|transfer|shift|$)",
                text,
                re.IGNORECASE,
            )
            entities: dict[str, Any] = {
                "quantity": str(qty or Decimal("1")),
                "raw_text": text,
            }
            if m_wh:
                entities["from_warehouse_hint"] = m_wh.group(1).strip()
                entities["to_warehouse_hint"] = m_wh.group(2).strip()
            return ParsedIntent(
                intent_class="draft",
                action_type="create_stock_transfer",
                entities=entities,
                ambiguous_fields=["date"] if date_ambiguous else [],
            )

        # 7. Draft: Expense ("Kal 3,500 rupay ka petrol expense add karo")
        if any(w in low for w in ("expense", "kharcha", "kharch", "bill", "petrol", "rent", "خرچہ", "بل")):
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

        # 8. Draft: Sale / Invoice ("Ali ko 12,000 ki invoice bana do")
        if any(w in low for w in ("invoice", "parchi", "sale", "farokht", "bikri", "بل بنا", "انوائس")):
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

        # 9. Ambiguous generic command with an amount ("Ali ko 5 hazar add kar do") -> MUST clarify, never guess!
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

        # 10. Explicit search vs conversational fallback
        search_triggers = ("search", "find", "dhundo", "check", "price", "show", "list", "batao")
        words_count = len(low.split())
        if any(w in low for w in search_triggers) or words_count <= 2:
            cleaned_q = re.sub(r"\b(?:search|find|dhundo|check|show|list|price of)\b", "", text, flags=re.IGNORECASE).strip()
            return ParsedIntent(
                intent_class="query",
                action_type="search",
                entities={"query": cleaned_q or text.strip()},
                confidence=Decimal("0.70"),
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
            "intent_class (query|draft|external|clarify|chat), "
            "action_type (sales_summary|profit_summary|overdue_receivables|low_stock|search|"
            "create_customer|create_product|create_expense|create_sale_invoice|create_stock_transfer|"
            "send_reminder|clarify|help), entities. "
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
