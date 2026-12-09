/// Customers (CRM) repository — Phase 2 (SRS §4.7).
library;

import '../../../core/network/api_client.dart';
import '../../../core/network/phase2_models.dart';

class CustomersRepository {
  CustomersRepository(this._api);

  final ApiClient _api;

  Future<List<Customer>> list({String? query}) async {
    final q = (query != null && query.trim().isNotEmpty)
        ? '?q=${Uri.encodeQueryComponent(query.trim())}'
        : '';
    return _api.get<List<Customer>>(
      '/customers$q',
      (d) => (d as List)
          .map((e) => Customer.fromJson(Map<String, dynamic>.from(e as Map)))
          .toList(),
    );
  }

  Future<Customer> create({
    required String name,
    String? phone,
    String? email,
    String? address,
    double creditLimit = 0,
  }) async {
    return _api.post<Customer>(
      '/customers',
      {
        'name': name,
        if (phone != null && phone.isNotEmpty) 'phone': phone,
        if (email != null && email.isNotEmpty) 'email': email,
        if (address != null && address.isNotEmpty) 'address': address,
        'credit_limit': creditLimit.toStringAsFixed(4),
      },
      (d) => Customer.fromJson(Map<String, dynamic>.from(d as Map)),
    );
  }

  Future<Customer> update(
    String customerId, {
    String? name,
    String? phone,
    String? address,
    double? creditLimit,
  }) async {
    return _api.patch<Customer>(
      '/customers/$customerId',
      {
        if (name != null) 'name': name,
        if (phone != null) 'phone': phone,
        if (address != null) 'address': address,
        if (creditLimit != null) 'credit_limit': creditLimit.toStringAsFixed(4),
      },
      (d) => Customer.fromJson(Map<String, dynamic>.from(d as Map)),
    );
  }
}
