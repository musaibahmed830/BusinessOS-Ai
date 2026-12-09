/// Inventory & Catalogue repository — Phase 2 (SRS §4.5, §10.1).
library;

import 'dart:math';

import '../../../core/network/api_client.dart';
import '../../../core/network/phase2_models.dart';

String newIdempotencyKey([String prefix = 'bos']) {
  final rng = Random.secure();
  final r1 = rng.nextInt(1 << 30).toRadixString(36);
  final r2 = rng.nextInt(1 << 30).toRadixString(36);
  return '$prefix-${DateTime.now().microsecondsSinceEpoch}-$r1$r2';
}

class InventoryRepository {
  InventoryRepository(this._api);

  final ApiClient _api;

  Future<List<Category>> categories() async {
    return _api.get<List<Category>>(
      '/catalogue/categories',
      (d) => (d as List)
          .map((e) => Category.fromJson(Map<String, dynamic>.from(e as Map)))
          .toList(),
    );
  }

  Future<Category> createCategory(String name) async {
    return _api.post<Category>(
      '/catalogue/categories',
      {'name': name},
      (d) => Category.fromJson(Map<String, dynamic>.from(d as Map)),
    );
  }

  Future<List<UnitOfMeasure>> units() async {
    return _api.get<List<UnitOfMeasure>>(
      '/catalogue/units',
      (d) => (d as List)
          .map((e) => UnitOfMeasure.fromJson(Map<String, dynamic>.from(e as Map)))
          .toList(),
    );
  }

  Future<List<UnitConversion>> unitConversions() async {
    return _api.get<List<UnitConversion>>(
      '/catalogue/unit-conversions',
      (d) => (d as List)
          .map((e) => UnitConversion.fromJson(Map<String, dynamic>.from(e as Map)))
          .toList(),
    );
  }

  Future<UnitConversion> createUnitConversion({
    required String fromUnitId,
    required String toUnitId,
    required double factor,
  }) async {
    return _api.post<UnitConversion>(
      '/catalogue/unit-conversions',
      {'from_unit_id': fromUnitId, 'to_unit_id': toUnitId, 'factor': factor.toStringAsFixed(6)},
      (d) => UnitConversion.fromJson(Map<String, dynamic>.from(d as Map)),
    );
  }

  Future<List<Product>> products({String? query}) async {
    final q = (query != null && query.trim().isNotEmpty)
        ? '?q=${Uri.encodeQueryComponent(query.trim())}'
        : '';
    return _api.get<List<Product>>(
      '/catalogue/products$q',
      (d) => (d as List)
          .map((e) => Product.fromJson(Map<String, dynamic>.from(e as Map)))
          .toList(),
    );
  }

  Future<Product> createProduct({
    required String name,
    String itemType = 'product',
    String? categoryId,
    String? unitId,
    String? sku,
    String? barcode,
    double costPrice = 0,
    required double salePrice,
    double taxRate = 0,
    double reorderLevel = 0,
  }) async {
    return _api.post<Product>(
      '/catalogue/products',
      {
        'name': name,
        'item_type': itemType,
        if (categoryId != null) 'category_id': categoryId,
        if (unitId != null) 'unit_id': unitId,
        if (sku != null && sku.isNotEmpty) 'sku': sku,
        if (barcode != null && barcode.isNotEmpty) 'barcode': barcode,
        'cost_price': costPrice.toStringAsFixed(4),
        'sale_price': salePrice.toStringAsFixed(4),
        'tax_rate': taxRate.toStringAsFixed(4),
        'reorder_level': reorderLevel.toStringAsFixed(4),
      },
      (d) => Product.fromJson(Map<String, dynamic>.from(d as Map)),
    );
  }

  Future<Product> updateProduct(
    String productId, {
    String? name,
    double? costPrice,
    double? salePrice,
    double? taxRate,
    double? reorderLevel,
  }) async {
    return _api.patch<Product>(
      '/catalogue/products/$productId',
      {
        if (name != null) 'name': name,
        if (costPrice != null) 'cost_price': costPrice.toStringAsFixed(4),
        if (salePrice != null) 'sale_price': salePrice.toStringAsFixed(4),
        if (taxRate != null) 'tax_rate': taxRate.toStringAsFixed(4),
        if (reorderLevel != null) 'reorder_level': reorderLevel.toStringAsFixed(4),
      },
      (d) => Product.fromJson(Map<String, dynamic>.from(d as Map)),
    );
  }

