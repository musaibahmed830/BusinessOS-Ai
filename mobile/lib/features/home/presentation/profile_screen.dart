/// Profile & Settings — Business switcher, Feature ON/OFF toggles, Branches, Team, Language/Theme & Audit (SRS §4.1, §7.2).
library;

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/network/api_models.dart';
import '../../../core/providers/providers.dart';
import '../../../core/theme/app_theme.dart';
import '../../auth/data/auth_repository.dart';
import '../../tenancy/data/tenancy_repository.dart';

final _tenancyRepoProvider = Provider<TenancyRepository>((ref) => TenancyRepository(ref.watch(apiClientProvider)));
final _authRepoProvider = Provider<AuthRepository>((ref) => AuthRepository(ref.watch(apiClientProvider)));

class ProfileScreen extends ConsumerStatefulWidget {
  const ProfileScreen({super.key});

  @override
  ConsumerState<ProfileScreen> createState() => _ProfileScreenState();
}

class _ProfileScreenState extends ConsumerState<ProfileScreen> {
  List<BusinessMembership> _memberships = const [];
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    Future.microtask(_load);
  }

  Future<void> _load() async {
    try {
      final list = await ref.read(_tenancyRepoProvider).myBusinesses();
      if (!mounted) return;
      setState(() {
        _memberships = list;
        _loading = false;
      });
      await ref.read(businessSettingsProvider.notifier).load();
    } catch (_) {
      if (mounted) setState(() => _loading = false);
    }
  }

  void _snack(String msg) {
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(msg)));
  }

  @override
  Widget build(BuildContext context) {
    final activeId = ref.watch(activeBusinessProvider);
    final active = _memberships.where((m) => m.business.id == activeId).firstOrNull ??
        (_memberships.isNotEmpty ? _memberships.first : null);
    final settingsMap = ref.watch(businessSettingsProvider);
    final themeMode = ref.watch(themeModeProvider);
    final locale = ref.watch(appLocaleProvider);

    return Scaffold(
      appBar: AppBar(title: const Text('Profile & Settings')),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : RefreshIndicator(
              onRefresh: _load,
              child: ListView(
                padding: const EdgeInsets.all(16),
                children: [
                  Card(
                    child: ListTile(
                      leading: const CircleAvatar(child: Icon(Icons.business)),
                      title: Text(active?.business.name ?? 'No active business'),
                      subtitle: Text(
                        active == null
                            ? 'Create or select a business'
                            : '${active.roleKey} · ${active.business.currencyCode} · ${active.business.country}',
                      ),
                      trailing: const Icon(Icons.swap_horiz),
                      onTap: () => _showBusinessSwitcher(context),
                    ),
                  ),
                  const SizedBox(height: 20),
                  Text('Feature Controls (On / Off)', style: Theme.of(context).textTheme.titleMedium),
                  const SizedBox(height: 6),
                  const Text(
                    'Turn modules and safety controls on or off per business without losing any data.',
                    style: TextStyle(fontSize: 12),
                  ),
                  const SizedBox(height: 8),
                  Card(
                    child: Column(
                      children: [
                        for (final item in const [
                          ('feature_sales', 'Sales & POS', 'Checkout, invoices & returns'),
                          ('feature_inventory', 'Inventory & Warehouses', 'Products, stock levels & transfers'),
                          ('feature_crm', 'Customers & CRM Leads', 'Customer profiles, leads & follow-ups'),
                          ('feature_finance', 'Finance & Accounting', 'Expenses, GL journals & reports'),
                          ('feature_purchases', 'Purchases & Suppliers', 'Suppliers, POs, bills & payables'),
                          ('feature_hr', 'People, HR & Payroll', 'Employees, attendance, leaves & payroll'),
                          ('feature_tasks', 'Tasks & Projects', 'Team tasks, projects & milestones'),
                          ('feature_ai_assistant', 'AI Voice Assistant', 'Voice & Roman Urdu chat assistant'),
                        ])
                          SwitchListTile(
                            key: Key('setting_switch_${item.$1}'),
                            title: Text(item.$2),
                            subtitle: Text(item.$3),
                            value: (settingsMap[item.$1] ?? 'true').toLowerCase() == 'true',
                            onChanged: active == null ? null : (v) => _toggleSetting(item.$1, v),
                          ),
                      ],
                    ),
                  ),
                  const SizedBox(height: 20),
                  Text('Business & Controls', style: Theme.of(context).textTheme.titleMedium),
                  const SizedBox(height: 8),
                  Card(
                    child: Column(
                      children: [
                        _tile(Icons.business_outlined, 'Business profile', 'Edit name & details',
                            active == null ? null : () => _showEditBusinessDialog(active.business)),
                        const Divider(height: 1),
                        _tile(Icons.account_tree_outlined, 'Branches & warehouses', 'View or add locations',
                            active == null ? null : () => _showBranchesSheet(active.business.id)),
                        const Divider(height: 1),
                        _tile(Icons.admin_panel_settings_outlined, 'Team, roles & permissions', 'Invite staff & inspect RBAC',
                            active == null ? null : () => _showTeamSheet(active.business.id)),
                        const Divider(height: 1),
                        _tile(Icons.language, 'Language & appearance',
                            '${locale.languageCode == 'ur' ? 'اردو' : 'English'} · ${themeMode.name}',
                            _showLanguageThemeDialog),
                        const Divider(height: 1),
                        SwitchListTile(
                          secondary: const Icon(Icons.verified_user_outlined),
                          title: const Text('Maker-checker approvals'),
                          subtitle: const Text('Require separate approver for journals & payroll'),
                          value: (settingsMap['finance_maker_checker'] ?? 'false').toLowerCase() == 'true',
                          onChanged: active == null ? null : (v) => _toggleSetting('finance_maker_checker', v),
                        ),
                        const Divider(height: 1),
                        SwitchListTile(
                          secondary: const Icon(Icons.inventory_outlined),
                          title: const Text('Allow negative stock override'),
                          subtitle: const Text('Permit authorized sales when stock hits 0'),
                          value: (settingsMap['allow_negative_stock'] ?? 'false').toLowerCase() == 'true',
                          onChanged: active == null ? null : (v) => _toggleSetting('allow_negative_stock', v),
                        ),
                        const Divider(height: 1),
                        SwitchListTile(
                          secondary: const Icon(Icons.notifications_outlined),
                          title: const Text('Notifications & alerts'),
                          subtitle: const Text('Low-stock, overdue & approval alerts'),
                          value: (settingsMap['notifications_enabled'] ?? 'true').toLowerCase() == 'true',
                          onChanged: active == null ? null : (v) => _toggleSetting('notifications_enabled', v),
                        ),
                        const Divider(height: 1),
                        SwitchListTile(
                          secondary: const Icon(Icons.mic_external_on_outlined),
                          title: const Text('Retain AI voice audio/transcripts'),
                          subtitle: const Text('Keep audio retention flag enabled'),
                          value: (settingsMap['ai_retain_audio'] ?? 'false').toLowerCase() == 'true',
                          onChanged: active == null ? null : (v) => _toggleSetting('ai_retain_audio', v),
                        ),
                        const Divider(height: 1),
                        _tile(Icons.history_edu_outlined, 'Security & audit log', 'View recent audit events',
                            active == null ? null : () => _showAuditSheet(active.business.id)),
                      ],
                    ),
                  ),
                  const SizedBox(height: 20),
                  Text('Account, Privacy & Store Compliance', style: Theme.of(context).textTheme.titleMedium),
                  const SizedBox(height: 8),
                  Card(
                    child: Column(
                      children: [
                        _tile(Icons.privacy_tip_outlined, 'Privacy Policy, Terms & AI Notice',
                            'View legal & AI data disclosures', () => context.push('/legal')),
                        const Divider(height: 1),
                        _tile(Icons.devices_outlined, 'Active devices & sessions',
                            'Review or revoke signed-in sessions', _showSessionsSheet),
                        const Divider(height: 1),
                        _tile(Icons.password_outlined, 'Change password',
                            'Update your account password', _showChangePasswordDialog),
                        const Divider(height: 1),
                        _tile(Icons.download_outlined, 'Export my personal data',
                            'View/download your account JSON export', _showExportDataDialog),
                        const Divider(height: 1),
                        ListTile(
                          key: const Key('delete_account_tile'),
                          leading: const Icon(Icons.delete_forever_outlined, color: AppColors.danger),
                          title: const Text('Delete account permanently', style: TextStyle(color: AppColors.danger)),
                          subtitle: const Text('Revokes sessions and removes personal identifiers'),
                          trailing: const Icon(Icons.chevron_right, color: AppColors.danger),
                          onTap: _showDeleteAccountDialog,
                        ),
                      ],
                    ),
                  ),
                  const SizedBox(height: 20),
                  OutlinedButton.icon(
                    onPressed: () async {
                      await ref.read(authStateProvider.notifier).signOut();
                      if (context.mounted) context.go('/welcome');
                    },
                    icon: const Icon(Icons.logout),
                    label: const Text('Sign out'),
                    style: OutlinedButton.styleFrom(foregroundColor: AppColors.danger),
                  ),
                  const SizedBox(height: 12),
                  const Center(
                    child: Text('BusinessOS AI v0.1.0+1', style: TextStyle(fontSize: 12, color: Colors.grey)),
                  ),
                ],
              ),
            ),
    );
  }

  Future<void> _toggleSetting(String key, bool value) async {
    try {
      await ref.read(businessSettingsProvider.notifier).setFlag(key, value);
    } catch (e) {
      _snack('Could not update setting: $e');
    }
  }

  Widget _tile(IconData icon, String title, String subtitle, VoidCallback? onTap) {
    return ListTile(
      leading: Icon(icon),
      title: Text(title),
      subtitle: Text(subtitle),
      trailing: const Icon(Icons.chevron_right),
      onTap: onTap,
    );
  }

  void _showBusinessSwitcher(BuildContext context) {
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
            for (final m in _memberships)
              ListTile(
                leading: const Icon(Icons.business),
                title: Text(m.business.name),
                subtitle: Text('${m.roleKey} · ${m.business.currencyCode}'),
                onTap: () async {
                  await ref.read(activeBusinessProvider.notifier).set(m.business.id);
                  await ref.read(businessSettingsProvider.notifier).load(m.business.id);
                  if (sheetCtx.mounted) Navigator.pop(sheetCtx);
                  if (mounted) setState(() {});
                },
              ),
            const SizedBox(height: 8),
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: 16),
              child: OutlinedButton(
                onPressed: () {
                  Navigator.pop(sheetCtx);
                  context.push('/setup/business');
                },
                child: const Text('Create a new business'),
              ),
            ),
            const SizedBox(height: 16),
          ],
        ),
      ),
    );
  }

  Future<void> _showEditBusinessDialog(Business biz) async {
    final nameCtrl = TextEditingController(text: biz.name);
    final phoneCtrl = TextEditingController();
    final taxCtrl = TextEditingController();
    final saved = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Edit Business Profile'),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            TextField(controller: nameCtrl, decoration: const InputDecoration(labelText: 'Business Name')),
            const SizedBox(height: 10),
            TextField(controller: phoneCtrl, decoration: const InputDecoration(labelText: 'Contact Phone (optional)')),
            const SizedBox(height: 10),
            TextField(controller: taxCtrl, decoration: const InputDecoration(labelText: 'Tax Number (optional)')),
          ],
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
          FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Save')),
        ],
      ),
    );
    if (saved == true && nameCtrl.text.trim().isNotEmpty) {
      try {
        await ref.read(_tenancyRepoProvider).updateBusiness(
              biz.id,
              name: nameCtrl.text.trim(),
              contactPhone: phoneCtrl.text.trim().isEmpty ? null : phoneCtrl.text.trim(),
              taxNumber: taxCtrl.text.trim().isEmpty ? null : taxCtrl.text.trim(),
            );
        _snack('Business updated');
        _load();
      } catch (e) {
        _snack('$e');
      }
    }
  }

  Future<void> _showBranchesSheet(String businessId) async {
    final repo = ref.read(_tenancyRepoProvider);
    var branches = await repo.branches(businessId);
    var warehouses = await repo.warehouses(businessId);
    if (!mounted) return;
    await showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setS) => SafeArea(
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text('Branches (${branches.length})', style: Theme.of(ctx).textTheme.titleMedium),
                for (final b in branches) ListTile(dense: true, title: Text(b.name), subtitle: Text(b.isHeadOffice ? 'Head Office' : (b.code ?? 'Branch'))),
                const Divider(),
                Text('Warehouses (${warehouses.length})', style: Theme.of(ctx).textTheme.titleMedium),
                for (final w in warehouses) ListTile(dense: true, title: Text(w.name), subtitle: Text(w.code ?? 'Warehouse')),
                const SizedBox(height: 8),
                Row(
                  children: [
                    Expanded(
                      child: OutlinedButton.icon(
                        onPressed: () async {
                          final ctrl = TextEditingController();
                          final ok = await showDialog<bool>(
                            context: ctx,
                            builder: (dCtx) => AlertDialog(
                              title: const Text('Add Branch'),
                              content: TextField(controller: ctrl, decoration: const InputDecoration(labelText: 'Branch Name')),
                              actions: [
                                TextButton(onPressed: () => Navigator.pop(dCtx, false), child: const Text('Cancel')),
                                FilledButton(onPressed: () => Navigator.pop(dCtx, true), child: const Text('Create')),
                              ],
                            ),
                          );
                          if (ok == true && ctrl.text.trim().isNotEmpty) {
                            await repo.createBranch(businessId, name: ctrl.text.trim());
                            branches = await repo.branches(businessId);
                            setS(() {});
                          }
                        },
                        icon: const Icon(Icons.add),
                        label: const Text('Branch'),
                      ),
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      child: OutlinedButton.icon(
                        onPressed: branches.isEmpty
                            ? null
                            : () async {
                                final ctrl = TextEditingController();
                                final ok = await showDialog<bool>(
                                  context: ctx,
                                  builder: (dCtx) => AlertDialog(
                                    title: const Text('Add Warehouse'),
                                    content: TextField(controller: ctrl, decoration: const InputDecoration(labelText: 'Warehouse Name')),
                                    actions: [
                                      TextButton(onPressed: () => Navigator.pop(dCtx, false), child: const Text('Cancel')),
                                      FilledButton(onPressed: () => Navigator.pop(dCtx, true), child: const Text('Create')),
                                    ],
                                  ),
                                );
                                if (ok == true && ctrl.text.trim().isNotEmpty) {
                                  await repo.createWarehouse(businessId, branchId: branches.first.id, name: ctrl.text.trim());
                                  warehouses = await repo.warehouses(businessId);
                                  setS(() {});
                                }
                              },
                        icon: const Icon(Icons.add),
                        label: const Text('Warehouse'),
                      ),
                    ),
                  ],
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }

  Future<void> _showTeamSheet(String businessId) async {
    final repo = ref.read(_tenancyRepoProvider);
    var members = await repo.listMembers(businessId);
    final roles = await repo.roles(businessId);
    if (!mounted) return;
    await showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setS) => SafeArea(
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text('Team Members (${members.length})', style: Theme.of(ctx).textTheme.titleMedium),
                for (final m in members)
                  ListTile(
                    dense: true,
                    leading: const Icon(Icons.person_outline),
                    title: Text(m.roleKey),
                    subtitle: Text('User: ${m.userId.substring(0, 8)}… · ${m.status}'),
                  ),
                const SizedBox(height: 8),
                FilledButton.icon(
                  onPressed: () async {
                    final emailCtrl = TextEditingController();
                    var roleKey = roles.isNotEmpty ? roles.first.key : 'sales_staff';
                    final ok = await showDialog<bool>(
                      context: ctx,
                      builder: (dCtx) => StatefulBuilder(
                        builder: (dCtx, setD) => AlertDialog(
                          title: const Text('Invite Team Member'),
                          content: Column(
                            mainAxisSize: MainAxisSize.min,
                            children: [
                              TextField(controller: emailCtrl, decoration: const InputDecoration(labelText: 'User Email')),
                              const SizedBox(height: 10),
                              DropdownButtonFormField<String>(
                                value: roleKey,
                                decoration: const InputDecoration(labelText: 'Role'),
                                items: [
                                  for (final r in roles) DropdownMenuItem(value: r.key, child: Text(r.name)),
                                ],
                                onChanged: (v) {
                                  if (v != null) setD(() => roleKey = v);
                                },
                              ),
                            ],
                          ),
                          actions: [
                            TextButton(onPressed: () => Navigator.pop(dCtx, false), child: const Text('Cancel')),
                            FilledButton(onPressed: () => Navigator.pop(dCtx, true), child: const Text('Invite')),
                          ],
                        ),
                      ),
                    );
                    if (ok == true && emailCtrl.text.trim().isNotEmpty) {
                      try {
                        await repo.inviteMember(businessId, email: emailCtrl.text.trim(), roleKey: roleKey);
                        members = await repo.listMembers(businessId);
                        setS(() {});
                      } catch (e) {
                        _snack('$e');
                      }
                    }
                  },
                  icon: const Icon(Icons.person_add_outlined),
                  label: const Text('Invite Member'),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }

  Future<void> _showLanguageThemeDialog() async {
    await showDialog<void>(
      context: context,
      builder: (ctx) => Consumer(
        builder: (ctx, ref, _) {
          final themeMode = ref.watch(themeModeProvider);
          final locale = ref.watch(appLocaleProvider);
          return AlertDialog(
            title: const Text('Language & Appearance'),
            content: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text('App Language', style: TextStyle(fontWeight: FontWeight.w600)),
                const SizedBox(height: 6),
                Wrap(
                  spacing: 8,
                  children: [
                    ChoiceChip(
                      label: const Text('English'),
                      selected: locale.languageCode == 'en',
                      onSelected: (_) => ref.read(appLocaleProvider.notifier).state = const Locale('en'),
                    ),
                    ChoiceChip(
                      label: const Text('اردو'),
                      selected: locale.languageCode == 'ur',
                      onSelected: (_) => ref.read(appLocaleProvider.notifier).state = const Locale('ur'),
                    ),
                  ],
                ),
                const SizedBox(height: 14),
                const Text('Theme', style: TextStyle(fontWeight: FontWeight.w600)),
                const SizedBox(height: 6),
                Wrap(
                  spacing: 8,
                  children: [
                    for (final m in ThemeMode.values)
                      ChoiceChip(
                        label: Text(m.name),
                        selected: themeMode == m,
                        onSelected: (_) => ref.read(themeModeProvider.notifier).state = m,
                      ),
                  ],
                ),
              ],
            ),
            actions: [
              FilledButton(onPressed: () => Navigator.pop(ctx), child: const Text('Done')),
            ],
          );
        },
      ),
    );
  }

  Future<void> _showAuditSheet(String businessId) async {
    try {
      final events = await ref.read(_tenancyRepoProvider).listAudit(businessId);
      if (!mounted) return;
      await showModalBottomSheet<void>(
        context: context,
        builder: (ctx) => SafeArea(
          child: events.isEmpty
              ? const Padding(padding: EdgeInsets.all(24), child: Text('No audit events yet.'))
              : ListView.builder(
                  padding: const EdgeInsets.all(12),
                  itemCount: events.length,
                  itemBuilder: (_, i) {
                    final e = events[i];
                    return ListTile(
                      dense: true,
                      leading: const Icon(Icons.verified_outlined, size: 18),
                      title: Text(e['action']?.toString() ?? ''),
                      subtitle: Text('${e['entity_type'] ?? ''} · ${e['created_at'] ?? ''}'),
                    );
                  },
                ),
        ),
      );
    } catch (e) {
      _snack('$e');
    }
  }

  Future<void> _showSessionsSheet() async {
    try {
      var list = await ref.read(_authRepoProvider).sessions();
      if (!mounted) return;
      await showModalBottomSheet<void>(
        context: context,
        builder: (ctx) => StatefulBuilder(
          builder: (ctx, setS) => SafeArea(
            child: ListView(
              shrinkWrap: true,
              padding: const EdgeInsets.all(12),
              children: [
                Padding(
                  padding: const EdgeInsets.all(8),
                  child: Text('Device Sessions (${list.length})', style: Theme.of(ctx).textTheme.titleMedium),
                ),
                for (final s in list)
                  ListTile(
                    leading: const Icon(Icons.smartphone_outlined),
                    title: Text(s['device_name']?.toString() ?? s['device_id']?.toString() ?? 'Device'),
                    subtitle: Text('${s['platform'] ?? 'unknown'} · ${s['revoked_at'] != null ? 'Revoked' : 'Active'}'),
                    trailing: s['revoked_at'] == null
                        ? TextButton(
                            onPressed: () async {
                              await ref.read(_authRepoProvider).revokeSession(s['id'].toString());
                              list = await ref.read(_authRepoProvider).sessions();
                              setS(() {});
                            },
                            child: const Text('Revoke'),
                          )
                        : null,
                  ),
              ],
            ),
          ),
        ),
      );
    } catch (e) {
      _snack('$e');
    }
  }

  Future<void> _showChangePasswordDialog() async {
    final curCtrl = TextEditingController();
    final newCtrl = TextEditingController();
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Change Password'),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            TextField(controller: curCtrl, obscureText: true, decoration: const InputDecoration(labelText: 'Current password')),
            const SizedBox(height: 10),
            TextField(controller: newCtrl, obscureText: true, decoration: const InputDecoration(labelText: 'New password (min 8 chars)')),
          ],
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
          FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Update')),
        ],
      ),
    );
    if (ok == true) {
      try {
        await ref.read(_authRepoProvider).changePassword(
              currentPassword: curCtrl.text,
              newPassword: newCtrl.text,
            );
        _snack('Password updated');
      } catch (e) {
        _snack('$e');
      }
    }
  }

  Future<void> _showExportDataDialog() async {
    try {
      final data = await ref.read(_authRepoProvider).exportData();
      if (!mounted) return;
      await showDialog<void>(
        context: context,
        builder: (ctx) => AlertDialog(
          title: const Text('Personal Data Export'),
          content: SingleChildScrollView(child: SelectableText(data.toString())),
          actions: [FilledButton(onPressed: () => Navigator.pop(ctx), child: const Text('Close'))],
        ),
      );
    } catch (e) {
      _snack('$e');
    }
  }

  Future<void> _showDeleteAccountDialog() async {
    final passCtrl = TextEditingController();
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Delete Account Permanently?'),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            const Text(
              'This permanently deletes your login credentials, revokes all device sessions, and removes personal identifiers. This cannot be undone.',
            ),
            const SizedBox(height: 12),
            TextField(
              key: const Key('delete_account_password_field'),
              controller: passCtrl,
              obscureText: true,
              decoration: const InputDecoration(labelText: 'Confirm with your password'),
            ),
          ],
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
          FilledButton(
            key: const Key('confirm_delete_account_btn'),
            style: FilledButton.styleFrom(backgroundColor: AppColors.danger),
            onPressed: () => Navigator.pop(ctx, true),
            child: const Text('Delete Account'),
          ),
        ],
      ),
    );
    if (confirmed == true && passCtrl.text.isNotEmpty) {
      try {
        await ref.read(_authRepoProvider).deleteAccount(password: passCtrl.text);
        await ref.read(authStateProvider.notifier).signOut();
        if (mounted) context.go('/welcome');
      } catch (e) {
        _snack('$e');
      }
    }
  }
}
