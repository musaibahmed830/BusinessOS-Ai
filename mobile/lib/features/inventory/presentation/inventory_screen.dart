/// Catalogue & Inventory screen — Products, Stock Levels, Transfers, Ledger (SRS §4.5).
library;

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/network/api_models.dart';
import '../../../core/network/phase2_models.dart';
import '../../../core/providers/providers.dart';
import '../../../core/theme/app_theme.dart';
import '../../tenancy/data/tenancy_repository.dart';
import '../data/inventory_repository.dart';

final _invRepoProvider = Provider<InventoryRepository>(
  (ref) => InventoryRepository(ref.watch(apiClientProvider)),
);
final _tenancyRepoProvider = Provider<TenancyRepository>(
  (ref) => TenancyRepository(ref.watch(apiClientProvider)),
);

class InventoryScreen extends ConsumerStatefulWidget {
  const InventoryScreen({super.key});

  @override
  ConsumerState<InventoryScreen> createState() => _InventoryScreenState();
}

class _InventoryScreenState extends ConsumerState<InventoryScreen>
    with SingleTickerProviderStateMixin {
  late final TabController _tabs = TabController(length: 4, vsync: this);
  bool _loading = true;
  String? _error;
  String _search = '';

  List<Product> _products = const [];
  List<Category> _categories = const [];
  List<UnitOfMeasure> _units = const [];
  List<UnitConversion> _conversions = const [];
  List<Warehouse> _warehouses = const [];
  List<StockBalance> _stock = const [];
  List<StockTransfer> _transfers = const [];
  List<StockLedgerEntry> _ledger = const [];

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void dispose() {
    _tabs.dispose();
    super.dispose();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final inv = ref.read(_invRepoProvider);
      final tenancy = ref.read(_tenancyRepoProvider);
      var bizId = ref.read(activeBusinessProvider);
      if (bizId == null) {
        final list = await tenancy.myBusinesses();
        if (list.isNotEmpty) {
          bizId = list.first.business.id;
          await ref.read(activeBusinessProvider.notifier).set(bizId);
        }
      }
      if (bizId == null) {
        throw StateError('Create or select a business first');
      }

      var whs = await tenancy.warehouses(bizId);
      if (whs.isEmpty) {
        final branches = await tenancy.branches(bizId);
        if (branches.isNotEmpty) {
          final created = await tenancy.createWarehouse(
            bizId,
            branchId: branches.first.id,
            name: 'Main Warehouse',
            code: 'WH1',
          );
          whs = [created];
        }
      }

      final results = await Future.wait([
        inv.products(query: _search),
        inv.categories(),
        inv.units(),
        inv.unitConversions(),
        inv.stockBalances(),
        inv.transfers(),
        inv.ledger(),
      ]);

      _warehouses = whs;
      _products = results[0] as List<Product>;
      _categories = results[1] as List<Category>;
      _units = results[2] as List<UnitOfMeasure>;
      _conversions = results[3] as List<UnitConversion>;
      _stock = results[4] as List<StockBalance>;
      _transfers = results[5] as List<StockTransfer>;
      _ledger = results[6] as List<StockLedgerEntry>;
    } catch (e) {
      _error = '$e';
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  String _warehouseName(String id) {
    return _warehouses.where((w) => w.id == id).firstOrNull?.name ?? id;
  }

  String _productName(String id) {
    return _products.where((p) => p.id == id).firstOrNull?.name ?? id;
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('Inventory & Catalogue'),
        actions: [
          IconButton(
            icon: const Icon(Icons.category_outlined),
            tooltip: 'Categories & Units',
            onPressed: _loading ? null : _openCatalogueSetupDialog,
          ),
          IconButton(icon: const Icon(Icons.refresh), onPressed: _load),
        ],
        bottom: TabBar(
          controller: _tabs,
          isScrollable: true,
          tabs: const [
            Tab(text: 'Products'),
            Tab(text: 'Stock'),
            Tab(text: 'Transfers'),
            Tab(text: 'Ledger'),
          ],
        ),
      ),
      floatingActionButton: FloatingActionButton.extended(
        onPressed: _loading ? null : _onFabPressed,
        icon: const Icon(Icons.add),
        label: AnimatedBuilder(
          animation: _tabs,
          builder: (_, __) {
            return switch (_tabs.index) {
              0 => const Text('Add product'),
              1 => const Text('Receive stock'),
              2 => const Text('Transfer'),
              _ => const Text('Adjust stock'),
            };
          },
        ),
      ),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : _error != null
              ? _ErrorView(message: _error!, onRetry: _load)
              : TabBarView(
                  controller: _tabs,
                  children: [
                    _buildProductsTab(),
                    _buildStockTab(),
                    _buildTransfersTab(),
                    _buildLedgerTab(),
                  ],
                ),
    );
  }

  Future<void> _onFabPressed() async {
    switch (_tabs.index) {
      case 0:
        await _openProductDialog();
      case 1:
        await _openReceiveDialog();
      case 2:
        await _openTransferDialog();
      default:
        await _openAdjustDialog();
    }
  }

  Widget _buildProductsTab() {
    return Column(
      children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 12, 16, 4),
          child: TextField(
            decoration: const InputDecoration(
              prefixIcon: Icon(Icons.search),
              hintText: 'Search products by name, SKU, barcode',
            ),
            onChanged: (v) {
              _search = v;
            },
            onSubmitted: (_) => _load(),
          ),
        ),
        Expanded(
          child: _products.isEmpty
              ? const _EmptyState(
                  icon: Icons.inventory_2_outlined,
                  title: 'No products yet',
                  subtitle: 'Tap "Add product" to build your catalogue.',
                )
              : RefreshIndicator(
                  onRefresh: _load,
                  child: ListView.separated(
                    padding: const EdgeInsets.fromLTRB(16, 8, 16, 88),
                    itemCount: _products.length,
                    separatorBuilder: (_, __) => const SizedBox(height: 8),
                    itemBuilder: (_, i) {
                      final p = _products[i];
                      return Card(
                        child: ListTile(
                          title: Text(p.name),
                          subtitle: Text(
                            '${p.itemType == 'service' ? 'Service' : 'SKU: ${p.sku ?? '—'}'} · Reorder ≤ ${p.reorderLevel.toStringAsFixed(0)}',
                          ),
                          trailing: Text(
                            p.salePrice.toStringAsFixed(2),
                            style: Theme.of(context).textTheme.titleMedium,
                          ),
                          onTap: () => _openProductDialog(existing: p),
                        ),
                      );
                    },
                  ),
                ),
        ),
      ],
    );
  }

  Widget _buildStockTab() {
    if (_stock.isEmpty) {
      return const _EmptyState(
        icon: Icons.warehouse_outlined,
        title: 'No stock movements yet',
        subtitle: 'Tap "Receive stock" to add opening or purchased stock.',
      );
    }
    return RefreshIndicator(
      onRefresh: _load,
      child: ListView.separated(
        padding: const EdgeInsets.fromLTRB(16, 12, 16, 88),
        itemCount: _stock.length,
        separatorBuilder: (_, __) => const SizedBox(height: 8),
        itemBuilder: (_, i) {
          final s = _stock[i];
          return Card(
            child: ListTile(
              title: Text(s.productName),
              subtitle: Text('${s.warehouseName}${s.sku != null ? ' · ${s.sku}' : ''}'),
              trailing: Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  if (s.isLowStock)
                    Container(
                      margin: const EdgeInsets.only(right: 8),
                      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
                      decoration: BoxDecoration(
                        color: AppColors.warning.withValues(alpha: .18),
                        borderRadius: BorderRadius.circular(8),
                      ),
                      child: const Text('Low', style: TextStyle(fontSize: 12)),
                    ),
                  Text(
                    s.quantity.toStringAsFixed(2),
                    style: Theme.of(context).textTheme.titleMedium,
                  ),
                ],
              ),
              onTap: () => _openAdjustDialog(
                warehouseId: s.warehouseId,
                productId: s.productId,
              ),
            ),
          );
        },
      ),
    );
  }

  Widget _buildTransfersTab() {
    if (_transfers.isEmpty) {
      return const _EmptyState(
        icon: Icons.local_shipping_outlined,
        title: 'No stock transfers',
        subtitle: 'Move stock between warehouses with in-transit tracking.',
      );
    }
    return RefreshIndicator(
      onRefresh: _load,
      child: ListView.separated(
        padding: const EdgeInsets.fromLTRB(16, 12, 16, 88),
        itemCount: _transfers.length,
        separatorBuilder: (_, __) => const SizedBox(height: 8),
        itemBuilder: (_, i) {
          final t = _transfers[i];
          final lineSummary = t.lines
              .map((l) => '${_productName(l.productId)} × ${l.quantity.toStringAsFixed(1)}')
              .join(', ');
          return Card(
            child: ListTile(
              title: Text('${_warehouseName(t.fromWarehouseId)} → ${_warehouseName(t.toWarehouseId)}'),
              subtitle: Text('$lineSummary\nStatus: ${t.status}'),
              isThreeLine: true,
              trailing: t.status == 'in_transit'
                  ? FilledButton.tonal(
                      onPressed: () async {
                        try {
                          await ref.read(_invRepoProvider).receiveTransfer(t.id);
                          await _load();
                        } catch (e) {
                          if (!mounted) return;
                          ScaffoldMessenger.of(context).showSnackBar(
                            SnackBar(content: Text('$e')),
                          );
                        }
                      },
                      child: const Text('Receive'),
                    )
                  : const Chip(label: Text('Received')),
            ),
          );
        },
      ),
    );
  }

  Widget _buildLedgerTab() {
    if (_ledger.isEmpty) {
      return const _EmptyState(
        icon: Icons.receipt_long_outlined,
        title: 'Ledger is empty',
        subtitle: 'Every stock receive, sale, transfer, and adjustment appears here.',
      );
    }
    return RefreshIndicator(
      onRefresh: _load,
      child: ListView.separated(
        padding: const EdgeInsets.fromLTRB(16, 12, 16, 88),
        itemCount: _ledger.length,
        separatorBuilder: (_, __) => const SizedBox(height: 8),
        itemBuilder: (_, i) {
          final e = _ledger[i];
          final plus = e.quantityDelta >= 0;
          return Card(
            child: ListTile(
              title: Text('${_productName(e.productId)} · ${e.movementType}'),
              subtitle: Text(
                '${_warehouseName(e.warehouseId)}${e.reasonCode != null ? ' · ${e.reasonCode}' : ''}',
              ),
              trailing: Column(
                mainAxisAlignment: MainAxisAlignment.center,
                crossAxisAlignment: CrossAxisAlignment.end,
                children: [
                  Text(
                    '${plus ? '+' : ''}${e.quantityDelta.toStringAsFixed(2)}',
                    style: TextStyle(
                      fontWeight: FontWeight.w600,
                      color: plus ? AppColors.success : AppColors.danger,
                    ),
                  ),
                  Text('Bal: ${e.balanceAfter.toStringAsFixed(2)}',
                      style: Theme.of(context).textTheme.bodySmall),
                ],
              ),
            ),
          );
        },
      ),
    );
  }

  Future<void> _openProductDialog({Product? existing}) async {
    final nameCtrl = TextEditingController(text: existing?.name ?? '');
    final skuCtrl = TextEditingController(text: existing?.sku ?? '');
    final costCtrl = TextEditingController(text: existing != null ? existing.costPrice.toStringAsFixed(2) : '0');
    final priceCtrl = TextEditingController(text: existing != null ? existing.salePrice.toStringAsFixed(2) : '');
    final taxCtrl = TextEditingController(text: existing != null ? existing.taxRate.toStringAsFixed(2) : '0');
    final reorderCtrl = TextEditingController(text: existing != null ? existing.reorderLevel.toStringAsFixed(0) : '5');
    String itemType = existing?.itemType ?? 'product';
    String? categoryId = existing?.categoryId;
    String? unitId = existing?.unitId ?? (_units.isNotEmpty ? _units.first.id : null);
    final formKey = GlobalKey<FormState>();

    final saved = await showDialog<bool>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setLocal) => AlertDialog(
          title: Text(existing == null ? 'New product / service' : 'Edit product'),
          content: SingleChildScrollView(
            child: Form(
              key: formKey,
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  if (existing == null)
                    DropdownButtonFormField<String>(
                      value: itemType,
                      decoration: const InputDecoration(labelText: 'Type'),
                      items: const [
                        DropdownMenuItem(value: 'product', child: Text('Product (tracked stock)')),
                        DropdownMenuItem(value: 'service', child: Text('Service (no stock)')),
                      ],
                      onChanged: (v) => setLocal(() => itemType = v ?? 'product'),
                    ),
                  const SizedBox(height: 10),
                  TextFormField(
                    controller: nameCtrl,
                    decoration: const InputDecoration(labelText: 'Name'),
                    validator: (v) => (v == null || v.trim().isEmpty) ? 'Required' : null,
                  ),
                  const SizedBox(height: 10),
                  TextFormField(
                    controller: skuCtrl,
                    decoration: const InputDecoration(labelText: 'SKU (optional)'),
                  ),
                  if (_categories.isNotEmpty) ...[
                    const SizedBox(height: 10),
                    DropdownButtonFormField<String?>(
                      value: categoryId,
                      decoration: const InputDecoration(labelText: 'Category'),
                      items: [
                        const DropdownMenuItem<String?>(value: null, child: Text('Uncategorised')),
                        ..._categories.map(
                          (c) => DropdownMenuItem<String?>(value: c.id, child: Text(c.name)),
                        ),
                      ],
                      onChanged: (v) => setLocal(() => categoryId = v),
                    ),
                  ],
                  if (_units.isNotEmpty) ...[
                    const SizedBox(height: 10),
                    DropdownButtonFormField<String>(
                      value: unitId,
                      decoration: const InputDecoration(labelText: 'Unit'),
                      items: _units
                          .map((u) => DropdownMenuItem(value: u.id, child: Text('${u.name} (${u.symbol})')))
                          .toList(),
                      onChanged: (v) => setLocal(() => unitId = v),
                    ),
                  ],
                  const SizedBox(height: 10),
                  Row(
                    children: [
                      Expanded(
                        child: TextFormField(
                          controller: costCtrl,
                          decoration: const InputDecoration(labelText: 'Cost price'),
                          keyboardType: const TextInputType.numberWithOptions(decimal: true),
                        ),
                      ),
                      const SizedBox(width: 8),
                      Expanded(
                        child: TextFormField(
                          controller: priceCtrl,
                          decoration: const InputDecoration(labelText: 'Sale price'),
                          keyboardType: const TextInputType.numberWithOptions(decimal: true),
                          validator: (v) => (double.tryParse(v ?? '') == null) ? 'Invalid' : null,
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 10),
                  Row(
                    children: [
                      Expanded(
                        child: TextFormField(
                          controller: taxCtrl,
                          decoration: const InputDecoration(labelText: 'Tax %'),
                          keyboardType: const TextInputType.numberWithOptions(decimal: true),
                        ),
                      ),
                      const SizedBox(width: 8),
                      Expanded(
                        child: TextFormField(
                          controller: reorderCtrl,
                          decoration: const InputDecoration(labelText: 'Reorder level'),
                          keyboardType: const TextInputType.numberWithOptions(decimal: true),
                        ),
                      ),
                    ],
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
                  final repo = ref.read(_invRepoProvider);
                  if (existing == null) {
                    await repo.createProduct(
                      name: nameCtrl.text.trim(),
                      itemType: itemType,
                      categoryId: categoryId,
                      unitId: unitId,
                      sku: skuCtrl.text.trim(),
                      costPrice: double.tryParse(costCtrl.text) ?? 0,
                      salePrice: double.parse(priceCtrl.text),
                      taxRate: double.tryParse(taxCtrl.text) ?? 0,
                      reorderLevel: double.tryParse(reorderCtrl.text) ?? 0,
                    );
                  } else {
                    await repo.updateProduct(
                      existing.id,
                      name: nameCtrl.text.trim(),
                      costPrice: double.tryParse(costCtrl.text),
                      salePrice: double.tryParse(priceCtrl.text),
                      taxRate: double.tryParse(taxCtrl.text),
                      reorderLevel: double.tryParse(reorderCtrl.text),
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
      ),
    );
    if (saved == true) await _load();
  }

  Future<void> _openReceiveDialog() async {
    final stockable = _products.where((p) => p.trackStock).toList();
    if (stockable.isEmpty || _warehouses.isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Add a tracked product and warehouse first')),
      );
      return;
    }
    String whId = _warehouses.first.id;
    String prodId = stockable.first.id;
    final qtyCtrl = TextEditingController(text: '10');
    final notesCtrl = TextEditingController();

    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setLocal) => AlertDialog(
          title: const Text('Receive stock'),
          content: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              DropdownButtonFormField<String>(
                value: whId,
                decoration: const InputDecoration(labelText: 'Warehouse'),
                items: _warehouses
                    .map((w) => DropdownMenuItem(value: w.id, child: Text(w.name)))
                    .toList(),
                onChanged: (v) => setLocal(() => whId = v ?? whId),
              ),
              const SizedBox(height: 10),
              DropdownButtonFormField<String>(
                value: prodId,
                decoration: const InputDecoration(labelText: 'Product'),
                items: stockable
                    .map((p) => DropdownMenuItem(value: p.id, child: Text(p.name)))
                    .toList(),
                onChanged: (v) => setLocal(() => prodId = v ?? prodId),
              ),
              const SizedBox(height: 10),
              TextField(
                controller: qtyCtrl,
                decoration: const InputDecoration(labelText: 'Quantity received'),
                keyboardType: const TextInputType.numberWithOptions(decimal: true),
              ),
              const SizedBox(height: 10),
              TextField(
                controller: notesCtrl,
                decoration: const InputDecoration(labelText: 'Notes (optional)'),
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
                  await ref.read(_invRepoProvider).receiveStock(
                        warehouseId: whId,
                        productId: prodId,
                        quantity: qty,
                        notes: notesCtrl.text.trim(),
                      );
                  if (ctx.mounted) Navigator.pop(ctx, true);
                } catch (e) {
                  if (ctx.mounted) {
                    ScaffoldMessenger.of(ctx).showSnackBar(SnackBar(content: Text('$e')));
                  }
                }
              },
              child: const Text('Receive'),
            ),
          ],
        ),
      ),
    );
    if (ok == true) await _load();
  }

  Future<void> _openAdjustDialog({String? warehouseId, String? productId}) async {
    final stockable = _products.where((p) => p.trackStock).toList();
    if (stockable.isEmpty || _warehouses.isEmpty) return;
    String whId = warehouseId ?? _warehouses.first.id;
    String prodId = productId ?? stockable.first.id;
    String reason = 'stock_count';
    final deltaCtrl = TextEditingController(text: '-1');
    final notesCtrl = TextEditingController();

    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setLocal) => AlertDialog(
          title: const Text('Stock adjustment'),
          content: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              DropdownButtonFormField<String>(
                value: whId,
                decoration: const InputDecoration(labelText: 'Warehouse'),
                items: _warehouses
                    .map((w) => DropdownMenuItem(value: w.id, child: Text(w.name)))
                    .toList(),
                onChanged: (v) => setLocal(() => whId = v ?? whId),
              ),
              const SizedBox(height: 10),
              DropdownButtonFormField<String>(
                value: prodId,
                decoration: const InputDecoration(labelText: 'Product'),
                items: stockable
                    .map((p) => DropdownMenuItem(value: p.id, child: Text(p.name)))
                    .toList(),
                onChanged: (v) => setLocal(() => prodId = v ?? prodId),
              ),
              const SizedBox(height: 10),
              TextField(
                controller: deltaCtrl,
                decoration: const InputDecoration(
                  labelText: 'Quantity change (e.g. -2 or +5)',
                ),
                keyboardType: const TextInputType.numberWithOptions(decimal: true, signed: true),
              ),
              const SizedBox(height: 10),
              DropdownButtonFormField<String>(
                value: reason,
                decoration: const InputDecoration(labelText: 'Reason'),
                items: const [
                  DropdownMenuItem(value: 'stock_count', child: Text('Stock count correction')),
                  DropdownMenuItem(value: 'damaged', child: Text('Damaged / expired')),
                  DropdownMenuItem(value: 'write_off', child: Text('Write-off (requires approval)')),
                ],
                onChanged: (v) => setLocal(() => reason = v ?? 'stock_count'),
              ),
              const SizedBox(height: 10),
              TextField(
                controller: notesCtrl,
                decoration: const InputDecoration(labelText: 'Notes'),
              ),
            ],
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
            FilledButton(
              onPressed: () async {
                final delta = double.tryParse(deltaCtrl.text) ?? 0;
                if (delta == 0) return;
                try {
                  await ref.read(_invRepoProvider).adjustStock(
                        warehouseId: whId,
                        productId: prodId,
                        quantityDelta: delta,
                        reasonCode: reason,
                        notes: notesCtrl.text.trim(),
                      );
                  if (ctx.mounted) Navigator.pop(ctx, true);
                } catch (e) {
                  if (ctx.mounted) {
                    ScaffoldMessenger.of(ctx).showSnackBar(SnackBar(content: Text('$e')));
                  }
                }
              },
              child: const Text('Apply'),
            ),
          ],
        ),
      ),
    );
    if (ok == true) await _load();
  }

  Future<void> _openTransferDialog() async {
    final stockable = _products.where((p) => p.trackStock).toList();
    if (_warehouses.length < 2 || stockable.isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Need at least 2 warehouses and 1 tracked product')),
      );
      return;
    }
    String fromId = _warehouses[0].id;
    String toId = _warehouses[1].id;
    String prodId = stockable.first.id;
    final qtyCtrl = TextEditingController(text: '1');

    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setLocal) => AlertDialog(
          title: const Text('Transfer stock'),
          content: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              DropdownButtonFormField<String>(
                value: fromId,
                decoration: const InputDecoration(labelText: 'From warehouse'),
                items: _warehouses
                    .map((w) => DropdownMenuItem(value: w.id, child: Text(w.name)))
                    .toList(),
                onChanged: (v) => setLocal(() => fromId = v ?? fromId),
              ),
              const SizedBox(height: 10),
              DropdownButtonFormField<String>(
                value: toId,
                decoration: const InputDecoration(labelText: 'To warehouse'),
                items: _warehouses
                    .map((w) => DropdownMenuItem(value: w.id, child: Text(w.name)))
                    .toList(),
                onChanged: (v) => setLocal(() => toId = v ?? toId),
              ),
              const SizedBox(height: 10),
              DropdownButtonFormField<String>(
                value: prodId,
                decoration: const InputDecoration(labelText: 'Product'),
                items: stockable
                    .map((p) => DropdownMenuItem(value: p.id, child: Text(p.name)))
                    .toList(),
                onChanged: (v) => setLocal(() => prodId = v ?? prodId),
              ),
              const SizedBox(height: 10),
              TextField(
                controller: qtyCtrl,
                decoration: const InputDecoration(labelText: 'Quantity'),
                keyboardType: const TextInputType.numberWithOptions(decimal: true),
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
                  await ref.read(_invRepoProvider).createTransfer(
                        fromWarehouseId: fromId,
                        toWarehouseId: toId,
                        productId: prodId,
                        quantity: qty,
                      );
                  if (ctx.mounted) Navigator.pop(ctx, true);
                } catch (e) {
                  if (ctx.mounted) {
                    ScaffoldMessenger.of(ctx).showSnackBar(SnackBar(content: Text('$e')));
                  }
                }
              },
              child: const Text('Dispatch'),
            ),
          ],
        ),
      ),
    );
    if (ok == true) await _load();
  }

  Future<void> _openCatalogueSetupDialog() async {
    final catCtrl = TextEditingController();
    String? fromId = _units.isNotEmpty ? _units.first.id : null;
    String? toId = _units.length > 1 ? _units[1].id : fromId;
    final factorCtrl = TextEditingController(text: '12');

    String unitSymbol(String id) =>
        _units.where((u) => u.id == id).firstOrNull?.symbol ?? id;

    await showDialog<void>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setLocal) => AlertDialog(
          title: const Text('Categories & Unit Conversions'),
          content: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Text('Categories (${_categories.length})',
                    style: Theme.of(ctx).textTheme.titleSmall),
                if (_categories.isNotEmpty)
                  Wrap(
                    spacing: 6,
                    children: _categories.map((c) => Chip(label: Text(c.name))).toList(),
                  ),
                const SizedBox(height: 8),
                Row(
                  children: [
                    Expanded(
                      child: TextField(
                        controller: catCtrl,
                        decoration: const InputDecoration(labelText: 'New category'),
                      ),
                    ),
                    const SizedBox(width: 8),
                    FilledButton(
                      onPressed: () async {
                        if (catCtrl.text.trim().isEmpty) return;
                        try {
                          await ref.read(_invRepoProvider).createCategory(catCtrl.text.trim());
                          catCtrl.clear();
                          await _load();
                          if (ctx.mounted) setLocal(() {});
                        } catch (e) {
                          if (ctx.mounted) {
                            ScaffoldMessenger.of(ctx).showSnackBar(SnackBar(content: Text('$e')));
                          }
                        }
                      },
                      child: const Text('Add'),
                    ),
                  ],
                ),
                const Divider(height: 24),
                Text('Unit Conversions (${_conversions.length})',
                    style: Theme.of(ctx).textTheme.titleSmall),
                for (final c in _conversions)
                  Text('1 ${unitSymbol(c.fromUnitId)} = ${c.factor.toStringAsFixed(2)} ${unitSymbol(c.toUnitId)}'),
                if (_units.length >= 2) ...[
                  const SizedBox(height: 8),
                  DropdownButtonFormField<String>(
                    value: fromId,
                    decoration: const InputDecoration(labelText: 'From unit'),
                    items: _units
                        .map((u) => DropdownMenuItem(value: u.id, child: Text('${u.name} (${u.symbol})')))
                        .toList(),
                    onChanged: (v) => setLocal(() => fromId = v),
                  ),
                  const SizedBox(height: 8),
                  DropdownButtonFormField<String>(
                    value: toId,
                    decoration: const InputDecoration(labelText: 'To unit'),
                    items: _units
                        .map((u) => DropdownMenuItem(value: u.id, child: Text('${u.name} (${u.symbol})')))
                        .toList(),
                    onChanged: (v) => setLocal(() => toId = v),
                  ),
                  const SizedBox(height: 8),
                  Row(
                    children: [
                      Expanded(
                        child: TextField(
                          controller: factorCtrl,
                          decoration: const InputDecoration(labelText: 'Factor (e.g. 12)'),
                          keyboardType: const TextInputType.numberWithOptions(decimal: true),
                        ),
                      ),
                      const SizedBox(width: 8),
                      FilledButton(
                        onPressed: () async {
                          final f = double.tryParse(factorCtrl.text) ?? 0;
                          if (fromId == null || toId == null || f <= 0) return;
                          try {
                            await ref.read(_invRepoProvider).createUnitConversion(
                                  fromUnitId: fromId!,
                                  toUnitId: toId!,
                                  factor: f,
                                );
                            await _load();
                            if (ctx.mounted) setLocal(() {});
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
                ],
              ],
            ),
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Done')),
          ],
        ),
      ),
    );
  }
}

class _EmptyState extends StatelessWidget {
  const _EmptyState({required this.icon, required this.title, required this.subtitle});
  final IconData icon;
  final String title;
  final String subtitle;

  @override
  Widget build(BuildContext context) {
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(24),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(icon, size: 52, color: Colors.grey),
            const SizedBox(height: 12),
            Text(title, style: Theme.of(context).textTheme.titleMedium),
            const SizedBox(height: 6),
            Text(subtitle, textAlign: TextAlign.center),
          ],
        ),
      ),
    );
  }
}

class _ErrorView extends StatelessWidget {
  const _ErrorView({required this.message, required this.onRetry});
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
            const Icon(Icons.error_outline, size: 48, color: Colors.grey),
            const SizedBox(height: 12),
            Text(message, textAlign: TextAlign.center),
            const SizedBox(height: 12),
            FilledButton(onPressed: onRetry, child: const Text('Retry')),
          ],
        ),
      ),
    );
  }
}
