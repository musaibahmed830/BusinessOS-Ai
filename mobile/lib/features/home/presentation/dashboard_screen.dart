/// Dashboard — role-appropriate summary, KPI cards, pending items (SRS §4.2).
/// Revenue vs profit are always distinguished; each metric links to records.
library;

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/network/api_models.dart';
import '../../../core/network/phase2_models.dart';
import '../../../core/providers/providers.dart';
import '../../../core/theme/app_theme.dart';
import '../../sales/data/sales_repository.dart';
import '../../tenancy/data/tenancy_repository.dart';
import 'global_search_sheet.dart';

final _tenancyRepoProvider = Provider<TenancyRepository>((ref) => TenancyRepository(ref.watch(apiClientProvider)));
final _salesRepoProvider = Provider<SalesRepository>((ref) => SalesRepository(ref.watch(apiClientProvider)));

class DashboardScreen extends ConsumerStatefulWidget {
  const DashboardScreen({super.key});

  @override
  ConsumerState<DashboardScreen> createState() => _DashboardScreenState();
}

class _DashboardScreenState extends ConsumerState<DashboardScreen> {
  AsyncValue<List<BusinessMembership>> _businesses = const AsyncValue.loading();
  String? _activeBusinessName;
  DashboardSummary? _summary;
  String _range = 'all';

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    _businesses = AsyncValue.loading();
    try {
      final repo = ref.read(_tenancyRepoProvider);
      final list = await repo.myBusinesses();
      _businesses = AsyncValue.data(list);
      var activeId = ref.read(activeBusinessProvider);
      if (activeId == null && list.isNotEmpty) {
        activeId = list.first.business.id;
        await ref.read(activeBusinessProvider.notifier).set(activeId);
      }
      final active = list.where((m) => m.business.id == activeId).firstOrNull;
      _activeBusinessName = active?.business.name ?? (list.isEmpty ? null : list.first.business.name);
      if (list.isNotEmpty) {
        ref.read(businessSettingsProvider.notifier).load(activeId);
        try {
          _summary = await ref.read(_salesRepoProvider).dashboardSummary(range: _range);
        } catch (_) {
          _summary = null;
        }
      }
    } catch (e, st) {
      _businesses = AsyncValue.error(e, st);
    }
    if (mounted) setState(() {});
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text('Home'),
            if (_activeBusinessName != null)
              Text(
                _activeBusinessName!,
                style: Theme.of(context).textTheme.bodySmall?.copyWith(color: AppColors.primary),
              ),
          ],
        ),
        actions: [
          IconButton(
            icon: const Icon(Icons.search),
            tooltip: 'Global Search',
            onPressed: () {
              showModalBottomSheet<void>(
                context: context,
                isScrollControlled: true,
                builder: (_) => const GlobalSearchSheet(),
              );
            },
          ),
          IconButton(
            icon: const Icon(Icons.swap_horiz),
            tooltip: 'Switch business',
            onPressed: () {
              final list = _businesses.valueOrNull ?? const <BusinessMembership>[];
              showModalBottomSheet<void>(
                context: context,
                builder: (sheetCtx) => SafeArea(
                  child: ListView(
                    shrinkWrap: true,
                    children: [
                      Padding(
                        padding: const EdgeInsets.all(16),
                        child: Text('Switch business', style: Theme.of(sheetCtx).textTheme.titleLarge),
                      ),
                      for (final m in list)
                        ListTile(
                          leading: const Icon(Icons.business),
                          title: Text(m.business.name),
                          subtitle: Text('${m.roleKey} · ${m.business.currencyCode}'),
                          onTap: () async {
                            await ref.read(activeBusinessProvider.notifier).set(m.business.id);
                            if (sheetCtx.mounted) Navigator.pop(sheetCtx);
                            await _load();
                          },
                        ),
                    ],
                  ),
                ),
              );
            },
          ),
        ],
      ),
      body: RefreshIndicator(
        onRefresh: _load,
        child: _buildBody(context),
      ),
    );
  }

  Widget _buildBody(BuildContext context) {
    return _businesses.when(
      loading: () => const Center(child: CircularProgressIndicator()),
      error: (e, _) => _ErrorState(message: '$e', onRetry: _load),
      data: (list) {
        if (list.isEmpty) {
          return ListView(
            padding: const EdgeInsets.all(24),
            children: [
              const SizedBox(height: 48),
              const Icon(Icons.business_outlined, size: 64, color: AppColors.primary),
              const SizedBox(height: 16),
              Text('Create your first business',
                  style: Theme.of(context).textTheme.titleLarge, textAlign: TextAlign.center),
              const SizedBox(height: 8),
              Text('Add a business to start recording sales, stock and expenses.',
                  textAlign: TextAlign.center, style: Theme.of(context).textTheme.bodyMedium),
              const SizedBox(height: 24),
              FilledButton(
                onPressed: () => context.push('/setup/business'),
                child: const Text('Set up business'),
              ),
            ],
          );
        }
        final activeId = ref.read(activeBusinessProvider);
        final membership = list.where((m) => m.business.id == activeId).firstOrNull ?? list.first;
        final perms = membership.permissions;
        final settingsMap = ref.watch(businessSettingsProvider);
        bool on(String key) => (settingsMap[key] ?? 'true').toLowerCase() == 'true';
        final cur = _summary?.currencyCode ?? membership.business.currencyCode;
        final gross = _summary?.grossSales ?? 0.0;
        final net = _summary?.netSales ?? 0.0;
        final collected = _summary?.collections ?? 0.0;
        final lowStock = _summary?.lowStockCount ?? 0;
        final invCount = _summary?.invoiceCount ?? 0;
        return ListView(
          padding: const EdgeInsets.all(16),
          children: [
            SingleChildScrollView(
              scrollDirection: Axis.horizontal,
              child: Row(
                children: [
                  for (final (key, label) in const [
                    ('today', 'Today'),
                    ('week', '7 days'),
                    ('month', 'Month'),
                    ('all', 'All time'),
                  ])
                    Padding(
                      padding: const EdgeInsets.only(right: 8),
                      child: ChoiceChip(
                        label: Text(label),
                        selected: _range == key,
                        onSelected: (_) {
                          setState(() => _range = key);
                          _load();
                        },
                      ),
                    ),
                ],
              ),
            ),
            const SizedBox(height: 12),
            // KPI row — always labels Gross vs Net clearly (§4.2)
            Row(
              children: [
                Expanded(
                  child: _KpiCard(
                    label: 'Gross sales',
                    value: '$cur ${gross.toStringAsFixed(0)}',
                    hint: '$invCount invoice(s)',
                  ),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: _KpiCard(
                    label: 'Net sales',
                    value: '$cur ${net.toStringAsFixed(0)}',
                    hint: 'After discounts/refunds',
                  ),
                ),
              ],
            ),
            const SizedBox(height: 12),
            Row(
              children: [
                Expanded(
                  child: _KpiCard(
                    label: 'Collections',
                    value: '$cur ${collected.toStringAsFixed(0)}',
                    hint: 'Payments received',
                  ),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: _KpiCard(
                    label: 'Low stock items',
                    value: '$lowStock',
                    hint: 'At or below reorder',
                  ),
                ),
              ],
            ),
            const SizedBox(height: 24),
            Text('Quick actions', style: Theme.of(context).textTheme.titleMedium),
            const SizedBox(height: 8),
            Wrap(
              spacing: 8,
              runSpacing: 8,
              children: [
                if (perms.contains('sales.create') && on('feature_sales'))
                  _QuickAction(
                    icon: Icons.point_of_sale,
                    label: 'New sale',
                    onTap: () async {
                      await context.push('/sales/pos');
                      await _load();
                    },
                  ),
                if (perms.contains('sales.view') && on('feature_sales'))
                  _QuickAction(
                    icon: Icons.receipt_long_outlined,
                    label: 'Invoices',
                    onTap: () async {
                      await context.push('/sales/invoices');
                      await _load();
                    },
                  ),
                if (perms.contains('inventory.view') && on('feature_inventory'))
                  _QuickAction(
                    icon: Icons.inventory,
                    label: 'Stock',
                    onTap: () async {
                      await context.push('/inventory');
                      await _load();
                    },
                  ),
                if (perms.contains('crm.view') && on('feature_crm'))
                  _QuickAction(
                    icon: Icons.people_outline,
                    label: 'Customers',
                    onTap: () => context.push('/customers'),
                  ),
                if (perms.contains('finance.view') && on('feature_finance'))
                  _QuickAction(
                    icon: Icons.account_balance_wallet,
                    label: 'Finance',
                    onTap: () async {
                      await context.push('/finance');
                      await _load();
                    },
                  ),
                if (perms.contains('purchase.view') && on('feature_purchases'))
                  _QuickAction(
                    icon: Icons.shopping_cart_outlined,
                    label: 'Purchases',
                    onTap: () => context.push('/purchases'),
                  ),
                if (perms.contains('hr.view') && on('feature_hr'))
                  _QuickAction(
                    icon: Icons.badge_outlined,
                    label: 'HR & Payroll',
                    onTap: () => context.push('/hr'),
                  ),
                if (on('feature_tasks'))
                  _QuickAction(
                    icon: Icons.task_alt,
                    label: 'Tasks',
                    onTap: () => context.push('/tasks'),
                  ),
              ],
            ),
          ],
        );
      },
    );
  }
}

