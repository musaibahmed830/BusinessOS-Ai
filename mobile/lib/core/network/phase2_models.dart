/// Phase 2 typed API models — Catalogue, Customers, Inventory, Sales & Dashboard.
library;

double _toDouble(dynamic v, [double fallback = 0.0]) {
  if (v == null) return fallback;
  if (v is num) return v.toDouble();
  return double.tryParse(v.toString()) ?? fallback;
}

class UnitOfMeasure {
  final String id;
  final String name;
  final String symbol;

  const UnitOfMeasure({required this.id, required this.name, required this.symbol});

  factory UnitOfMeasure.fromJson(Map<String, dynamic> json) {
    return UnitOfMeasure(
      id: json['id'] as String,
      name: json['name'] as String,
      symbol: json['symbol'] as String,
    );
  }
}

class Category {
  final String id;
  final String name;

  const Category({required this.id, required this.name});

  factory Category.fromJson(Map<String, dynamic> json) {
    return Category(id: json['id'] as String, name: json['name'] as String);
  }
}

class UnitConversion {
  final String id;
  final String fromUnitId;
  final String toUnitId;
  final double factor;

  const UnitConversion({
    required this.id,
    required this.fromUnitId,
    required this.toUnitId,
    required this.factor,
  });

  factory UnitConversion.fromJson(Map<String, dynamic> json) {
    return UnitConversion(
      id: json['id'] as String,
      fromUnitId: json['from_unit_id'] as String,
      toUnitId: json['to_unit_id'] as String,
      factor: _toDouble(json['factor'], 1),
    );
  }
}

class Product {
  final String id;
  final String businessId;
  final String? categoryId;
  final String? unitId;
  final String itemType;
  final String name;
  final String? sku;
  final String? barcode;
  final String? description;
  final double costPrice;
  final double salePrice;
  final double taxRate;
  final double reorderLevel;
  final bool trackStock;
  final bool isActive;

  const Product({
    required this.id,
    required this.businessId,
    this.categoryId,
    this.unitId,
    required this.itemType,
    required this.name,
    this.sku,
    this.barcode,
    this.description,
    required this.costPrice,
    required this.salePrice,
    required this.taxRate,
    required this.reorderLevel,
    required this.trackStock,
    required this.isActive,
  });

  factory Product.fromJson(Map<String, dynamic> json) {
    return Product(
      id: json['id'] as String,
      businessId: json['business_id'] as String,
      categoryId: json['category_id'] as String?,
      unitId: json['unit_id'] as String?,
      itemType: json['item_type'] as String? ?? 'product',
      name: json['name'] as String,
      sku: json['sku'] as String?,
      barcode: json['barcode'] as String?,
      description: json['description'] as String?,
      costPrice: _toDouble(json['cost_price']),
      salePrice: _toDouble(json['sale_price']),
      taxRate: _toDouble(json['tax_rate']),
      reorderLevel: _toDouble(json['reorder_level']),
      trackStock: json['track_stock'] as bool? ?? true,
      isActive: json['is_active'] as bool? ?? true,
    );
  }
}

class Customer {
  final String id;
  final String name;
  final String? phone;
  final String? email;
  final String? address;
  final double creditLimit;

  const Customer({
    required this.id,
    required this.name,
    this.phone,
    this.email,
    this.address,
    required this.creditLimit,
  });

  factory Customer.fromJson(Map<String, dynamic> json) {
    return Customer(
      id: json['id'] as String,
      name: json['name'] as String,
      phone: json['phone'] as String?,
      email: json['email'] as String?,
      address: json['address'] as String?,
      creditLimit: _toDouble(json['credit_limit']),
    );
  }
}

class StockBalance {
  final String id;
  final String warehouseId;
  final String warehouseName;
  final String productId;
  final String productName;
  final String? sku;
  final double quantity;
  final double reorderLevel;
  final bool isLowStock;

  const StockBalance({
    required this.id,
    required this.warehouseId,
    required this.warehouseName,
    required this.productId,
    required this.productName,
    this.sku,
    required this.quantity,
    required this.reorderLevel,
    required this.isLowStock,
  });

  factory StockBalance.fromJson(Map<String, dynamic> json) {
    return StockBalance(
      id: json['id'] as String,
      warehouseId: json['warehouse_id'] as String,
      warehouseName: json['warehouse_name'] as String,
      productId: json['product_id'] as String,
      productName: json['product_name'] as String,
      sku: json['sku'] as String?,
      quantity: _toDouble(json['quantity']),
      reorderLevel: _toDouble(json['reorder_level']),
      isLowStock: json['is_low_stock'] as bool? ?? false,
    );
  }
}

