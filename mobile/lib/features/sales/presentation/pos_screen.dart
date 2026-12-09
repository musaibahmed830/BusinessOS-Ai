/// Point of Sale (POS) & Quick Invoice checkout (SRS §4.3, §15.3 idempotent checkout).
library;

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/network/api_models.dart';
import '../../../core/network/phase2_models.dart';
import '../../../core/providers/providers.dart';
import '../../../core/theme/app_theme.dart';
import '../../crm/data/customers_repository.dart';
import '../../inventory/data/inventory_repository.dart';
import '../../tenancy/data/tenancy_repository.dart';
import '../data/sales_repository.dart';

final _invRepoProvider = Provider<InventoryRepository>(
  (ref) => InventoryRepository(ref.watch(apiClientProvider)),
);
final _custRepoProvider = Provider<CustomersRepository>(
  (ref) => CustomersRepository(ref.watch(apiClientProvider)),
);
final _salesRepoProvider = Provider<SalesRepository>(
  (ref) => SalesRepository(ref.watch(apiClientProvider)),
);
final _tenancyRepoProvider = Provider<TenancyRepository>(
  (ref) => TenancyRepository(ref.watch(apiClientProvider)),
);

class _CartItem {
  _CartItem(this.product);
  final Product product;
  double quantity = 1;

  double get lineSubtotal => product.salePrice * quantity;
  double get lineTax => lineSubtotal * (product.taxRate / 100.0);
  double get lineTotal => lineSubtotal + lineTax;
}

class PosScreen extends ConsumerStatefulWidget {
  const PosScreen({super.key});

  @override
  ConsumerState<PosScreen> createState() => _PosScreenState();
}

class _PosScreenState extends ConsumerState<PosScreen> {
  bool _loading = true;
  bool _submitting = false;
  String? _error;
  String _search = '';

  List<Product> _products = const [];
  List<Customer> _customers = const [];
  List<Warehouse> _warehouses = const [];
  final Map<String, _CartItem> _cart = {};

