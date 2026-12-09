/// Phase 5 widget tests — Settings Feature Toggles, Purchases, HR, Tasks & Activity Approvals.
library;

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:businessos_ai/core/network/api_client.dart';
import 'package:businessos_ai/core/providers/providers.dart';
import 'package:businessos_ai/core/theme/app_theme.dart';
import 'package:businessos_ai/features/home/presentation/activity_screen.dart';
import 'package:businessos_ai/features/home/presentation/profile_screen.dart';
import 'package:businessos_ai/features/hr/presentation/hr_screen.dart';
import 'package:businessos_ai/features/purchases/presentation/purchases_screen.dart';
import 'package:businessos_ai/features/tasks/presentation/tasks_screen.dart';

import 'helpers.dart';

class _Phase5FakeApiClient extends ApiClient {
  _Phase5FakeApiClient() : super(tokenStore: FakeTokenStore());

  Map<String, dynamic>? lastPutBody;

  @override
  Future<T> get<T>(String path, T Function(dynamic) parse) async {
    if (path == '/me/businesses') {
      return parse([
        {
          'business': {
            'id': 'biz-1',
            'name': 'Phase5 Mart',
            'country': 'PK',
            'currency_code': 'PKR',
            'timezone': 'Asia/Karachi',
            'language': 'en',
          },
          'role_key': 'owner',
          'branch_ids': <String>[],
          'permissions': ['settings.manage', 'purchase.view', 'hr.view', 'audit.view'],
        }
      ]);
    }
    if (path == '/businesses/biz-1/settings') {
      return parse([
        {'key': 'feature_purchases', 'value': 'true'},
        {'key': 'feature_hr', 'value': 'true'},
      ]);
    }
    if (path == '/purchases/suppliers') {
      return parse([
        {'id': 's-1', 'name': 'Metro Supply', 'phone': '0300111', 'payment_terms_days': 30}
      ]);
    }
    if (path == '/purchases/orders') {
      return parse([
        {
          'id': 'po-1',
          'po_number': 'PO-20261209-0001',
          'supplier_id': 's-1',
          'warehouse_id': 'wh-1',
          'status': 'draft',
          'order_date': '2026-12-09',
          'currency_code': 'PKR',
          'total': '15000.00',
        }
      ]);
    }
    if (path == '/hr/employees') {
      return parse([
        {
          'id': 'e-1',
          'full_name': 'Usman Tariq',
          'job_role': 'Manager',
          'base_salary': '50000',
          'overtime_hourly_rate': '500',
          'default_deduction': '0',
        }
      ]);
    }
    if (path == '/tasks/items') {
      return parse([
        {'id': 't-1', 'title': 'Check generator fuel', 'priority': 'high', 'status': 'todo'}
      ]);
    }
    if (path == '/approvals') {
      return parse([
        {
          'entity_type': 'purchase_order',
          'entity_id': 'po-1',
          'title': 'Approve PO PO-20261209-0001',
          'subtitle': 'PKR 15000.00',
          'status': 'draft',
          'requested_by': 'u-1',
          'created_at': '2026-12-09T10:00:00Z',
        }
      ]);
    }
    return parse(const <dynamic>[]);
  }

  @override
  Future<T> put<T>(
    String path,
    Map<String, dynamic> body,
    T Function(dynamic) parse,
  ) async {
    lastPutBody = body;
    return parse([
      for (final e in body.entries) {'key': e.key, 'value': e.value.toString()}
    ]);
  }
}

void main() {
  testWidgets('ProfileScreen toggles feature switches via settings API', (tester) async {
    final fakeApi = _Phase5FakeApiClient();
    final store = FakeTokenStore()..businessId = 'biz-1';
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

    expect(find.text('Feature Controls (On / Off)'), findsOneWidget);
    await tester.drag(find.byType(ListView), const Offset(0, -300));
    await tester.pumpAndSettle();
    final hrSwitch = find.byKey(const Key('setting_switch_feature_hr'));
    await tester.tap(hrSwitch);
    await tester.pumpAndSettle();

    expect(fakeApi.lastPutBody?['feature_hr'], 'false');
    expect(container.read(businessSettingsProvider)['feature_hr'], 'false');
  });

  testWidgets('Purchases, HR, Tasks and Activity screens render Phase 5 data', (tester) async {
    final fakeApi = _Phase5FakeApiClient();
    final container = ProviderContainer(
      overrides: [
        tokenStoreProvider.overrideWithValue(FakeTokenStore()..businessId = 'biz-1'),
        apiClientProvider.overrideWithValue(fakeApi),
      ],
    );
    addTearDown(container.dispose);

    await tester.pumpWidget(
      UncontrolledProviderScope(
        container: container,
        child: MaterialApp(theme: AppTheme.light(), home: const PurchasesScreen()),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.textContaining('PO-20261209-0001'), findsOneWidget);

    await tester.pumpWidget(
      UncontrolledProviderScope(
        container: container,
        child: MaterialApp(theme: AppTheme.light(), home: const HrScreen()),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.text('Usman Tariq'), findsOneWidget);

    await tester.pumpWidget(
      UncontrolledProviderScope(
        container: container,
        child: MaterialApp(theme: AppTheme.light(), home: const TasksScreen()),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.text('Check generator fuel'), findsOneWidget);

    await tester.pumpWidget(
      UncontrolledProviderScope(
        container: container,
        child: MaterialApp(theme: AppTheme.light(), home: const ActivityScreen()),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.text('Approve PO PO-20261209-0001'), findsOneWidget);
  });
}
