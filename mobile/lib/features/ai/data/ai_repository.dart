/// AI Voice Assistant repository — Phase 4 (SRS §5, §10.1).
library;

import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/network/api_client.dart';
import '../../../core/network/phase4_models.dart';
import '../../../core/providers/providers.dart';

final aiRepositoryProvider = Provider<AiRepository>(
  (ref) => AiRepository(ref.watch(apiClientProvider)),
);

class AiRepository {
  AiRepository(this._api);

  final ApiClient _api;

  Future<List<AIConversation>> listConversations() => _api.get(
        '/ai/conversations',
        (d) => (d as List).map((e) => AIConversation.fromJson(Map<String, dynamic>.from(e as Map))).toList(),
      );

  Future<List<AIMessage>> getMessages(String conversationId) => _api.get(
        '/ai/conversations/$conversationId/messages',
        (d) => (d as List).map((e) => AIMessage.fromJson(Map<String, dynamic>.from(e as Map))).toList(),
      );

  Future<AICommandResult> sendCommand({
    required String text,
    String? rawTranscript,
    String? conversationId,
    String language = 'en',
    double confidence = 1.0,
    String sttProvider = 'text',
    bool retainAudio = false,
  }) =>
      _api.post(
        '/ai/command',
        {
          'text': text,
          if (rawTranscript != null) 'raw_transcript': rawTranscript,
          if (conversationId != null) 'conversation_id': conversationId,
          'language': language,
          'confidence': confidence,
          'stt_provider': sttProvider,
          'retain_audio': retainAudio,
        },
        (d) => AICommandResult.fromJson(Map<String, dynamic>.from(d as Map)),
      );

  Future<AIActionDraft> updateDraft(
    String draftId, {
    required Map<String, dynamic> payloadUpdates,
    String? actionType,
  }) =>
      _api.patch(
        '/ai/drafts/$draftId',
        {
          'payload_updates': payloadUpdates,
          if (actionType != null) 'action_type': actionType,
        },
        (d) => AIActionDraft.fromJson(Map<String, dynamic>.from(d as Map)),
      );

  Future<AIActionDraft> confirmDraft(String draftId, {required String idempotencyKey}) => _api.post(
        '/ai/drafts/$draftId/confirm',
        const {},
        (d) => AIActionDraft.fromJson(Map<String, dynamic>.from(d as Map)),
        headers: {'Idempotency-Key': idempotencyKey},
      );

  Future<AIActionDraft> cancelDraft(String draftId) => _api.post(
        '/ai/drafts/$draftId/cancel',
        const {},
        (d) => AIActionDraft.fromJson(Map<String, dynamic>.from(d as Map)),
      );

  Future<void> flagMessage(String messageId, {String reason = 'user_flagged'}) => _api.post(
        '/ai/messages/$messageId/flag',
        {'reason': reason},
        (d) => d,
      );
}
