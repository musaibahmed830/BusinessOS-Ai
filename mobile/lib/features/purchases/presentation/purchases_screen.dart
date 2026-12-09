/// Purchases & Suppliers screen — Suppliers, Purchase Orders (Approve & Receive), Bills & Payments (SRS §4.4).
library;

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/network/phase2_models.dart';
import '../../../core/network/phase5_models.dart';
import '../../../core/providers/providers.dart';
import '../../../core/theme/app_theme.dart';
import '../../inventory/data/inventory_repository.dart';
import '../../phase5/data/phase5_repository.dart';

final _invRepoProvider = Provider<InventoryRepository>((ref) => InventoryRepository(ref.watch(apiClientProvider)));

class PurchasesScreen extends ConsumerStatefulWidget {
  const PurchasesScreen({super.key});

  @override
  ConsumerState<PurchasesScreen> createState() => _PurchasesScreenState();
}

class _PurchasesScreenState extends ConsumerState<PurchasesScreen> {
  List<Supplier> _suppliers = const [];
  List<PurchaseOrder> _orders = const [];
  List<SupplierBill> _bills = const [];
  List<Product> _products = const [];
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    Future.microtask(_load);
  }

  Future<void> _load() async {
    setState(() => _loading = true);
    try {
      final p5 = ref.read(phase5RepoProvider);
      final results = await Future.wait([
        p5.listSuppliers(),
        p5.listOrders(),
        p5.listBills(),
        ref.read(_invRepoProvider).products(),
      ]);
      if (!mounted) return;
      setState(() {
        _suppliers = results[0] as List<Supplier>;
        _orders = results[1] as List<PurchaseOrder>;
        _bills = results[2] as List<SupplierBill>;
        _products = results[3] as List<Product>;
        _loading = false;
      });
    } catch (e) {
      if (mounted) {
        setState(() => _loading = false);
        _snack('$e');
      }
    }
  }

  void _snack(String msg) {
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(msg)));
  }

  Future<void> _newSupplierDialog() async {
    final nameCtrl = TextEditingController();
    final phoneCtrl = TextEditingController();
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('New Supplier'),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            TextField(controller: nameCtrl, decoration: const InputDecoration(labelText: 'Supplier Name')),
            const SizedBox(height: 10),
            TextField(controller: phoneCtrl, decoration: const InputDecoration(labelText: 'Phone (optional)')),
          ],
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
          FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Save')),
        ],
      ),
    );
    if (ok == true && nameCtrl.text.trim().isNotEmpty) {
      try {
        await ref.read(phase5RepoProvider).createSupplier(name: nameCtrl.text.trim(), phone: phoneCtrl.text.trim());
        _load();
      } catch (e) {
        _snack('$e');
      }
    }
  }

  Future<void> _newOrderDialog() async {
    if (_suppliers.isEmpty || _products.isEmpty) {
      _snack('Add at least one supplier and product first.');
      return;
    }
    var supId = _suppliers.first.id;
    var prodId = _products.first.id;
    final qtyCtrl = TextEditingController(text: '10');
    final costCtrl = TextEditingController(text: _products.first.costPrice.toStringAsFixed(0));

    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setS) => AlertDialog(
          title: const Text('New Purchase Order'),
          content: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              DropdownButtonFormField<String>(
                value: supId,
                decoration: const InputDecoration(labelText: 'Supplier'),
                items: [for (final s in _suppliers) DropdownMenuItem(value: s.id, child: Text(s.name))],
                onChanged: (v) => setS(() => supId = v ?? supId),
              ),
              const SizedBox(height: 10),
              DropdownButtonFormField<String>(
                value: prodId,
                decoration: const InputDecoration(labelText: 'Product'),
                items: [for (final p in _products) DropdownMenuItem(value: p.id, child: Text(p.name))],
                onChanged: (v) => setS(() => prodId = v ?? prodId),
              ),
              const SizedBox(height: 10),
              TextField(controller: qtyCtrl, keyboardType: TextInputType.number, decoration: const InputDecoration(labelText: 'Quantity')),
              const SizedBox(height: 10),
              TextField(controller: costCtrl, keyboardType: TextInputType.number, decoration: const InputDecoration(labelText: 'Unit Cost')),
            ],
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
            FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Create PO')),
          ],
        ),
      ),
    );
    if (ok == true) {
      try {
        await ref.read(phase5RepoProvider).createOrder(
              supplierId: supId,
              productId: prodId,
              quantity: double.tryParse(qtyCtrl.text) ?? 1,
              unitCost: double.tryParse(costCtrl.text) ?? 0,
            );
        _load();
      } catch (e) {
        _snack('$e');
      }
    }
  }

  Future<void> _newBillDialog() async {
    if (_suppliers.isEmpty) {
      _snack('Add a supplier first.');
      return;
    }
    var supId = _suppliers.first.id;
    final totalCtrl = TextEditingController();
    final notesCtrl = TextEditingController();
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setS) => AlertDialog(
          title: const Text('Record Supplier Bill'),
          content: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              DropdownButtonFormField<String>(
                value: supId,
                decoration: const InputDecoration(labelText: 'Supplier'),
                items: [for (final s in _suppliers) DropdownMenuItem(value: s.id, child: Text(s.name))],
                onChanged: (v) => setS(() => supId = v ?? supId),
              ),
              const SizedBox(height: 10),
              TextField(controller: totalCtrl, keyboardType: TextInputType.number, decoration: const InputDecoration(labelText: 'Total Amount')),
              const SizedBox(height: 10),
              TextField(controller: notesCtrl, decoration: const InputDecoration(labelText: 'Notes (optional)')),
            ],
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
            FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Post Bill')),
          ],
        ),
      ),
    );
    final total = double.tryParse(totalCtrl.text) ?? 0;
    if (ok == true && total > 0) {
      try {
        await ref.read(phase5RepoProvider).createBill(supplierId: supId, total: total, notes: notesCtrl.text.trim());
        _load();
      } catch (e) {
        _snack('$e');
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    return DefaultTabController(
      length: 3,
      child: Scaffold(
        appBar: AppBar(
          title: const Text('Purchases & Suppliers'),
          bottom: const TabBar(
            tabs: [
              Tab(text: 'Orders'),
              Tab(text: 'Bills & Payables'),
              Tab(text: 'Suppliers'),
            ],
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
                    ListTile(leading: const Icon(Icons.assignment_add), title: const Text('New Purchase Order'), onTap: () { Navigator.pop(ctx); _newOrderDialog(); }),
                    ListTile(leading: const Icon(Icons.receipt_long), title: const Text('Record Supplier Bill'), onTap: () { Navigator.pop(ctx); _newBillDialog(); }),
                    ListTile(leading: const Icon(Icons.store_outlined), title: const Text('Add Supplier'), onTap: () { Navigator.pop(ctx); _newSupplierDialog(); }),
                  ],
                ),
              ),
            );
          },
          icon: const Icon(Icons.add),
          label: const Text('New'),
        ),
        body: _loading
            ? const Center(child: CircularProgressIndicator())
            : TabBarView(
                children: [
                  RefreshIndicator(
                    onRefresh: _load,
                    child: _orders.isEmpty
                        ? const Center(child: Text('No purchase orders yet'))
                        : ListView.builder(
                            padding: const EdgeInsets.all(12),
                            itemCount: _orders.length,
                            itemBuilder: (_, i) {
                              final o = _orders[i];
                              return Card(
                                child: ListTile(
                                  title: Text('${o.poNumber} · ${o.currencyCode} ${o.total.toStringAsFixed(2)}'),
                                  subtitle: Text('Date: ${o.orderDate} · Status: ${o.status}'),
                                  trailing: Wrap(
                                    spacing: 6,
                                    children: [
                                      if (o.status == 'draft')
                                        OutlinedButton(
                                          onPressed: () async {
                                            try {
                                              await ref.read(phase5RepoProvider).approveOrder(o.id);
                                              _load();
                                            } catch (e) {
                                              _snack('$e');
                                            }
                                          },
                                          child: const Text('Approve'),
                                        ),
                                      if (o.status == 'approved' || o.status == 'partially_received')
                                        FilledButton.tonal(
                                          onPressed: () async {
                                            try {
                                              await ref.read(phase5RepoProvider).receiveOrder(o.id);
                                              _snack('Stock received into warehouse');
                                              _load();
                                            } catch (e) {
                                              _snack('$e');
                                            }
                                          },
                                          child: const Text('Receive'),
                                        ),
                                    ],
                                  ),
                                ),
                              );
                            },
                          ),
                  ),
                  RefreshIndicator(
                    onRefresh: _load,
                    child: _bills.isEmpty
                        ? const Center(child: Text('No supplier bills yet'))
                        : ListView.builder(
                            padding: const EdgeInsets.all(12),
                            itemCount: _bills.length,
                            itemBuilder: (_, i) {
                              final b = _bills[i];
                              return Card(
                                child: ListTile(
                                  title: Text('${b.billNumber} · ${b.currencyCode} ${b.total.toStringAsFixed(2)}'),
                                  subtitle: Text('Due: ${b.currencyCode} ${b.balanceDue.toStringAsFixed(2)} · ${b.status}'),
                                  trailing: b.balanceDue > 0
                                      ? FilledButton.tonal(
                                          onPressed: () async {
                                            try {
                                              await ref.read(phase5RepoProvider).payBill(b.id, amount: b.balanceDue);
                                              _snack('Supplier bill paid');
                                              _load();
                                            } catch (e) {
                                              _snack('$e');
                                            }
                                          },
                                          child: const Text('Pay'),
                                        )
                                      : const Icon(Icons.check_circle, color: AppColors.success),
                                ),
                              );
                            },
                          ),
                  ),
                  RefreshIndicator(
                    onRefresh: _load,
                    child: _suppliers.isEmpty
                        ? const Center(child: Text('No suppliers yet'))
                        : ListView.builder(
                            padding: const EdgeInsets.all(12),
                            itemCount: _suppliers.length,
                            itemBuilder: (_, i) {
                              final s = _suppliers[i];
                              return Card(
                                child: ListTile(
                                  leading: const CircleAvatar(child: Icon(Icons.local_shipping_outlined)),
                                  title: Text(s.name),
                                  subtitle: Text('${s.phone ?? 'No phone'} · Terms: ${s.paymentTermsDays}d'),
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
