/// Phase 3 widget tests — Finance (Expenses, Journals, Accounts, Reports).
library;

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:businessos_ai/core/network/api_client.dart';
import 'package:businessos_ai/core/providers/providers.dart';
import 'package:businessos_ai/core/theme/app_theme.dart';
import 'package:businessos_ai/features/finance/presentation/finance_screen.dart';

import 'helpers.dart';

class _Phase3FakeApiClient extends ApiClient {
  _Phase3FakeApiClient() : super(tokenStore: FakeTokenStore());

  @override
  Future<T> get<T>(String path, T Function(dynamic) parse) async {
    if (path == '/me/businesses') {
      return parse([
        {
          'business': {
            'id': 'biz-1',
            'name': 'Fin Test Biz',
            'country': 'PK',
            'currency_code': 'PKR',
            'timezone': 'Asia/Karachi',
            'language': 'en',
          },
          'role_key': 'owner',
          'branch_ids': <String>[],
          'permissions': ['finance.view', 'finance.create', 'finance.approve'],
        }
      ]);
    }
    if (path == '/finance/accounts') {
      return parse([
        {'id': 'a-1', 'code': '1000', 'name': 'Cash on Hand', 'account_type': 'asset', 'is_system': true},
        {'id': 'a-2', 'code': '5100', 'name': 'Operating Expenses', 'account_type': 'expense', 'is_system': true},
      ]);
    }
    if (path == '/finance/bank-accounts') {
      return parse([
        {
          'id': 'b-1',
          'account_id': 'a-1',
          'name': 'Cash Drawer',
          'account_kind': 'cash',
          'currency_code': 'PKR',
          'balance': '2500.0000',
        }
      ]);
    }
    if (path == '/finance/expenses') {
      return parse([
        {
          'id': 'e-1',
          'expense_number': 'EXP-20261208-0001',
          'expense_date': '2026-12-08',
          'category_account_id': 'a-2',
          'paid_from_account_id': 'a-1',
          'amount': '500.0000',
          'currency_code': 'PKR',
          'vendor_name': 'K-Electric',
          'description': 'Electricity bill',
        }
      ]);
    }
    if (path == '/finance/reports/pnl') {
      return parse({
        'currency_code': 'PKR',
        'income_rows': [],
        'expense_rows': [],
        'total_income': '4500.0000',
        'total_expenses': '500.0000',
        'net_profit': '4000.0000',
      });
    }
    if (path == '/finance/reports/balance-sheet') {
      return parse({
        'currency_code': 'PKR',
        'assets': [],
        'liabilities': [],
        'equity': [],
        'total_assets': '4000.0000',
        'total_liabilities': '0.0000',
        'total_equity': '4000.0000',
        'net_profit': '4000.0000',
        'is_balanced': true,
      });
    }
    if (path == '/finance/reports/trial-balance') {
      return parse({
        'currency_code': 'PKR',
        'rows': [],
        'total_debits': '4500.0000',
        'total_credits': '4500.0000',
        'is_balanced': true,
      });
    }
    if (path == '/finance/reports/cash-flow') {
      return parse({
        'currency_code': 'PKR',
        'inflows': '3000.0000',
        'outflows': '500.0000',
        'net_cash_flow': '2500.0000',
      });
    }
    if (path == '/finance/reports/receivables') {
      return parse({
        'currency_code': 'PKR',
        'total_receivable': '1500.0000',
        'buckets': {'0-30': '1500.0000'},
        'items': [],
      });
    }
    return parse(const <dynamic>[]);
  }
}

void main() {
  testWidgets('FinanceScreen renders expenses, tabs, and reconciled P&L report', (tester) async {
    final container = ProviderContainer(
      overrides: [
        tokenStoreProvider.overrideWithValue(FakeTokenStore()),
        apiClientProvider.overrideWithValue(_Phase3FakeApiClient()),
      ],
    );
    addTearDown(container.dispose);

    await tester.pumpWidget(
      UncontrolledProviderScope(
        container: container,
        child: MaterialApp(theme: AppTheme.light(), home: const FinanceScreen()),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('Expenses'), findsOneWidget);
    expect(find.text('Journals'), findsOneWidget);
    expect(find.text('Accounts & Bank'), findsOneWidget);
    expect(find.text('Reports'), findsOneWidget);
    expect(find.text('Electricity bill'), findsOneWidget);

    await tester.tap(find.text('Reports'));
    await tester.pumpAndSettle();
    expect(find.text('Profit & Loss'), findsOneWidget);
    expect(find.text('PKR 4000.00'), findsOneWidget);
  });
}
