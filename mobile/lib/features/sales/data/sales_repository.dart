/// Sales, POS, payments, returns & dashboard summary repository — Phase 2.
library;

import '../../../core/network/api_client.dart';
import '../../../core/network/phase2_models.dart';
import '../../inventory/data/inventory_repository.dart';

class SalesRepository {
  SalesRepository(this._api);

  final ApiClient _api;

  Future<DashboardSummary> dashboardSummary({String range = 'all'}) async {
    return _api.get<DashboardSummary>(
      '/dashboard/summary?range=$range',
      (d) => DashboardSummary.fromJson(Map<String, dynamic>.from(d as Map)),
    );
  }

  Future<List<SalesInvoice>> invoices() async {
    return _api.get<List<SalesInvoice>>(
      '/sales/invoices',
      (d) => (d as List)
          .map((e) => SalesInvoice.fromJson(Map<String, dynamic>.from(e as Map)))
          .toList(),
    );
  }

  Future<SalesInvoice> getInvoice(String invoiceId) async {
    return _api.get<SalesInvoice>(
      '/sales/invoices/$invoiceId',
      (d) => SalesInvoice.fromJson(Map<String, dynamic>.from(d as Map)),
    );
  }

  Future<SalesInvoice> createInvoice({
    String? branchId,
    String? warehouseId,
    String? customerId,
    String invoiceType = 'pos_receipt',
    double discountAmount = 0,
    String? notes,
    required List<Map<String, dynamic>> lines,
    List<Map<String, dynamic>> payments = const [],
    String? idempotencyKey,
  }) async {
    return _api.post<SalesInvoice>(
      '/sales/invoices',
      {
        if (branchId != null) 'branch_id': branchId,
        if (warehouseId != null) 'warehouse_id': warehouseId,
        if (customerId != null) 'customer_id': customerId,
        'invoice_type': invoiceType,
        'discount_amount': discountAmount.toStringAsFixed(4),
        if (notes != null && notes.isNotEmpty) 'notes': notes,
        'lines': lines,
        'payments': payments,
      },
      (d) => SalesInvoice.fromJson(Map<String, dynamic>.from(d as Map)),
      headers: {'Idempotency-Key': idempotencyKey ?? newIdempotencyKey('sale')},
    );
  }

  Future<SalesInvoice> addPayment(
    String invoiceId, {
    required String method,
    required double amount,
    String? reference,
    String? idempotencyKey,
  }) async {
    return _api.post<SalesInvoice>(
      '/sales/invoices/$invoiceId/payments',
      {
        'method': method,
        'amount': amount.toStringAsFixed(4),
        if (reference != null && reference.isNotEmpty) 'reference': reference,
      },
      (d) => SalesInvoice.fromJson(Map<String, dynamic>.from(d as Map)),
      headers: {'Idempotency-Key': idempotencyKey ?? newIdempotencyKey('pay')},
    );
  }

  Future<SalesInvoice> voidInvoice(String invoiceId, {String reason = 'Voided'}) async {
    return _api.post<SalesInvoice>(
      '/sales/invoices/$invoiceId/void',
      {'reason': reason},
      (d) => SalesInvoice.fromJson(Map<String, dynamic>.from(d as Map)),
    );
  }

  Future<SalesReturnRecord> createReturn(
    String invoiceId, {
    required String reasonCode,
    String refundMethod = 'cash',
    bool restock = true,
    String? notes,
    required List<Map<String, dynamic>> lines,
    String? idempotencyKey,
  }) async {
    return _api.post<SalesReturnRecord>(
      '/sales/invoices/$invoiceId/returns',
      {
        'reason_code': reasonCode,
        'refund_method': refundMethod,
        'restock': restock,
        if (notes != null && notes.isNotEmpty) 'notes': notes,
        'lines': lines,
      },
      (d) => SalesReturnRecord.fromJson(Map<String, dynamic>.from(d as Map)),
      headers: {'Idempotency-Key': idempotencyKey ?? newIdempotencyKey('ret')},
    );
  }
}