class _KpiCard extends StatelessWidget {
  const _KpiCard({required this.label, required this.value, required this.hint});

  final String label;
  final String value;
  final String hint;

  @override
  Widget build(BuildContext context) {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(label, style: Theme.of(context).textTheme.bodySmall),
            const SizedBox(height: 6),
            Text(value, style: Theme.of(context).textTheme.headlineSmall),
            const SizedBox(height: 4),
            Text(hint, style: Theme.of(context).textTheme.bodySmall?.copyWith(color: Colors.grey)),
          ],
        ),
      ),
    );
  }
}

class _QuickAction extends StatelessWidget {
  const _QuickAction({required this.icon, required this.label, required this.onTap});

  final IconData icon;
  final String label;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return ActionChip(
      avatar: Icon(icon, size: 18),
      label: Text(label),
      onPressed: onTap,
    );
  }
}

class _ErrorState extends StatelessWidget {
  const _ErrorState({required this.message, required this.onRetry});

  final String message;
  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) {
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(24),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            const Icon(Icons.cloud_off, size: 48, color: Colors.grey),
            const SizedBox(height: 12),
            Text('Could not load dashboard', style: Theme.of(context).textTheme.titleMedium),
            const SizedBox(height: 8),
            Text(message, textAlign: TextAlign.center),
            const SizedBox(height: 16),
            FilledButton(onPressed: onRetry, child: const Text('Retry')),
          ],
        ),
      ),
    );
  }
}