class StockLedgerEntry {
  final String id;
  final String warehouseId;
  final String productId;
  final String movementType;
  final double quantityDelta;
  final double balanceAfter;
  final String? reasonCode;
  final String? notes;
  final DateTime createdAt;

  const StockLedgerEntry({
    required this.id,
    required this.warehouseId,
    required this.productId,
    required this.movementType,
    required this.quantityDelta,
    required this.balanceAfter,
    this.reasonCode,
    this.notes,
    required this.createdAt,
  });

  factory StockLedgerEntry.fromJson(Map<String, dynamic> json) {
    return StockLedgerEntry(
      id: json['id'] as String,
      warehouseId: json['warehouse_id'] as String,
      productId: json['product_id'] as String,
      movementType: json['movement_type'] as String,
      quantityDelta: _toDouble(json['quantity_delta']),
      balanceAfter: _toDouble(json['balance_after']),
      reasonCode: json['reason_code'] as String?,
      notes: json['notes'] as String?,
      createdAt: DateTime.parse(json['created_at'] as String),
    );
  }
}

class StockTransferLine {
  final String id;
  final String productId;
  final double quantity;

  const StockTransferLine({required this.id, required this.productId, required this.quantity});

  factory StockTransferLine.fromJson(Map<String, dynamic> json) {
    return StockTransferLine(
      id: json['id'] as String,
      productId: json['product_id'] as String,
      quantity: _toDouble(json['quantity']),
    );
  }
}

class StockTransfer {
  final String id;
  final String fromWarehouseId;
  final String toWarehouseId;
  final String status;
  final String? notes;
  final DateTime dispatchedAt;
  final DateTime? receivedAt;
  final List<StockTransferLine> lines;

  const StockTransfer({
    required this.id,
    required this.fromWarehouseId,
    required this.toWarehouseId,
    required this.status,
    this.notes,
    required this.dispatchedAt,
    this.receivedAt,
    required this.lines,
  });

  factory StockTransfer.fromJson(Map<String, dynamic> json) {
    return StockTransfer(
      id: json['id'] as String,
      fromWarehouseId: json['from_warehouse_id'] as String,
      toWarehouseId: json['to_warehouse_id'] as String,
      status: json['status'] as String,
      notes: json['notes'] as String?,
      dispatchedAt: DateTime.parse(json['dispatched_at'] as String),
      receivedAt: json['received_at'] != null ? DateTime.parse(json['received_at'] as String) : null,
      lines: (json['lines'] as List? ?? const [])
          .map((e) => StockTransferLine.fromJson(Map<String, dynamic>.from(e as Map)))
          .toList(),
    );
  }
}

class SalesInvoiceLine {
  final String id;
  final String productId;
  final String itemName;
  final double quantity;
  final double unitPrice;
  final double discountAmount;
  final double taxAmount;
  final double lineTotal;
  final double returnedQuantity;

  const SalesInvoiceLine({
    required this.id,
    required this.productId,
    required this.itemName,
    required this.quantity,
    required this.unitPrice,
    required this.discountAmount,
    required this.taxAmount,
    required this.lineTotal,
    required this.returnedQuantity,
  });

  double get remainingReturnable => (quantity - returnedQuantity).clamp(0, quantity);

  factory SalesInvoiceLine.fromJson(Map<String, dynamic> json) {
    return SalesInvoiceLine(
      id: json['id'] as String,
      productId: json['product_id'] as String,
      itemName: json['item_name'] as String,
      quantity: _toDouble(json['quantity']),
      unitPrice: _toDouble(json['unit_price']),
      discountAmount: _toDouble(json['discount_amount']),
      taxAmount: _toDouble(json['tax_amount']),
      lineTotal: _toDouble(json['line_total']),
      returnedQuantity: _toDouble(json['returned_quantity']),
    );
  }
}

class PaymentRecord {
  final String id;
  final String method;
  final double amount;
  final String currencyCode;
  final String? reference;
  final DateTime paidAt;

  const PaymentRecord({
    required this.id,
    required this.method,
    required this.amount,
    required this.currencyCode,
    this.reference,
    required this.paidAt,
  });

  factory PaymentRecord.fromJson(Map<String, dynamic> json) {
    return PaymentRecord(
      id: json['id'] as String,
      method: json['method'] as String,
      amount: _toDouble(json['amount']),
      currencyCode: json['currency_code'] as String,
      reference: json['reference'] as String?,
      paidAt: DateTime.parse(json['paid_at'] as String),
    );
  }
}

class SalesReturnRecord {
  final String id;
  final String reasonCode;
  final double refundAmount;
  final String refundMethod;
  final bool restock;
  final DateTime createdAt;

