/// Sales Invoices list & detail (payments + returns/refunds) — Phase 2 (SRS §4.3).
library;

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/network/phase2_models.dart';
import '../../../core/providers/providers.dart';
import '../../../core/theme/app_theme.dart';
import '../../tenancy/data/tenancy_repository.dart';
import '../data/sales_repository.dart';

final _salesRepoProvider = Provider<SalesRepository>(
  (ref) => SalesRepository(ref.watch(apiClientProvider)),
);
final _tenancyRepoProvider = Provider<TenancyRepository>(
  (ref) => TenancyRepository(ref.watch(apiClientProvider)),
);

class InvoicesScreen extends ConsumerStatefulWidget {
  const InvoicesScreen({super.key});

  @override
  ConsumerState<InvoicesScreen> createState() => _InvoicesScreenState();
}

class _InvoicesScreenState extends ConsumerState<InvoicesScreen> {
  bool _loading = true;
  String? _error;
  List<SalesInvoice> _invoices = const [];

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
      _invoices = await ref.read(_salesRepoProvider).invoices();
    } catch (e) {
      _error = '$e';
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Sales & Invoices')),
      floatingActionButton: FloatingActionButton.extended(
        onPressed: () async {
          await context.push('/sales/pos');
          await _load();
        },
        icon: const Icon(Icons.point_of_sale),
        label: const Text('New sale'),
      ),
      body: _loading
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
              : _invoices.isEmpty
                  ? const Center(child: Text('No sales yet. Tap "New sale" to create a POS receipt.'))
                  : RefreshIndicator(
                      onRefresh: _load,
                      child: ListView.separated(
                        padding: const EdgeInsets.fromLTRB(16, 12, 16, 88),
                        itemCount: _invoices.length,
                        separatorBuilder: (_, __) => const SizedBox(height: 8),
                        itemBuilder: (_, i) {
                          final inv = _invoices[i];
                          return Card(
                            child: ListTile(
                              title: Text(inv.invoiceNumber),
                              subtitle: Text(
                                'Status: ${inv.status} · Paid ${inv.currencyCode} ${inv.paidAmount.toStringAsFixed(2)}',
                              ),
                              trailing: Text(
                                '${inv.currencyCode} ${inv.totalAmount.toStringAsFixed(2)}',
                                style: Theme.of(context).textTheme.titleMedium,
                              ),
                              onTap: () async {
                                await context.push('/sales/invoices/${inv.id}');
                                await _load();
                              },
                            ),
                          );
                        },
                      ),
                    ),
    );
  }
}

class InvoiceDetailScreen extends ConsumerStatefulWidget {
  const InvoiceDetailScreen({super.key, required this.invoiceId});

  final String invoiceId;

  @override
  ConsumerState<InvoiceDetailScreen> createState() => _InvoiceDetailScreenState();
}

