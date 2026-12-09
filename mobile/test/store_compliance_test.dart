/// Widget tests for App Store & Google Play compliance screens & flows.
library;

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:businessos_ai/core/network/api_client.dart';
import 'package:businessos_ai/core/providers/providers.dart';
import 'package:businessos_ai/core/theme/app_theme.dart';
import 'package:businessos_ai/features/auth/presentation/welcome_screen.dart';
import 'package:businessos_ai/features/home/presentation/profile_screen.dart';
import 'package:businessos_ai/features/legal/presentation/legal_screen.dart';

import 'helpers.dart';

class _ComplianceFakeApiClient extends ApiClient {
  _ComplianceFakeApiClient() : super(tokenStore: FakeTokenStore());

  bool deletedCalled = false;

  @override
  Future<T> get<T>(String path, T Function(dynamic) parse) async {
    if (path == '/me/businesses') {
      return parse([
        {
          'business': {
            'id': 'biz-1',
            'name': 'Compliance Co',
            'country': 'PK',
            'currency_code': 'PKR',
            'timezone': 'Asia/Karachi',
            'language': 'en',
          },
          'role_key': 'owner',
          'branch_ids': <String>[],
          'permissions': ['settings.manage'],
        }
      ]);
    }
    if (path == '/businesses/biz-1/settings') {
      return parse(const <dynamic>[]);
    }
    return parse(const <dynamic>[]);
  }

  @override
  Future<T> post<T>(
    String path,
    Map<String, dynamic> body,
    T Function(dynamic) parse, {
    Map<String, String>? headers,
  }) async {
    if (path == '/auth/delete-account') {
      deletedCalled = true;
      return parse({'deleted': true});
    }
    return parse(<String, dynamic>{});
  }
}

void main() {
  testWidgets('WelcomeScreen shows Privacy Policy and Terms links', (tester) async {
    await tester.pumpWidget(MaterialApp(theme: AppTheme.light(), home: const WelcomeScreen()));
    expect(find.text('Privacy Policy'), findsOneWidget);
    expect(find.text('Terms of Service'), findsOneWidget);
  });

  testWidgets('LegalScreen shows Privacy Policy, Terms, and AI Notice tabs', (tester) async {
    await tester.pumpWidget(MaterialApp(theme: AppTheme.light(), home: const LegalScreen()));
    expect(find.text('Privacy Policy'), findsOneWidget);
    expect(find.text('Terms'), findsOneWidget);
    expect(find.text('AI Notice'), findsOneWidget);
    expect(find.text('BusinessOS AI Privacy Policy'), findsOneWidget);
  });

  testWidgets('ProfileScreen exposes in-app Delete Account flow', (tester) async {
    final fakeApi = _ComplianceFakeApiClient();
    final store = FakeTokenStore()
      ..access = 'tok'
      ..refresh = 'ref'
      ..uid = 'u-1'
      ..businessId = 'biz-1';
    final container = ProviderContainer(
      overrides: [
        tokenStoreProvider.overrideWithValue(store),
        apiClientProvider.overrideWithValue(fakeApi),
      ],
    );
    addTearDown(container.dispose);
    await container.read(activeBusinessProvider.notifier).init();

    await tester.pumpWidget(
      UncontrolledProviderScope(
        container: container,
        child: MaterialApp(theme: AppTheme.light(), home: const ProfileScreen()),
      ),
    );
    await tester.pumpAndSettle();

    final delTile = find.byKey(const Key('delete_account_tile'));
    await tester.scrollUntilVisible(delTile, 300, scrollable: find.byType(Scrollable).first);
    await tester.pumpAndSettle();

    expect(delTile, findsOneWidget);
    await tester.tap(delTile);
    await tester.pumpAndSettle();

    await tester.enterText(find.byKey(const Key('delete_account_password_field')), 'Secret123!');
    await tester.tap(find.byKey(const Key('confirm_delete_account_btn')));
    await tester.pumpAndSettle();

    expect(fakeApi.deletedCalled, isTrue);
  });
}