  const SalesReturnRecord({
    required this.id,
    required this.reasonCode,
    required this.refundAmount,
    required this.refundMethod,
    required this.restock,
    required this.createdAt,
  });

  factory SalesReturnRecord.fromJson(Map<String, dynamic> json) {
    return SalesReturnRecord(
      id: json['id'] as String,
      reasonCode: json['reason_code'] as String,
      refundAmount: _toDouble(json['refund_amount']),
      refundMethod: json['refund_method'] as String,
      restock: json['restock'] as bool? ?? true,
      createdAt: DateTime.parse(json['created_at'] as String),
    );
  }
}

class SalesInvoice {
  final String id;
  final String businessId;
  final String branchId;
  final String warehouseId;
  final String? customerId;
  final String invoiceNumber;
  final String invoiceType;
  final String status;
  final String currencyCode;
  final double subtotal;
  final double discountAmount;
  final double taxAmount;
  final double totalAmount;
  final double paidAmount;
  final double refundedAmount;
  final String? notes;
  final DateTime postedAt;
  final List<SalesInvoiceLine> lines;
  final List<PaymentRecord> payments;
  final List<SalesReturnRecord> returns;

  const SalesInvoice({
    required this.id,
    required this.businessId,
    required this.branchId,
    required this.warehouseId,
    this.customerId,
    required this.invoiceNumber,
    required this.invoiceType,
    required this.status,
    required this.currencyCode,
    required this.subtotal,
    required this.discountAmount,
    required this.taxAmount,
    required this.totalAmount,
    required this.paidAmount,
    required this.refundedAmount,
    this.notes,
    required this.postedAt,
    required this.lines,
    required this.payments,
    required this.returns,
  });

  double get balanceDue => (totalAmount - paidAmount).clamp(0, totalAmount);
  double get eligibleRefund => (paidAmount - refundedAmount).clamp(0, paidAmount);

  factory SalesInvoice.fromJson(Map<String, dynamic> json) {
    return SalesInvoice(
      id: json['id'] as String,
      businessId: json['business_id'] as String,
      branchId: json['branch_id'] as String,
      warehouseId: json['warehouse_id'] as String,
      customerId: json['customer_id'] as String?,
      invoiceNumber: json['invoice_number'] as String,
      invoiceType: json['invoice_type'] as String,
      status: json['status'] as String,
      currencyCode: json['currency_code'] as String,
      subtotal: _toDouble(json['subtotal']),
      discountAmount: _toDouble(json['discount_amount']),
      taxAmount: _toDouble(json['tax_amount']),
      totalAmount: _toDouble(json['total_amount']),
      paidAmount: _toDouble(json['paid_amount']),
      refundedAmount: _toDouble(json['refunded_amount']),
      notes: json['notes'] as String?,
      postedAt: DateTime.parse(json['posted_at'] as String),
      lines: (json['lines'] as List? ?? const [])
          .map((e) => SalesInvoiceLine.fromJson(Map<String, dynamic>.from(e as Map)))
          .toList(),
      payments: (json['payments'] as List? ?? const [])
          .map((e) => PaymentRecord.fromJson(Map<String, dynamic>.from(e as Map)))
          .toList(),
      returns: (json['returns'] as List? ?? const [])
          .map((e) => SalesReturnRecord.fromJson(Map<String, dynamic>.from(e as Map)))
          .toList(),
    );
  }
}

class DashboardSummary {
  final String currencyCode;
  final double grossSales;
  final double netSales;
  final double collections;
  final double refunds;
  final int invoiceCount;
  final int lowStockCount;
  final int productCount;
  final int customerCount;

  const DashboardSummary({
    required this.currencyCode,
    required this.grossSales,
    required this.netSales,
    required this.collections,
    required this.refunds,
    required this.invoiceCount,
    required this.lowStockCount,
    required this.productCount,
    required this.customerCount,
  });

  factory DashboardSummary.fromJson(Map<String, dynamic> json) {
    return DashboardSummary(
      currencyCode: json['currency_code'] as String? ?? 'PKR',
      grossSales: _toDouble(json['gross_sales']),
      netSales: _toDouble(json['net_sales']),
      collections: _toDouble(json['collections']),
      refunds: _toDouble(json['refunds']),
      invoiceCount: (json['invoice_count'] as num?)?.toInt() ?? 0,
      lowStockCount: (json['low_stock_count'] as num?)?.toInt() ?? 0,
      productCount: (json['product_count'] as num?)?.toInt() ?? 0,
      customerCount: (json['customer_count'] as num?)?.toInt() ?? 0,
    );
  }
}
