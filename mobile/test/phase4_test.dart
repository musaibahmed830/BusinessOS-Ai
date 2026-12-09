/// Phase 4 widget tests — AI Voice Assistant, Editable Transcript, Clarification & Confirm.
library;

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:businessos_ai/core/network/api_client.dart';
import 'package:businessos_ai/core/providers/providers.dart';
import 'package:businessos_ai/core/theme/app_theme.dart';
import 'package:businessos_ai/features/home/presentation/ai_assistant_screen.dart';

import 'helpers.dart';

class _Phase4FakeApiClient extends ApiClient {
  _Phase4FakeApiClient() : super(tokenStore: FakeTokenStore());

  String? lastIdempotencyKey;
  Map<String, dynamic>? lastPatchBody;

  @override
  Future<T> get<T>(String path, T Function(dynamic) parse) async {
    return parse(const <dynamic>[]);
  }

  @override
  Future<T> post<T>(
    String path,
    Map<String, dynamic> body,
    T Function(dynamic) parse, {
    Map<String, String>? headers,
  }) async {
    if (path == '/ai/command') {
      final text = body['text'] as String;
      return parse({
        'conversation_id': 'conv-1',
        'user_message': {
          'id': 'm-user-1',
          'role': 'user',
          'content': text,
          'created_at': '2026-12-08T12:00:00Z',
        },
        'assistant_message': {
          'id': 'm-asst-1',
          'role': 'assistant',
          'content': 'Should I prepare a Sale Invoice or an Expense for Ali of 5000.00?',
          'intent_class': 'clarify',
          'draft': {
            'id': 'draft-1',
            'conversation_id': 'conv-1',
            'intent_class': 'clarify',
            'action_type': 'clarify',
            'status': 'needs_clarification',
            'payload': {'target_name': 'Ali', 'amount': '5000.00'},
            'summary_text': 'Should I prepare a Sale Invoice or an Expense for Ali of 5000.00?',
            'clarification_question': 'Should I prepare a Sale Invoice or an Expense for Ali of 5000.00?',
            'clarification_options': [
              {'id': 'opt-sale', 'label': 'Sale Invoice', 'field': 'action_type', 'value': 'create_sale_invoice'},
              {'id': 'opt-exp', 'label': 'Expense', 'field': 'action_type', 'value': 'create_expense'},
            ],
            'confidence': '0.45',
            'requires_confirmation': true,
            'created_at': '2026-12-08T12:00:00Z',
          },
          'metadata': <String, dynamic>{},
          'created_at': '2026-12-08T12:00:00Z',
        },
      });
    }

    if (path == '/ai/drafts/draft-1/confirm') {
      lastIdempotencyKey = headers?['Idempotency-Key'];
      return parse({
        'id': 'draft-1',
        'conversation_id': 'conv-1',
        'intent_class': 'draft',
        'action_type': 'create_expense',
        'status': 'confirmed',
        'payload': {'amount': '5000.00', 'description': 'Ali expense'},
        'summary_text': 'Expense posted',
        'clarification_options': const <dynamic>[],
        'confidence': '0.92',
        'requires_confirmation': true,
        'result_entity_type': 'expense',
        'result_entity_id': 'exp-99',
        'created_at': '2026-12-08T12:00:00Z',
      });
    }

    throw StateError('Unexpected POST $path');
  }

  @override
  Future<T> patch<T>(
    String path,
    Map<String, dynamic> body,
    T Function(dynamic) parse,
  ) async {
    lastPatchBody = body;
    return parse({
      'id': 'draft-1',
      'conversation_id': 'conv-1',
      'intent_class': 'draft',
      'action_type': body['action_type'] ?? 'create_expense',
      'status': 'draft',
      'payload': {'amount': '5000.00', 'description': 'Ali ko 5 hazar add kar do'},
      'summary_text': 'Updated create_expense draft — ready to confirm',
      'clarification_options': const <dynamic>[],
      'confidence': '0.90',
      'requires_confirmation': true,
      'created_at': '2026-12-08T12:00:00Z',
    });
  }
}

void main() {
  testWidgets('AiAssistantScreen handles quick prompt, clarification, and idempotent confirm', (tester) async {
    final fakeApi = _Phase4FakeApiClient();
    final container = ProviderContainer(
      overrides: [
        tokenStoreProvider.overrideWithValue(FakeTokenStore()),
        apiClientProvider.overrideWithValue(fakeApi),
      ],
    );
    addTearDown(container.dispose);

    await tester.pumpWidget(
      UncontrolledProviderScope(
        container: container,
        child: MaterialApp(theme: AppTheme.light(), home: const AiAssistantScreen()),
      ),
    );
    await tester.pumpAndSettle();

    // Quick prompt populates editable transcript
    await tester.drag(find.byType(ListView), const Offset(0, -150));
    await tester.pumpAndSettle();
    final promptFinder = find.text('Ali ko 5 hazar add kar do');
    await tester.tap(promptFinder);
    await tester.pumpAndSettle();
    final field = tester.widget<TextField>(find.byKey(const Key('ai_transcript_field')));
    expect(field.controller!.text, 'Ali ko 5 hazar add kar do');

    // Send command -> clarification options appear
    await tester.tap(find.byKey(const Key('ai_send_button')));
    await tester.pumpAndSettle();
    expect(find.text('Needs Clarification'), findsOneWidget);
    expect(find.text('Expense'), findsOneWidget);

    // Choose Expense -> draft becomes ready to confirm
    await tester.ensureVisible(find.text('Expense'));
    await tester.tap(find.text('Expense'));
    await tester.pumpAndSettle();
    expect(fakeApi.lastPatchBody?['action_type'], 'create_expense');
    expect(find.text('Pending Confirmation'), findsOneWidget);

    // Confirm & Post -> sends Idempotency-Key & shows Confirmed
    await tester.ensureVisible(find.byKey(const Key('confirm_draft_draft-1')));
    await tester.tap(find.byKey(const Key('confirm_draft_draft-1')));
    await tester.pumpAndSettle();
    expect(fakeApi.lastIdempotencyKey, isNotNull);
    expect(find.text('Confirmed'), findsOneWidget);
    expect(find.text('View Created Record'), findsOneWidget);
  });
}
