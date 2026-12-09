/// Backend API models — mirror the FastAPI /v1 contract (SRS §10.1).
library;

class ApiEnvelope<T> {
  final T data;
  final Map<String, dynamic>? meta;

  const ApiEnvelope({required this.data, this.meta});

  factory ApiEnvelope.fromJson(Map<String, dynamic> json, T Function(dynamic) parse) {
    return ApiEnvelope(
      data: parse(json['data']),
      meta: json['meta'] as Map<String, dynamic>?,
    );
  }
}

class ApiError {
  final String code;
  final String message;
  final List<Map<String, String>>? fieldErrors;

  const ApiError({required this.code, required this.message, this.fieldErrors});

  factory ApiError.fromJson(Map<String, dynamic> json) {
    return ApiError(
      code: json['code'] as String? ?? 'UNKNOWN',
      message: json['message'] as String? ?? 'Unknown error',
      fieldErrors: (json['field_errors'] as List?)
          ?.map((e) => Map<String, String>.from(e as Map))
          .toList(),
    );
  }

  @override
  String toString() => message;
}

class AuthTokens {
  final String accessToken;
  final String refreshToken;
  final String tokenType;
  final int expiresIn;
  final String userId;

  const AuthTokens({
    required this.accessToken,
    required this.refreshToken,
    required this.tokenType,
    required this.expiresIn,
    required this.userId,
  });

  factory AuthTokens.fromJson(Map<String, dynamic> json) {
    return AuthTokens(
      accessToken: json['access_token'] as String,
      refreshToken: json['refresh_token'] as String,
      tokenType: json['token_type'] as String? ?? 'bearer',
      expiresIn: (json['expires_in'] as num).toInt(),
      userId: json['user_id'] as String,
    );
  }
}

class UserMe {
  final String id;
  final String? email;
  final String? phone;
  final String fullName;
  final String locale;
  final String status;
  final bool mfaEnabled;

  const UserMe({
    required this.id,
    this.email,
    this.phone,
    required this.fullName,
    required this.locale,
    required this.status,
    required this.mfaEnabled,
  });

  factory UserMe.fromJson(Map<String, dynamic> json) {
    return UserMe(
      id: json['id'] as String,
      email: json['email'] as String?,
      phone: json['phone'] as String?,
      fullName: json['full_name'] as String? ?? '',
      locale: json['locale'] as String? ?? 'en',
      status: json['status'] as String? ?? 'active',
      mfaEnabled: json['mfa_enabled'] as bool? ?? false,
    );
  }
}

class Business {
  final String id;
  final String name;
  final String country;
  final String currencyCode;
  final String timezone;
  final String language;

  const Business({
    required this.id,
    required this.name,
    required this.country,
    required this.currencyCode,
    required this.timezone,
    required this.language,
  });

  factory Business.fromJson(Map<String, dynamic> json) {
    return Business(
      id: json['id'] as String,
      name: json['name'] as String,
      country: json['country'] as String,
      currencyCode: json['currency_code'] as String,
      timezone: json['timezone'] as String,
      language: json['language'] as String? ?? 'en',
    );
  }
}

class BusinessMembership {
  final Business business;
  final String roleKey;
  final List<String> branchIds;
  final List<String> permissions;

  const BusinessMembership({
    required this.business,
    required this.roleKey,
    required this.branchIds,
    required this.permissions,
  });

  factory BusinessMembership.fromJson(Map<String, dynamic> json) {
    final bizJson = json['business'] as Map<String, dynamic>;
    return BusinessMembership(
      business: Business.fromJson(bizJson),
      roleKey: json['role_key'] as String? ?? 'read_only_auditor',
      branchIds: (json['branch_ids'] as List?)?.cast<String>() ?? const [],
      permissions: (json['permissions'] as List?)?.cast<String>() ?? const [],
    );
  }

  bool hasPermission(String key) => permissions.contains(key);
}

class Branch {
  final String id;
  final String businessId;
  final String name;
  final String? code;
  final bool isHeadOffice;

  const Branch({
    required this.id,
    required this.businessId,
    required this.name,
    this.code,
    required this.isHeadOffice,
  });

  factory Branch.fromJson(Map<String, dynamic> json) {
    return Branch(
      id: json['id'] as String,
      businessId: json['business_id'] as String,
      name: json['name'] as String,
      code: json['code'] as String?,
      isHeadOffice: json['is_head_office'] as bool? ?? false,
    );
  }
}

class Warehouse {
  final String id;
  final String businessId;
  final String branchId;
  final String name;
  final String? code;

  const Warehouse({
    required this.id,
    required this.businessId,
    required this.branchId,
    required this.name,
    this.code,
  });

  factory Warehouse.fromJson(Map<String, dynamic> json) {
    return Warehouse(
      id: json['id'] as String,
      businessId: json['business_id'] as String,
      branchId: json['branch_id'] as String,
      name: json['name'] as String,
      code: json['code'] as String?,
    );
  }
}

class Member {
  final String id;
  final String userId;
  final String businessId;
  final String roleKey;
  final String status;
  final List<String> branchIds;

  const Member({
    required this.id,
    required this.userId,
    required this.businessId,
    required this.roleKey,
    required this.status,
    this.branchIds = const [],
  });

  factory Member.fromJson(Map<String, dynamic> json) {
    final scope = json['branch_scope'] as String?;
    return Member(
      id: json['id'] as String,
      userId: json['user_id'] as String,
      businessId: json['business_id'] as String,
      roleKey: json['role_key'] as String? ?? '',
      status: json['status'] as String? ?? 'pending',
      branchIds: (scope == null || scope.isEmpty)
          ? const []
          : scope.split(','),
    );
  }
}

class Role {
  final String key;
  final String name;

  const Role({required this.key, required this.name});

  factory Role.fromJson(Map<String, dynamic> json) {
    return Role(key: json['key'] as String, name: json['name'] as String);
  }
}
