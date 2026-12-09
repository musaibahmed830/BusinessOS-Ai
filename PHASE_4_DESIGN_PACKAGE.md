# BusinessOS AI — Phase 4 Design Package (AI Voice MVP)

**Product:** BusinessOS AI — Universal AI Business Manager (Android & iOS mobile only)
**SRS:** v1.0, 06 December 2026 (§5, §13 UC-04/UC-09, §15.2, §15.3, §16, Appendix A)
**Phase:** Phase 4 — AI voice MVP
**Exit criterion (SRS §16):** Voice commands create drafts reliably; unsafe/ambiguous requests are blocked or clarified.

---

## 1. Requirements Summary

- **Controlled Interaction Model (§5.1):** Distinguish `read/query`, `draft/create`, `commit/approve`, `external`, and `ambiguous`. Show a readable confirmation card before consequential actions.
- **Voice Workflow (§5.2):** Microphone capture → STT transcript → editable transcript → intent/entity parsing → validation & permission check → focused clarification (if ambiguous) → structured confirmation card → idempotent commit returning a durable record ID → optional TTS readback.
- **Language Support (§5.3):** English, Urdu, and Roman Urdu mixed business terms (`aaj`, `kal`, `hazar`, `lakh`, `k`, `kharcha`, `farokht`, `parchi`, `bhejo`, `baqi`, `munafa`); privacy toggle `retain_audio` (disabled by default); ambiguous dates (`15/06`) and amounts flagged for confirmation.
- **AI Safety & Reliability (§5.4, §15.3):**
  - AI never writes directly to DB tables via raw SQL; all commits execute validated Phase 2/3 domain services.
  - Strict schemas, `Idempotency-Key` on confirm/commit, full `Conversation` / `Transcript` / `Message` / `AIActionDraft` / `ToolExecution` + `AuditEvent` logging.
  - Replaceable provider adapters (`STTProvider`, `IntentParserProvider`, `TTSProvider`).
  - Ambiguous entities (e.g. two customers named "Ali") trigger clarification; unauthorized queries are blocked by RBAC; disabled integrations (WhatsApp/SMS) report unconfigured and never claim delivery.

---

## 2. Implementation Plan

| # | Layer | Task | Complexity |
|---|---|---|---|
| P4-B1 | Backend | Models (`Conversation`, `Transcript`, `Message`, `AIActionDraft`, `ToolExecution`) + Alembic migration | M |
| P4-B2 | Backend | Replaceable AI provider adapters (`STTProvider`, `IntentParserProvider`, `TTSProvider`) with Urdu/Roman Urdu/English parser + optional Ollama hook | L |
| P4-B3 | Backend | Safe AI orchestration service (query, draft, clarify, edit draft, idempotent confirm → domain services, audit & tool logs) | XL |
| P4-B4 | Backend | `/v1/ai/*` API routes + RBAC checks + comprehensive Phase 4 pytest suite (ambiguous Ali, permission block, idempotency, Urdu/Roman Urdu parsing) | L |
| P4-M1 | Mobile | Android native `MethodChannel` for `SpeechRecognizer` + `TextToSpeech` (+ `RECORD_AUDIO` permission & safe fallback) | M |
| P4-M2 | Mobile | `AiRepository`, `phase4_models.dart`, and full `AiAssistantScreen` (mic button, editable transcript, chat timeline, confirmation cards, clarification picker, TTS toggle) + widget tests | XL |

---

## 3. API Contracts (`/v1/ai`, `X-Business-ID` required)

- `GET /v1/ai/conversations` — list recent conversations for the active business/user
- `GET /v1/ai/conversations/{id}/messages` — messages + attached drafts
- `POST /v1/ai/transcribe` — optional server STT upload adapter (`multipart/form-data` or base64; returns `503` if server STT binary is unconfigured)
- `POST /v1/ai/command` — submit `{ text, conversation_id?, transcript_id?, language? }`, logs `Transcript` + `Message` + `ToolExecution`, returns assistant response + optional `AIActionDraft`
- `PATCH /v1/ai/drafts/{id}` — edit draft fields or supply clarification choice
- `POST /v1/ai/drafts/{id}/confirm` (`Idempotency-Key`) — execute validated domain service and return durable record ID
- `POST /v1/ai/drafts/{id}/cancel` — cancel draft
- `GET /v1/ai/tool-executions` — audit view of AI tool calls (requires `audit.view` or `ai` owner)
