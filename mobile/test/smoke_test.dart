/// Phase 1 smoke tests (SRS §15.2 — mobile widget/UI level).
///
/// These verify the shell renders and the empty/error states behave without a
/// backend. The network + secure storage are faked (see helpers.dart).
library;

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:businessos_ai/core/providers/providers.dart';
import 'package:businessos_ai/core/theme/app_theme.dart';
import 'package:businessos_ai/features/home/presentation/home_shell.dart';

import 'helpers.dart';

void main() {
  testWidgets('home shell renders 5 destinations with correct labels', (tester) async {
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
        child: MaterialApp(
          theme: AppTheme.light(),
          home: const HomeShell(),
        ),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('Home'), findsWidgets);
    expect(find.text('Modules'), findsOneWidget);
    expect(find.text('AI'), findsOneWidget);
    expect(find.text('Activity'), findsOneWidget);
    expect(find.text('Profile'), findsOneWidget);
  });

  testWidgets('dashboard shows business setup prompt when no businesses', (tester) async {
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
        child: MaterialApp(
          theme: AppTheme.light(),
          home: const HomeShell(),
        ),
      ),
    );
    await tester.pumpAndSettle();

    // With no businesses, the dashboard guides the user to set one up
    // (SRS §7.4 — never a blank screen).
    expect(find.text('Create your first business'), findsOneWidget);
  });
}