  String? _selectedCustomerId;
  String? _selectedWarehouseId;
  final _discountCtrl = TextEditingController(text: '0');
  String _checkoutKey = newIdempotencyKey('pos');

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void dispose() {
    _discountCtrl.dispose();
    super.dispose();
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
      if (bizId == null) throw StateError('Create or select a business first');

      final results = await Future.wait([
        ref.read(_invRepoProvider).products(),
        ref.read(_custRepoProvider).list(),
        ref.read(_tenancyRepoProvider).warehouses(bizId),
      ]);
      _products = results[0] as List<Product>;
      _customers = results[1] as List<Customer>;
      _warehouses = results[2] as List<Warehouse>;
      if (_selectedWarehouseId == null && _warehouses.isNotEmpty) {
        _selectedWarehouseId = _warehouses.first.id;
      }
    } catch (e) {
      _error = '$e';
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  double get _cartSubtotal => _cart.values.fold(0.0, (s, item) => s + item.lineSubtotal);
  double get _cartTax => _cart.values.fold(0.0, (s, item) => s + item.lineTax);
  double get _discount => double.tryParse(_discountCtrl.text) ?? 0.0;
  double get _cartTotal => (_cartSubtotal + _cartTax - _discount).clamp(0.0, double.infinity);

  void _addToCart(Product p) {
    setState(() {
      final existing = _cart[p.id];
      if (existing != null) {
        existing.quantity += 1;
      } else {
        _cart[p.id] = _CartItem(p);
      }
      _checkoutKey = newIdempotencyKey('pos');
    });
  }

  void _updateQty(String productId, double delta) {
    setState(() {
      final item = _cart[productId];
      if (item == null) return;
      item.quantity += delta;
      if (item.quantity <= 0) {
        _cart.remove(productId);
      }
      _checkoutKey = newIdempotencyKey('pos');
    });
  }

  Future<void> _openCheckoutSheet() async {
    if (_cart.isEmpty) return;
    final splitPayments = <({String method, TextEditingController amountCtrl})>[
      (method: 'cash', amountCtrl: TextEditingController(text: _cartTotal.toStringAsFixed(2))),
    ];

    final created = await showModalBottomSheet<SalesInvoice>(
      context: context,
      isScrollControlled: true,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setSheet) {
          final total = _cartTotal;
          final paidTotal = splitPayments.fold<double>(
            0.0,
            (sum, p) => p.method == 'credit' ? sum : sum + (double.tryParse(p.amountCtrl.text) ?? 0.0),
          );
          final remaining = (total - paidTotal).clamp(0.0, total);
          return Padding(
            padding: EdgeInsets.fromLTRB(
              20,
              20,
              20,
              MediaQuery.of(ctx).viewInsets.bottom + 24,
            ),
            child: SingleChildScrollView(
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Text('Checkout · ${total.toStringAsFixed(2)}',
                      style: Theme.of(ctx).textTheme.titleLarge),
                  const SizedBox(height: 12),
                  DropdownButtonFormField<String?>(
                    value: _selectedCustomerId,
                    decoration: const InputDecoration(labelText: 'Customer'),
                    items: [
                      const DropdownMenuItem<String?>(value: null, child: Text('Walk-in customer')),
                      ..._customers.map(
                        (c) => DropdownMenuItem<String?>(value: c.id, child: Text(c.name)),
                      ),
                    ],
                    onChanged: (v) => setSheet(() => _selectedCustomerId = v),
                  ),
                  if (_warehouses.isNotEmpty) ...[
                    const SizedBox(height: 10),
                    DropdownButtonFormField<String>(
                      value: _selectedWarehouseId,
                      decoration: const InputDecoration(labelText: 'Warehouse'),
                      items: _warehouses
                          .map((w) => DropdownMenuItem(value: w.id, child: Text(w.name)))
                          .toList(),
                      onChanged: (v) => setSheet(() => _selectedWarehouseId = v),
                    ),
                  ],
                  const SizedBox(height: 10),
                  TextField(
                    controller: _discountCtrl,
                    decoration: const InputDecoration(labelText: 'Invoice discount'),
                    keyboardType: const TextInputType.numberWithOptions(decimal: true),
                    onChanged: (_) => setSheet(() {
                      if (splitPayments.length == 1 && splitPayments.first.method != 'credit') {
                        splitPayments.first.amountCtrl.text = _cartTotal.toStringAsFixed(2);
                      }
                    }),
                  ),
                  const SizedBox(height: 12),
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      Text('Payments (split supported)',
                          style: Theme.of(ctx).textTheme.titleSmall),
                      TextButton.icon(
                        onPressed: () => setSheet(() {
                          splitPayments.add((
                            method: 'card',
                            amountCtrl: TextEditingController(
                              text: remaining > 0 ? remaining.toStringAsFixed(2) : '0',
                            ),
                          ));
                        }),
                        icon: const Icon(Icons.add, size: 18),
                        label: const Text('Split'),
                      ),
                    ],
                  ),
                  for (var idx = 0; idx < splitPayments.length; idx++) ...[
                    const SizedBox(height: 8),
                    Row(
                      children: [
                        Expanded(
                          flex: 3,
                          child: DropdownButtonFormField<String>(
                            value: splitPayments[idx].method,
                            decoration: const InputDecoration(labelText: 'Method'),
                            items: const [
                              DropdownMenuItem(value: 'cash', child: Text('Cash')),
                              DropdownMenuItem(value: 'card', child: Text('Card')),
                              DropdownMenuItem(value: 'bank_transfer', child: Text('Bank')),
                              DropdownMenuItem(value: 'mobile_wallet', child: Text('Wallet')),
                              DropdownMenuItem(value: 'credit', child: Text('Credit')),
                            ],
                            onChanged: (v) => setSheet(() {
                              final next = v ?? 'cash';
                              splitPayments[idx] = (
                                method: next,
                                amountCtrl: splitPayments[idx].amountCtrl,
                              );
                              if (next == 'credit') {
                                splitPayments[idx].amountCtrl.text = '0';
                              }
                            }),
                          ),
                        ),
                        const SizedBox(width: 8),
                        Expanded(
                          flex: 2,
                          child: TextField(
                            controller: splitPayments[idx].amountCtrl,
                            enabled: splitPayments[idx].method != 'credit',
                            decoration: const InputDecoration(labelText: 'Amount'),
                            keyboardType: const TextInputType.numberWithOptions(decimal: true),
                            onChanged: (_) => setSheet(() {}),
                          ),
                        ),
                        if (splitPayments.length > 1)
                          IconButton(
                            icon: const Icon(Icons.close),
                            onPressed: () => setSheet(() => splitPayments.removeAt(idx)),
                          ),
                      ],
                    ),
                  ],
                  const SizedBox(height: 8),
                  Text(
                    'Paying: ${paidTotal.toStringAsFixed(2)} · Credit/Due: ${remaining.toStringAsFixed(2)}',
                    style: Theme.of(ctx).textTheme.bodySmall,
                  ),
                  const SizedBox(height: 16),
                  FilledButton(
                    onPressed: _submitting
                        ? null
                        : () async {
                            setSheet(() => _submitting = true);
                            try {
                              final lines = _cart.values
                                  .map((item) => {
                                        'product_id': item.product.id,
                                        'quantity': item.quantity.toStringAsFixed(4),
                                      })
                                  .toList();
                              final payments = <Map<String, dynamic>>[];
                              for (final p in splitPayments) {
                                if (p.method == 'credit') continue;
                                final amt = double.tryParse(p.amountCtrl.text) ?? 0.0;
                                if (amt > 0) {
                                  payments.add({
                                    'method': p.method,
                                    'amount': amt.toStringAsFixed(4),
                                  });
                                }
                              }

                              final inv = await ref.read(_salesRepoProvider).createInvoice(
                                    warehouseId: _selectedWarehouseId,
                                    customerId: _selectedCustomerId,
                                    invoiceType: 'pos_receipt',
                                    discountAmount: _discount,
                                    lines: lines,
                                    payments: payments,
                                    idempotencyKey: _checkoutKey,
                                  );
                              if (ctx.mounted) Navigator.pop(ctx, inv);
                            } catch (e) {
                              if (ctx.mounted) {
                                ScaffoldMessenger.of(ctx).showSnackBar(
                                  SnackBar(content: Text('$e')),
                                );
                              }
                            } finally {
                              if (ctx.mounted) setSheet(() => _submitting = false);
                            }
                          },
                    child: _submitting
                        ? const SizedBox(
                            height: 20,
                            width: 20,
                            child: CircularProgressIndicator(strokeWidth: 2),
                          )
                        : const Text('Complete sale'),
                  ),
                ],
              ),
            ),
          );
        },
      ),
    );

    if (created != null && mounted) {
      setState(() {
        _cart.clear();
        _discountCtrl.text = '0';
        _checkoutKey = newIdempotencyKey('pos');
      });
      await showDialog<void>(
        context: context,
        builder: (ctx) => AlertDialog(
          title: Text('Sale recorded · ${created.invoiceNumber}'),
          content: Text(
            'Total: ${created.currencyCode} ${created.totalAmount.toStringAsFixed(2)}\n'
            'Paid: ${created.currencyCode} ${created.paidAmount.toStringAsFixed(2)}\n'
            'Status: ${created.status}',
          ),
          actions: [
            TextButton(
              onPressed: () {
                Navigator.pop(ctx);
                context.push('/sales/invoices/${created.id}');
              },
              child: const Text('View receipt'),
            ),
            FilledButton(
              onPressed: () => Navigator.pop(ctx),
              child: const Text('New sale'),
            ),
          ],
        ),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    final filtered = _search.trim().isEmpty
        ? _products
        : _products
            .where((p) =>
                p.name.toLowerCase().contains(_search.toLowerCase()) ||
                (p.sku?.toLowerCase().contains(_search.toLowerCase()) ?? false))
            .toList();

    return Scaffold(
      appBar: AppBar(
        title: const Text('POS / New Sale'),
        actions: [
          IconButton(
            icon: const Icon(Icons.receipt_long_outlined),
            tooltip: 'Invoices',
            onPressed: () => context.push('/sales/invoices'),
          ),
        ],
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
              : Column(
                  children: [
                    Padding(
                      padding: const EdgeInsets.fromLTRB(16, 12, 16, 4),
                      child: TextField(
                        decoration: const InputDecoration(
                          prefixIcon: Icon(Icons.search),
                          hintText: 'Search products to add',
                        ),
                        onChanged: (v) => setState(() => _search = v),
                      ),
                    ),
                    Expanded(
                      child: filtered.isEmpty
                          ? Center(
                              child: Column(
                                mainAxisSize: MainAxisSize.min,
                                children: [
                                  const Text('No products found'),
                                  const SizedBox(height: 8),
                                  TextButton(
                                    onPressed: () => context.push('/inventory'),
                                    child: const Text('Add products in Inventory'),
                                  ),
                                ],
                              ),
                            )
                          : ListView.separated(
                              padding: const EdgeInsets.all(16),
                              itemCount: filtered.length,
                              separatorBuilder: (_, __) => const SizedBox(height: 8),
                              itemBuilder: (_, i) {
                                final p = filtered[i];
                                final inCart = _cart[p.id];
                                return Card(
                                  child: ListTile(
                                    title: Text(p.name),
                                    subtitle: Text(
                                      'Price: ${p.salePrice.toStringAsFixed(2)}${p.taxRate > 0 ? ' · Tax ${p.taxRate.toStringAsFixed(0)}%' : ''}',
                                    ),
                                    trailing: inCart == null
                                        ? IconButton(
                                            icon: const Icon(Icons.add_circle_outline,
                                                color: AppColors.primary),
                                            onPressed: () => _addToCart(p),
                                          )
                                        : Row(
                                            mainAxisSize: MainAxisSize.min,
                                            children: [
                                              IconButton(
                                                icon: const Icon(Icons.remove_circle_outline),
                                                onPressed: () => _updateQty(p.id, -1),
                                              ),
                                              Text(inCart.quantity.toStringAsFixed(0),
                                                  style: Theme.of(context).textTheme.titleMedium),
                                              IconButton(
                                                icon: const Icon(Icons.add_circle_outline),
                                                onPressed: () => _updateQty(p.id, 1),
                                              ),
                                            ],
                                          ),
                                    onTap: () => _addToCart(p),
                                  ),
                                );
                              },
                            ),
                    ),
                    if (_cart.isNotEmpty)
                      Container(
                        padding: const EdgeInsets.fromLTRB(16, 12, 16, 20),
                        decoration: BoxDecoration(
                          color: Theme.of(context).colorScheme.surfaceContainerHighest,
                          border: Border(
                            top: BorderSide(color: Theme.of(context).dividerColor),
                          ),
                        ),
                        child: SafeArea(
                          top: false,
                          child: Row(
                            children: [
                              Expanded(
                                child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  mainAxisSize: MainAxisSize.min,
                                  children: [
                                    Text('${_cart.length} item(s)',
                                        style: Theme.of(context).textTheme.bodySmall),
                                    Text(
                                      'Total: ${_cartTotal.toStringAsFixed(2)}',
                                      style: Theme.of(context).textTheme.titleLarge,
                                    ),
                                  ],
                                ),
                              ),
                              FilledButton.icon(
                                onPressed: _openCheckoutSheet,
                                icon: const Icon(Icons.check),
                                label: const Text('Checkout'),
                              ),
                            ],
                          ),
                        ),
                      ),
                  ],
                ),
    );
  }
}
