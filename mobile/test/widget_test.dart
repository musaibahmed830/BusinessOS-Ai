// BusinessOS AI — root app smoke test.
// Verifies the app boots to the welcome screen when signed out.

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:businessos_ai/app/businessos_app.dart';
import 'package:businessos_ai/core/providers/providers.dart';

import 'helpers.dart';

void main() {
  testWidgets('app boots to welcome screen when signed out', (tester) async {
    final container = ProviderContainer(
      overrides: [
        tokenStoreProvider.overrideWithValue(FakeTokenStore()),
        apiClientProvider.overrideWithValue(FakeApiClient()),
      ],
    );
    addTearDown(container.dispose);

    await tester.pumpWidget(
      UncontrolledProviderScope(
        container: container,
        child: const BusinessOsApp(),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('BusinessOS AI'), findsWidgets);
    expect(find.text('Create account'), findsOneWidget);
    expect(find.text('Sign in'), findsOneWidget);
  });
}