class _InvoiceDetailScreenState extends ConsumerState<InvoiceDetailScreen> {
  bool _loading = true;
  String? _error;
  SalesInvoice? _invoice;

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
      _invoice = await ref.read(_salesRepoProvider).getInvoice(widget.invoiceId);
    } catch (e) {
      _error = '$e';
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _openPaymentDialog(SalesInvoice inv) async {
    String method = 'cash';
    final amountCtrl = TextEditingController(text: inv.balanceDue.toStringAsFixed(2));
    final refCtrl = TextEditingController();

    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setLocal) => AlertDialog(
          title: const Text('Record payment'),
          content: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              DropdownButtonFormField<String>(
                value: method,
                decoration: const InputDecoration(labelText: 'Method'),
                items: const [
                  DropdownMenuItem(value: 'cash', child: Text('Cash')),
                  DropdownMenuItem(value: 'card', child: Text('Card')),
                  DropdownMenuItem(value: 'bank_transfer', child: Text('Bank transfer')),
                  DropdownMenuItem(value: 'mobile_wallet', child: Text('Mobile wallet')),
                ],
                onChanged: (v) => setLocal(() => method = v ?? 'cash'),
              ),
              const SizedBox(height: 10),
              TextField(
                controller: amountCtrl,
                decoration: const InputDecoration(labelText: 'Amount'),
                keyboardType: const TextInputType.numberWithOptions(decimal: true),
              ),
              const SizedBox(height: 10),
              TextField(
                controller: refCtrl,
                decoration: const InputDecoration(labelText: 'Reference (optional)'),
              ),
            ],
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
            FilledButton(
              onPressed: () async {
                final amt = double.tryParse(amountCtrl.text) ?? 0;
                if (amt <= 0) return;
                try {
                  await ref.read(_salesRepoProvider).addPayment(
                        inv.id,
                        method: method,
                        amount: amt,
                        reference: refCtrl.text.trim(),
                      );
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
      ),
    );
    if (ok == true) await _load();
  }

  Future<void> _openReturnDialog(SalesInvoice inv) async {
    final returnable = inv.lines.where((l) => l.remainingReturnable > 0).toList();
    if (returnable.isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('No returnable items left on this invoice')),
      );
      return;
    }
    String selectedLineId = returnable.first.id;
    final qtyCtrl = TextEditingController(
      text: returnable.first.remainingReturnable.toStringAsFixed(0),
    );
    String reason = 'customer_changed_mind';
    bool restock = true;

    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setLocal) => AlertDialog(
          title: const Text('Return / Refund'),
          content: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              DropdownButtonFormField<String>(
                value: selectedLineId,
                decoration: const InputDecoration(labelText: 'Item'),
                items: returnable
                    .map((l) => DropdownMenuItem(
                          value: l.id,
                          child: Text('${l.itemName} (max ${l.remainingReturnable.toStringAsFixed(0)})'),
                        ))
                    .toList(),
                onChanged: (v) {
                  if (v == null) return;
                  final line = returnable.firstWhere((e) => e.id == v);
                  setLocal(() {
                    selectedLineId = v;
                    qtyCtrl.text = line.remainingReturnable.toStringAsFixed(0);
                  });
                },
              ),
              const SizedBox(height: 10),
              TextField(
                controller: qtyCtrl,
                decoration: const InputDecoration(labelText: 'Return quantity'),
                keyboardType: const TextInputType.numberWithOptions(decimal: true),
              ),
              const SizedBox(height: 10),
              DropdownButtonFormField<String>(
                value: reason,
                decoration: const InputDecoration(labelText: 'Reason'),
                items: const [
                  DropdownMenuItem(value: 'customer_changed_mind', child: Text('Customer changed mind')),
                  DropdownMenuItem(value: 'damaged', child: Text('Damaged / defective')),
                  DropdownMenuItem(value: 'wrong_item', child: Text('Wrong item')),
                ],
                onChanged: (v) => setLocal(() => reason = v ?? 'customer_changed_mind'),
              ),
              CheckboxListTile(
                contentPadding: EdgeInsets.zero,
                title: const Text('Restock to warehouse'),
                value: restock,
                onChanged: (v) => setLocal(() => restock = v ?? true),
              ),
            ],
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
            FilledButton(
              onPressed: () async {
                final qty = double.tryParse(qtyCtrl.text) ?? 0;
                if (qty <= 0) return;
                try {
                  await ref.read(_salesRepoProvider).createReturn(
                    inv.id,
                    reasonCode: reason,
                    restock: restock,
                    lines: [
                      {'invoice_line_id': selectedLineId, 'quantity': qty.toStringAsFixed(4)}
                    ],
                  );
                  if (ctx.mounted) Navigator.pop(ctx, true);
                } catch (e) {
                  if (ctx.mounted) {
                    ScaffoldMessenger.of(ctx).showSnackBar(SnackBar(content: Text('$e')));
                  }
                }
              },
              child: const Text('Confirm refund'),
            ),
          ],
        ),
      ),
    );
    if (ok == true) await _load();
  }

  @override
  Widget build(BuildContext context) {
    final inv = _invoice;
    return Scaffold(
      appBar: AppBar(title: Text(inv?.invoiceNumber ?? 'Invoice')),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : _error != null || inv == null
              ? Center(child: Text(_error ?? 'Not found'))
              : ListView(
                  padding: const EdgeInsets.all(16),
                  children: [
                    Card(
                      child: Padding(
                        padding: const EdgeInsets.all(16),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text('Status: ${inv.status}',
                                style: Theme.of(context).textTheme.titleMedium),
                            const SizedBox(height: 8),
                            Text('Subtotal: ${inv.currencyCode} ${inv.subtotal.toStringAsFixed(2)}'),
                            Text('Tax: ${inv.currencyCode} ${inv.taxAmount.toStringAsFixed(2)}'),
                            if (inv.discountAmount > 0)
                              Text(
                                  'Discount: -${inv.currencyCode} ${inv.discountAmount.toStringAsFixed(2)}'),
                            const Divider(),
                            Text(
                              'Total: ${inv.currencyCode} ${inv.totalAmount.toStringAsFixed(2)}',
                              style: Theme.of(context).textTheme.titleLarge,
                            ),
                            Text('Paid: ${inv.currencyCode} ${inv.paidAmount.toStringAsFixed(2)}'),
                            if (inv.balanceDue > 0)
                              Text(
                                'Balance due: ${inv.currencyCode} ${inv.balanceDue.toStringAsFixed(2)}',
                                style: const TextStyle(color: AppColors.warning),
                              ),
                            if (inv.refundedAmount > 0)
                              Text(
                                'Refunded: ${inv.currencyCode} ${inv.refundedAmount.toStringAsFixed(2)}',
                                style: const TextStyle(color: AppColors.danger),
                              ),
                          ],
                        ),
                      ),
                    ),
                    const SizedBox(height: 16),
                    Text('Items', style: Theme.of(context).textTheme.titleMedium),
                    const SizedBox(height: 8),
                    for (final l in inv.lines)
                      Card(
                        child: ListTile(
                          title: Text(l.itemName),
                          subtitle: Text(
                            '${l.quantity.toStringAsFixed(1)} × ${l.unitPrice.toStringAsFixed(2)}'
                            '${l.returnedQuantity > 0 ? ' · Returned: ${l.returnedQuantity.toStringAsFixed(1)}' : ''}',
                          ),
                          trailing: Text(l.lineTotal.toStringAsFixed(2)),
                        ),
                      ),
                    const SizedBox(height: 16),
                    Row(
                      children: [
                        if (inv.status != 'voided' && inv.balanceDue > 0)
                          Expanded(
                            child: FilledButton.icon(
                              onPressed: () => _openPaymentDialog(inv),
                              icon: const Icon(Icons.payments_outlined),
                              label: const Text('Add payment'),
                            ),
                          ),
                        if (inv.status != 'voided' && inv.balanceDue > 0 && inv.eligibleRefund > 0)
                          const SizedBox(width: 12),
                        if (inv.status != 'voided' && inv.eligibleRefund > 0)
                          Expanded(
                            child: OutlinedButton.icon(
                              onPressed: () => _openReturnDialog(inv),
                              icon: const Icon(Icons.assignment_return_outlined),
                              label: const Text('Return / Refund'),
                            ),
                          ),
                      ],
                    ),
                    if (inv.status != 'voided' && inv.refundedAmount == 0) ...[
                      const SizedBox(height: 12),
                      OutlinedButton.icon(
                        style: OutlinedButton.styleFrom(foregroundColor: AppColors.danger),
                        onPressed: () => _voidInvoice(inv),
                        icon: const Icon(Icons.block_outlined),
                        label: const Text('Void invoice'),
                      ),
                    ],
                  ],
                ),
    );
  }

  Future<void> _voidInvoice(SalesInvoice inv) async {
    final reasonCtrl = TextEditingController(text: 'Cancelled');
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text('Void ${inv.invoiceNumber}?'),
        content: TextField(
          controller: reasonCtrl,
          decoration: const InputDecoration(labelText: 'Reason'),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
          FilledButton(
            style: FilledButton.styleFrom(backgroundColor: AppColors.danger),
            onPressed: () async {
              try {
                await ref
                    .read(_salesRepoProvider)
                    .voidInvoice(inv.id, reason: reasonCtrl.text.trim());
                if (ctx.mounted) Navigator.pop(ctx, true);
              } catch (e) {
                if (ctx.mounted) {
                  ScaffoldMessenger.of(ctx).showSnackBar(SnackBar(content: Text('$e')));
                }
              }
            },
            child: const Text('Void'),
          ),
        ],
      ),
    );
    if (ok == true) await _load();
  }
}
