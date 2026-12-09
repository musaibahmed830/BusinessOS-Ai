/// Typed models for Phase 4 — AI Voice Assistant, Drafts & Clarifications (SRS §5).
library;

class AIConversation {
  final String id;
  final String title;
  final String language;
  final bool retainAudio;
  final String createdAt;
  final String updatedAt;

  const AIConversation({
    required this.id,
    required this.title,
    required this.language,
    required this.retainAudio,
    required this.createdAt,
    required this.updatedAt,
  });

  factory AIConversation.fromJson(Map<String, dynamic> j) => AIConversation(
        id: j['id'] as String,
        title: j['title'] as String,
        language: j['language'] as String? ?? 'en',
        retainAudio: j['retain_audio'] as bool? ?? false,
        createdAt: j['created_at'].toString(),
        updatedAt: j['updated_at'].toString(),
      );
}

class ClarificationOption {
  final String id;
  final String label;
  final String field;
  final dynamic value;

  const ClarificationOption({
    required this.id,
    required this.label,
    required this.field,
    required this.value,
  });

  factory ClarificationOption.fromJson(Map<String, dynamic> j) => ClarificationOption(
        id: j['id'] as String,
        label: j['label'] as String,
        field: j['field'] as String,
        value: j['value'],
      );
}

class AIActionDraft {
  final String id;
  final String conversationId;
  final String intentClass;
  final String actionType;
  final String status; // draft | needs_clarification | confirmed | cancelled | blocked
  final Map<String, dynamic> payload;
  final String summaryText;
  final String? clarificationQuestion;
  final List<ClarificationOption> clarificationOptions;
  final double confidence;
  final bool requiresConfirmation;
  final String? resultEntityType;
  final String? resultEntityId;

  const AIActionDraft({
    required this.id,
    required this.conversationId,
    required this.intentClass,
    required this.actionType,
    required this.status,
    required this.payload,
    required this.summaryText,
    this.clarificationQuestion,
    this.clarificationOptions = const [],
    required this.confidence,
    required this.requiresConfirmation,
    this.resultEntityType,
    this.resultEntityId,
  });

  factory AIActionDraft.fromJson(Map<String, dynamic> j) => AIActionDraft(
        id: j['id'] as String,
        conversationId: j['conversation_id'] as String,
        intentClass: j['intent_class'] as String,
        actionType: j['action_type'] as String,
        status: j['status'] as String,
        payload: Map<String, dynamic>.from(j['payload'] as Map? ?? const {}),
        summaryText: j['summary_text'] as String,
        clarificationQuestion: j['clarification_question'] as String?,
        clarificationOptions: ((j['clarification_options'] as List?) ?? const [])
            .map((e) => ClarificationOption.fromJson(Map<String, dynamic>.from(e as Map)))
            .toList(),
        confidence: double.tryParse(j['confidence'].toString()) ?? 0.9,
        requiresConfirmation: j['requires_confirmation'] as bool? ?? true,
        resultEntityType: j['result_entity_type'] as String?,
        resultEntityId: j['result_entity_id'] as String?,
      );
}

class AIMessage {
  final String id;
  final String role; // user | assistant
  final String content;
  final String? intentClass;
  final AIActionDraft? draft;
  final Map<String, dynamic> metadata;
  final String createdAt;

  const AIMessage({
    required this.id,
    required this.role,
    required this.content,
    this.intentClass,
    this.draft,
    this.metadata = const {},
    required this.createdAt,
  });

  AIMessage copyWith({AIActionDraft? draft, String? content}) => AIMessage(
        id: id,
        role: role,
        content: content ?? this.content,
        intentClass: intentClass,
        draft: draft ?? this.draft,
        metadata: metadata,
        createdAt: createdAt,
      );

  factory AIMessage.fromJson(Map<String, dynamic> j) => AIMessage(
        id: j['id'] as String,
        role: j['role'] as String,
        content: j['content'] as String,
        intentClass: j['intent_class'] as String?,
        draft: j['draft'] != null
            ? AIActionDraft.fromJson(Map<String, dynamic>.from(j['draft'] as Map))
            : null,
        metadata: Map<String, dynamic>.from(j['metadata'] as Map? ?? const {}),
        createdAt: j['created_at'].toString(),
      );
}

class AICommandResult {
  final String conversationId;
  final AIMessage userMessage;
  final AIMessage assistantMessage;

  const AICommandResult({
    required this.conversationId,
    required this.userMessage,
    required this.assistantMessage,
  });

  factory AICommandResult.fromJson(Map<String, dynamic> j) => AICommandResult(
        conversationId: j['conversation_id'] as String,
        userMessage: AIMessage.fromJson(Map<String, dynamic>.from(j['user_message'] as Map)),
        assistantMessage: AIMessage.fromJson(Map<String, dynamic>.from(j['assistant_message'] as Map)),
      );
}