  Future<List<StockBalance>> stockBalances({String? warehouseId, bool lowStockOnly = false}) async {
    final params = <String>[];
    if (warehouseId != null) params.add('warehouse_id=$warehouseId');
    if (lowStockOnly) params.add('low_stock_only=true');
    final qs = params.isEmpty ? '' : '?${params.join('&')}';
    return _api.get<List<StockBalance>>(
      '/inventory/stock$qs',
      (d) => (d as List)
          .map((e) => StockBalance.fromJson(Map<String, dynamic>.from(e as Map)))
          .toList(),
    );
  }

  Future<List<StockLedgerEntry>> ledger({String? warehouseId, String? productId}) async {
    final params = <String>[];
    if (warehouseId != null) params.add('warehouse_id=$warehouseId');
    if (productId != null) params.add('product_id=$productId');
    final qs = params.isEmpty ? '' : '?${params.join('&')}';
    return _api.get<List<StockLedgerEntry>>(
      '/inventory/ledger$qs',
      (d) => (d as List)
          .map((e) => StockLedgerEntry.fromJson(Map<String, dynamic>.from(e as Map)))
          .toList(),
    );
  }

  Future<void> receiveStock({
    required String warehouseId,
    required String productId,
    required double quantity,
    double? unitCost,
    String? notes,
    String? idempotencyKey,
  }) async {
    await _api.post<List<dynamic>>(
      '/inventory/receiving',
      {
        'warehouse_id': warehouseId,
        'items': [
          {
            'product_id': productId,
            'quantity': quantity.toStringAsFixed(4),
            if (unitCost != null) 'unit_cost': unitCost.toStringAsFixed(4),
          }
        ],
        if (notes != null && notes.isNotEmpty) 'notes': notes,
      },
      (d) => d as List,
      headers: {'Idempotency-Key': idempotencyKey ?? newIdempotencyKey('rcv')},
    );
  }

  Future<void> adjustStock({
    required String warehouseId,
    required String productId,
    required double quantityDelta,
    required String reasonCode,
    String? notes,
    String? idempotencyKey,
  }) async {
    await _api.post<Map<String, dynamic>>(
      '/inventory/adjustments',
      {
        'warehouse_id': warehouseId,
        'product_id': productId,
        'quantity_delta': quantityDelta.toStringAsFixed(4),
        'reason_code': reasonCode,
        if (notes != null && notes.isNotEmpty) 'notes': notes,
      },
      (d) => Map<String, dynamic>.from(d as Map),
      headers: {'Idempotency-Key': idempotencyKey ?? newIdempotencyKey('adj')},
    );
  }

  Future<List<StockTransfer>> transfers() async {
    return _api.get<List<StockTransfer>>(
      '/inventory/transfers',
      (d) => (d as List)
          .map((e) => StockTransfer.fromJson(Map<String, dynamic>.from(e as Map)))
          .toList(),
    );
  }

  Future<StockTransfer> createTransfer({
    required String fromWarehouseId,
    required String toWarehouseId,
    required String productId,
    required double quantity,
    String? notes,
    String? idempotencyKey,
  }) async {
    return _api.post<StockTransfer>(
      '/inventory/transfers',
      {
        'from_warehouse_id': fromWarehouseId,
        'to_warehouse_id': toWarehouseId,
        'lines': [
          {'product_id': productId, 'quantity': quantity.toStringAsFixed(4)}
        ],
        if (notes != null && notes.isNotEmpty) 'notes': notes,
      },
      (d) => StockTransfer.fromJson(Map<String, dynamic>.from(d as Map)),
      headers: {'Idempotency-Key': idempotencyKey ?? newIdempotencyKey('trf')},
    );
  }

  Future<StockTransfer> receiveTransfer(String transferId) async {
    return _api.post<StockTransfer>(
      '/inventory/transfers/$transferId/receive',
      {},
      (d) => StockTransfer.fromJson(Map<String, dynamic>.from(d as Map)),
    );
  }
}
