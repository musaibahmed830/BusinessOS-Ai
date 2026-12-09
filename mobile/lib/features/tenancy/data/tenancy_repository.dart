/// Tenancy repository — businesses, branches, warehouses, members (SRS §10.1).
library;

import '../../../core/network/api_client.dart';
import '../../../core/network/api_models.dart';

class TenancyRepository {
  TenancyRepository(this._api);

  final ApiClient _api;

  Future<List<BusinessMembership>> myBusinesses() async {
    return _api.get<List<BusinessMembership>>(
      '/me/businesses',
      (d) => (d as List)
          .map((e) => BusinessMembership.fromJson(Map<String, dynamic>.from(e as Map)))
          .toList(),
    );
  }

  Future<Business> createBusiness({
    required String name,
    required String country,
    required String currencyCode,
    required String timezone,
    String language = 'en',
    List<String> industryKeys = const [],
  }) async {
    return _api.post<Business>(
      '/businesses',
      {
        'name': name,
        'country': country,
        'currency_code': currencyCode,
        'timezone': timezone,
        'language': language,
        'industry_keys': industryKeys,
      },
      (d) => Business.fromJson(Map<String, dynamic>.from(d as Map)),
    );
  }

  Future<List<Branch>> branches(String businessId) async {
    return _api.get<List<Branch>>(
      '/businesses/$businessId/branches',
      (d) => (d as List)
          .map((e) => Branch.fromJson(Map<String, dynamic>.from(e as Map)))
          .toList(),
    );
  }

  Future<Branch> createBranch(String businessId, {required String name, String? code}) async {
    return _api.post<Branch>(
      '/businesses/$businessId/branches',
      {'name': name, 'code': code},
      (d) => Branch.fromJson(Map<String, dynamic>.from(d as Map)),
    );
  }

  Future<List<Warehouse>> warehouses(String businessId) async {
    return _api.get<List<Warehouse>>(
      '/businesses/$businessId/warehouses',
      (d) => (d as List)
          .map((e) => Warehouse.fromJson(Map<String, dynamic>.from(e as Map)))
          .toList(),
    );
  }

  Future<Warehouse> createWarehouse(
    String businessId, {
    required String branchId,
    required String name,
    String? code,
  }) async {
    return _api.post<Warehouse>(
      '/businesses/$businessId/warehouses',
      {'branch_id': branchId, 'name': name, 'code': code},
      (d) => Warehouse.fromJson(Map<String, dynamic>.from(d as Map)),
    );
  }

  Future<Member> inviteMember(
    String businessId, {
    required String email,
    required String roleKey,
    List<String> branchIds = const [],
  }) async {
    return _api.post<Member>(
      '/businesses/$businessId/members',
      {'email': email, 'role_key': roleKey, 'branch_ids': branchIds},
      (d) => Member.fromJson(Map<String, dynamic>.from(d as Map)),
    );
  }

  Future<Member> acceptMembership(String businessId) async {
    return _api.post<Member>(
      '/businesses/$businessId/members/accept',
      {},
      (d) => Member.fromJson(Map<String, dynamic>.from(d as Map)),
    );
  }

  Future<List<Role>> roles(String businessId) async {
    return _api.get<List<Role>>(
      '/roles',
      (d) => (d as List)
          .map((e) => Role.fromJson(Map<String, dynamic>.from(e as Map)))
          .toList(),
    );
  }

  Future<Business> updateBusiness(
    String businessId, {
    String? name,
    String? contactEmail,
    String? contactPhone,
    String? taxNumber,
    String? fiscalYearStart,
    String? language,
  }) async {
    return _api.patch<Business>(
      '/businesses/$businessId',
      {
        if (name != null) 'name': name,
        if (contactEmail != null && contactEmail.isNotEmpty) 'contact_email': contactEmail,
        if (contactPhone != null) 'contact_phone': contactPhone,
        if (taxNumber != null) 'tax_number': taxNumber,
        if (fiscalYearStart != null) 'fiscal_year_start': fiscalYearStart,
        if (language != null) 'language': language,
      },
      (d) => Business.fromJson(Map<String, dynamic>.from(d as Map)),
    );
  }

  Future<Map<String, String>> getSettings(String businessId) async {
    return _api.get<Map<String, String>>(
      '/businesses/$businessId/settings',
      (d) {
        final out = <String, String>{};
        for (final item in (d as List)) {
          final m = Map<String, dynamic>.from(item as Map);
          out[m['key'].toString()] = (m['value'] ?? '').toString();
        }
        return out;
      },
    );
  }

  Future<Map<String, String>> updateSettings(String businessId, Map<String, String> updates) async {
    return _api.put<Map<String, String>>(
      '/businesses/$businessId/settings',
      updates,
      (d) {
        final out = <String, String>{};
        for (final item in (d as List)) {
          final m = Map<String, dynamic>.from(item as Map);
          out[m['key'].toString()] = (m['value'] ?? '').toString();
        }
        return out;
      },
    );
  }

  Future<List<Member>> listMembers(String businessId) async {
    return _api.get<List<Member>>(
      '/businesses/$businessId/members',
      (d) => (d as List).map((e) => Member.fromJson(Map<String, dynamic>.from(e as Map))).toList(),
    );
  }

  Future<List<Map<String, dynamic>>> listAudit(String businessId) async {
    return _api.get<List<Map<String, dynamic>>>(
      '/businesses/$businessId/audit',
      (d) => (d as List).map((e) => Map<String, dynamic>.from(e as Map)).toList(),
    );
  }
}
