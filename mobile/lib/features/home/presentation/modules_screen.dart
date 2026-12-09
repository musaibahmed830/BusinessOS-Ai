/// Modules — role & feature-toggle filtered list (SRS §7.2).
library;

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/network/api_models.dart';
import '../../../core/providers/providers.dart';
import '../../../core/theme/app_theme.dart';
import '../../tenancy/data/tenancy_repository.dart';

final _tenancyRepoProvider = Provider<TenancyRepository>((ref) => TenancyRepository(ref.watch(apiClientProvider)));

class _ModuleTile {
  const _ModuleTile(
    this.icon,
    this.title,
    this.permissionKey,
    this.featureKey,
    this.subtitle, {
    required this.route,
  });

  final IconData icon;
  final String title;
  final String permissionKey;
  final String featureKey;
  final String subtitle;
  final String route;
}

const _moduleTiles = [
  _ModuleTile(Icons.point_of_sale, 'Sales & POS', 'sales.view', 'feature_sales', 'POS checkout, invoices, returns', route: '/sales/invoices'),
  _ModuleTile(Icons.inventory_2, 'Inventory', 'inventory.view', 'feature_inventory', 'Products, stock, transfers, ledger', route: '/inventory'),
  _ModuleTile(Icons.people_outline, 'Customers & CRM', 'crm.view', 'feature_crm', 'Customer directory, leads & pipeline', route: '/customers'),
  _ModuleTile(Icons.account_balance_wallet, 'Finance', 'finance.view', 'feature_finance', 'Expenses, journals, P&L, balance sheet', route: '/finance'),
  _ModuleTile(Icons.shopping_cart_outlined, 'Purchases & Suppliers', 'purchase.view', 'feature_purchases', 'Suppliers, POs, bills & payables', route: '/purchases'),
  _ModuleTile(Icons.badge_outlined, 'People & HR', 'hr.view', 'feature_hr', 'Employees, attendance, leaves & payroll', route: '/hr'),
  _ModuleTile(Icons.task_alt, 'Tasks & Projects', 'business.view', 'feature_tasks', 'Tasks, priorities, projects & budgets', route: '/tasks'),
];

class ModulesScreen extends ConsumerWidget {
  const ModulesScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final settingsMap = ref.watch(businessSettingsProvider);
    final activeId = ref.watch(activeBusinessProvider);

    return Scaffold(
      appBar: AppBar(title: const Text('Modules')),
      body: FutureBuilder(
        future: ref.read(_tenancyRepoProvider).myBusinesses(),
        builder: (context, snapshot) {
          if (snapshot.hasError) {
            return Center(child: Text('Could not load modules: ${snapshot.error}'));
          }
          final memberships = snapshot.data ?? const <BusinessMembership>[];
          final active = memberships.where((m) => m.business.id == activeId).firstOrNull ??
              (memberships.isNotEmpty ? memberships.first : null);
          final perms = active?.permissions ?? const <String>[];

          final tiles = _moduleTiles.where((t) {
            final hasPerm = perms.contains(t.permissionKey);
            final featureOn = (settingsMap[t.featureKey] ?? 'true').toLowerCase() == 'true';
            return hasPerm && featureOn;
          }).toList();

          if (tiles.isEmpty) {
            return const Center(
              child: Padding(
                padding: EdgeInsets.all(24),
                child: Text(
                  'No modules enabled for your role right now. Manage module switches in Profile & Settings.',
                  textAlign: TextAlign.center,
                ),
              ),
            );
          }
          return ListView.separated(
            padding: const EdgeInsets.all(16),
            itemCount: tiles.length,
            separatorBuilder: (_, __) => const SizedBox(height: 12),
            itemBuilder: (context, i) {
              final tile = tiles[i];
              return Card(
                child: ListTile(
                  leading: CircleAvatar(
                    backgroundColor: AppColors.primary.withValues(alpha: .12),
                    child: Icon(tile.icon, color: AppColors.primary),
                  ),
                  title: Text(tile.title),
                  subtitle: Text(tile.subtitle),
                  trailing: const Icon(Icons.chevron_right),
                  onTap: () => context.push(tile.route),
                ),
              );
            },
          );
        },
      ),
    );
  }
}
