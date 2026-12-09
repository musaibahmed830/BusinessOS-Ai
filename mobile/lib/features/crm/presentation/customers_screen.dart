/// Customers & CRM Leads screen — Customer Directory, Timeline, Leads & Pipeline (SRS §4.7).
library;

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/network/phase2_models.dart';
import '../../../core/network/phase5_models.dart';
import '../../../core/providers/providers.dart';
import '../../phase5/data/phase5_repository.dart';
import '../../tenancy/data/tenancy_repository.dart';
import '../data/customers_repository.dart';

final _custRepoProvider = Provider<CustomersRepository>(
  (ref) => CustomersRepository(ref.watch(apiClientProvider)),
);
final _tenancyRepoProvider = Provider<TenancyRepository>(
  (ref) => TenancyRepository(ref.watch(apiClientProvider)),
);

class CustomersScreen extends ConsumerStatefulWidget {
  const CustomersScreen({super.key});

  @override
  ConsumerState<CustomersScreen> createState() => _CustomersScreenState();
}

class _CustomersScreenState extends ConsumerState<CustomersScreen> {
  bool _loading = true;
  String? _error;
  String _search = '';
  List<Customer> _customers = const [];
  List<CRMLead> _leads = const [];

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      var bizId = ref.read(activeBusinessProvider);
      if (bizId == null) {
        final list = await ref.read(_tenancyRepoProvider).myBusinesses();
        if (list.isNotEmpty) {
          bizId = list.first.business.id;
          await ref.read(activeBusinessProvider.notifier).set(bizId);
        }
      }
      _customers = await ref.read(_custRepoProvider).list(query: _search);
      try {
        _leads = await ref.read(phase5RepoProvider).listLeads();
      } catch (_) {
        _leads = const [];
      }
    } catch (e) {
      _error = '$e';
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _openCustomerDialog({Customer? existing}) async {
    final nameCtrl = TextEditingController(text: existing?.name ?? '');
    final phoneCtrl = TextEditingController(text: existing?.phone ?? '');
    final emailCtrl = TextEditingController(text: existing?.email ?? '');
    final addressCtrl = TextEditingController(text: existing?.address ?? '');
    final creditCtrl = TextEditingController(
      text: existing != null ? existing.creditLimit.toStringAsFixed(0) : '0',
    );
    final formKey = GlobalKey<FormState>();

    final saved = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(existing == null ? 'New customer' : 'Edit customer'),
        content: SingleChildScrollView(
          child: Form(
            key: formKey,
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                TextFormField(
                  controller: nameCtrl,
                  decoration: const InputDecoration(labelText: 'Customer name'),
                  validator: (v) => (v == null || v.trim().isEmpty) ? 'Required' : null,
                ),
                const SizedBox(height: 10),
                TextFormField(
                  controller: phoneCtrl,
                  decoration: const InputDecoration(labelText: 'Phone (optional)'),
                  keyboardType: TextInputType.phone,
                ),
                if (existing == null) ...[
                  const SizedBox(height: 10),
                  TextFormField(
                    controller: emailCtrl,
                    decoration: const InputDecoration(labelText: 'Email (optional)'),
                    keyboardType: TextInputType.emailAddress,
                  ),
                ],
                const SizedBox(height: 10),
                TextFormField(
                  controller: addressCtrl,
                  decoration: const InputDecoration(labelText: 'Address (optional)'),
                ),
                const SizedBox(height: 10),
                TextFormField(
                  controller: creditCtrl,
                  decoration: const InputDecoration(labelText: 'Credit limit'),
                  keyboardType: const TextInputType.numberWithOptions(decimal: true),
                ),
              ],
            ),
          ),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
          FilledButton(
            onPressed: () async {
              if (!formKey.currentState!.validate()) return;
              try {
                final repo = ref.read(_custRepoProvider);
                if (existing == null) {
                  await repo.create(
                    name: nameCtrl.text.trim(),
                    phone: phoneCtrl.text.trim(),
                    email: emailCtrl.text.trim(),
                    address: addressCtrl.text.trim(),
                    creditLimit: double.tryParse(creditCtrl.text) ?? 0,
                  );
                } else {
                  await repo.update(
                    existing.id,
                    name: nameCtrl.text.trim(),
                    phone: phoneCtrl.text.trim(),
                    address: addressCtrl.text.trim(),
                    creditLimit: double.tryParse(creditCtrl.text),
                  );
                }
                if (ctx.mounted) Navigator.pop(ctx, true);
              } catch (e) {
                if (ctx.mounted) {
                  ScaffoldMessenger.of(ctx).showSnackBar(SnackBar(content: Text('$e')));
                }
              }
            },
            child: const Text('Save'),
          ),
        ],
      ),
    );
    if (saved == true) await _load();
  }

  Future<void> _openLeadDialog() async {
    final titleCtrl = TextEditingController();
    final contactCtrl = TextEditingController();
    final phoneCtrl = TextEditingController();
    final valCtrl = TextEditingController(text: '0');

    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('New CRM Lead'),
        content: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              TextField(controller: titleCtrl, decoration: const InputDecoration(labelText: 'Lead / Deal Title')),
              const SizedBox(height: 10),
              TextField(controller: contactCtrl, decoration: const InputDecoration(labelText: 'Contact Name')),
              const SizedBox(height: 10),
              TextField(controller: phoneCtrl, decoration: const InputDecoration(labelText: 'Phone (optional)')),
              const SizedBox(height: 10),
              TextField(controller: valCtrl, keyboardType: TextInputType.number, decoration: const InputDecoration(labelText: 'Expected Value')),
            ],
          ),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
          FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Create Lead')),
        ],
      ),
    );
    if (ok == true && titleCtrl.text.trim().isNotEmpty && contactCtrl.text.trim().isNotEmpty) {
      await ref.read(phase5RepoProvider).createLead(
            title: titleCtrl.text.trim(),
            contactName: contactCtrl.text.trim(),
            phone: phoneCtrl.text.trim(),
            expectedValue: double.tryParse(valCtrl.text) ?? 0,
          );
      _load();
    }
  }

  @override
  Widget build(BuildContext context) {
    return DefaultTabController(
      length: 2,
      child: Scaffold(
        appBar: AppBar(
          title: const Text('Customers & CRM'),
          bottom: const TabBar(
            tabs: [Tab(text: 'Customers'), Tab(text: 'Leads Pipeline')],
          ),
        ),
        floatingActionButton: FloatingActionButton.extended(
          onPressed: () {
            showModalBottomSheet<void>(
              context: context,
              builder: (ctx) => SafeArea(
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    ListTile(
                      leading: const Icon(Icons.person_add),
                      title: const Text('Add customer'),
                      onTap: () {
                        Navigator.pop(ctx);
                        _openCustomerDialog();
                      },
                    ),
                    ListTile(
                      leading: const Icon(Icons.trending_up),
                      title: const Text('Add CRM lead'),
                      onTap: () {
                        Navigator.pop(ctx);
                        _openLeadDialog();
                      },
                    ),
                  ],
                ),
              ),
            );
          },
          icon: const Icon(Icons.add),
          label: const Text('Add'),
        ),
        body: TabBarView(
          children: [
            Column(
              children: [
                Padding(
                  padding: const EdgeInsets.fromLTRB(16, 12, 16, 4),
                  child: TextField(
                    decoration: const InputDecoration(
                      prefixIcon: Icon(Icons.search),
                      hintText: 'Search by name, phone, email',
                    ),
                    onChanged: (v) => _search = v,
                    onSubmitted: (_) => _load(),
                  ),
                ),
                Expanded(
                  child: _loading
                      ? const Center(child: CircularProgressIndicator())
                      : _error != null
                          ? Center(
                              child: Column(
                                mainAxisSize: MainAxisSize.min,
                                children: [
                                  Text(_error!),
                                  const SizedBox(height: 12),
                                  FilledButton(onPressed: _load, child: const Text('Retry')),
                                ],
                              ),
                            )
                          : _customers.isEmpty
                              ? const Center(child: Text('No customers yet. Tap "Add".'))
                              : RefreshIndicator(
                                  onRefresh: _load,
                                  child: ListView.separated(
                                    padding: const EdgeInsets.fromLTRB(16, 8, 16, 88),
                                    itemCount: _customers.length,
                                    separatorBuilder: (_, __) => const SizedBox(height: 8),
                                    itemBuilder: (_, i) {
                                      final c = _customers[i];
                                      return Card(
                                        child: ListTile(
                                          leading: const CircleAvatar(child: Icon(Icons.person_outline)),
                                          title: Text(c.name),
                                          subtitle: Text(c.phone ?? c.email ?? 'No contact info'),
                                          trailing: c.creditLimit > 0
                                              ? Text('Limit: ${c.creditLimit.toStringAsFixed(0)}')
                                              : null,
                                          onTap: () => _openCustomerDialog(existing: c),
                                        ),
                                      );
                                    },
                                  ),
                                ),
                ),
              ],
            ),
            RefreshIndicator(
              onRefresh: _load,
              child: _leads.isEmpty
                  ? const Center(child: Text('No CRM leads yet'))
                  : ListView.builder(
                      padding: const EdgeInsets.fromLTRB(16, 12, 16, 88),
                      itemCount: _leads.length,
                      itemBuilder: (_, i) {
                        final ld = _leads[i];
                        return Card(
                          child: ListTile(
                            title: Text(ld.title),
                            subtitle: Text('${ld.contactName} · Stage: ${ld.stage} · Est: ${ld.expectedValue.toStringAsFixed(0)}'),
                            trailing: ld.customerId == null
                                ? FilledButton.tonal(
                                    onPressed: () async {
                                      await ref.read(phase5RepoProvider).convertLead(ld.id);
                                      _load();
                                    },
                                    child: const Text('Convert'),
                                  )
                                : const Chip(label: Text('Won')),
                          ),
                        );
                      },
                    ),
            ),
          ],
        ),
      ),
    );
  }
}
