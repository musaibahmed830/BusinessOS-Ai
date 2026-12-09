/// Phase 2 widget tests — POS, Inventory, Customers & live Dashboard KPIs.
library;

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:businessos_ai/core/network/api_client.dart';
import 'package:businessos_ai/core/providers/providers.dart';
import 'package:businessos_ai/core/theme/app_theme.dart';
import 'package:businessos_ai/features/crm/presentation/customers_screen.dart';
import 'package:businessos_ai/features/home/presentation/dashboard_screen.dart';
import 'package:businessos_ai/features/inventory/presentation/inventory_screen.dart';
import 'package:businessos_ai/features/sales/presentation/pos_screen.dart';

import 'helpers.dart';

class _Phase2FakeApiClient extends ApiClient {
  _Phase2FakeApiClient() : super(tokenStore: FakeTokenStore());

  @override
  Future<T> get<T>(String path, T Function(dynamic) parse) async {
    if (path == '/me/businesses') {
      return parse([
        {
          'business': {
            'id': 'biz-1',
            'name': 'Al-Noor Mart',
            'country': 'PK',
            'currency_code': 'PKR',
            'timezone': 'Asia/Karachi',
            'language': 'en',
          },
          'role_key': 'owner',
          'branch_ids': <String>[],
          'permissions': ['dashboard.view', 'sales.view', 'sales.create', 'inventory.view', 'crm.view'],
        }
      ]);
    }
    if (path.startsWith('/dashboard/summary')) {
      return parse({
        'currency_code': 'PKR',
        'gross_sales': '4500.0000',
        'net_sales': '4000.0000',
        'collections': '3000.0000',
        'refunds': '500.0000',
        'invoice_count': 2,
        'low_stock_count': 1,
        'product_count': 5,
        'customer_count': 3,
      });
    }
    if (path.startsWith('/catalogue/products')) {
      return parse([
        {
          'id': 'prod-1',
          'business_id': 'biz-1',
          'item_type': 'product',
          'name': 'Basmati Rice 5kg',
          'sku': 'RICE-5KG',
          'cost_price': '1200.0000',
          'sale_price': '1500.0000',
          'tax_rate': '0.0000',
          'reorder_level': '5.0000',
          'track_stock': true,
          'is_active': true,
        }
      ]);
    }
    if (path == '/catalogue/units') {
      return parse([
        {'id': 'u-1', 'name': 'Piece', 'symbol': 'pcs'}
      ]);
    }
    if (path.startsWith('/customers')) {
      return parse([
        {'id': 'c-1', 'name': 'Tariq Traders', 'phone': '+923001112233', 'credit_limit': '50000.0000'}
      ]);
    }
    if (path == '/businesses/biz-1/warehouses') {
      return parse([
        {'id': 'wh-1', 'business_id': 'biz-1', 'branch_id': 'br-1', 'name': 'Main Warehouse', 'code': 'WH1'}
      ]);
    }
    return parse(const <dynamic>[]);
  }
}

void main() {
  testWidgets('dashboard displays live gross vs net sales and quick actions', (tester) async {
    final container = ProviderContainer(
      overrides: [
        tokenStoreProvider.overrideWithValue(FakeTokenStore()),
        apiClientProvider.overrideWithValue(_Phase2FakeApiClient()),
      ],
    );
    addTearDown(container.dispose);

    await tester.pumpWidget(
      UncontrolledProviderScope(
        container: container,
        child: MaterialApp(theme: AppTheme.light(), home: const DashboardScreen()),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('Gross sales'), findsOneWidget);
    expect(find.text('Net sales'), findsOneWidget);
    expect(find.text('PKR 4500'), findsOneWidget);
    expect(find.text('PKR 4000'), findsOneWidget);
    expect(find.text('New sale'), findsOneWidget);
    expect(find.text('Stock'), findsOneWidget);
    expect(find.text('Customers'), findsOneWidget);
  });

  testWidgets('POS adds product to cart and updates checkout total', (tester) async {
    final container = ProviderContainer(
      overrides: [
        tokenStoreProvider.overrideWithValue(FakeTokenStore()),
        apiClientProvider.overrideWithValue(_Phase2FakeApiClient()),
      ],
    );
    addTearDown(container.dispose);

    await tester.pumpWidget(
      UncontrolledProviderScope(
        container: container,
        child: MaterialApp(theme: AppTheme.light(), home: const PosScreen()),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('Basmati Rice 5kg'), findsOneWidget);
    await tester.tap(find.text('Basmati Rice 5kg'));
    await tester.pumpAndSettle();

    expect(find.text('Total: 1500.00'), findsOneWidget);
    expect(find.text('Checkout'), findsOneWidget);
  });

  testWidgets('Inventory and Customers screens render loaded data', (tester) async {
    final container = ProviderContainer(
      overrides: [
        tokenStoreProvider.overrideWithValue(FakeTokenStore()),
        apiClientProvider.overrideWithValue(_Phase2FakeApiClient()),
      ],
    );
    addTearDown(container.dispose);

    await tester.pumpWidget(
      UncontrolledProviderScope(
        container: container,
        child: MaterialApp(theme: AppTheme.light(), home: const InventoryScreen()),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('Products'), findsOneWidget);
    expect(find.text('Stock'), findsOneWidget);
    expect(find.text('Transfers'), findsOneWidget);
    expect(find.text('Ledger'), findsOneWidget);
    expect(find.text('Basmati Rice 5kg'), findsOneWidget);

    await tester.pumpWidget(
      UncontrolledProviderScope(
        container: container,
        child: MaterialApp(theme: AppTheme.light(), home: const CustomersScreen()),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.text('Tariq Traders'), findsOneWidget);
  });
}
