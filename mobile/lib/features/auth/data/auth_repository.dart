/// Auth repository — register, verify, login, me (SRS §10.1).
library;

import '../../../core/network/api_client.dart';
import '../../../core/network/api_models.dart';

class AuthRepository {
  AuthRepository(this._api);

  final ApiClient _api;

  /// Register a new user; returns the dev OTP when the backend echoes it
  /// (DEV_OTP_ECHO — development/testing only, never in production).
  Future<String?> register({
    required String email,
    required String password,
    required String fullName,
    String locale = 'en',
  }) async {
    final data = await _api.post<Map<String, dynamic>>(
      '/auth/register',
      {
        'email': email,
        'password': password,
        'full_name': fullName,
        'locale': locale,
      },
      (d) => Map<String, dynamic>.from(d as Map),
    );
    return data['dev_otp'] as String?;
  }

  Future<AuthTokens> verify({
    required String identifier,
    required String code,
    required String deviceId,
  }) async {
    return _api.post<AuthTokens>(
      '/auth/verify',
      {'identifier': identifier, 'code': code, 'device_id': deviceId},
      (d) {
        final payload = Map<String, dynamic>.from(d as Map);
        final tokenJson = payload['token'] ?? payload;
        return AuthTokens.fromJson(Map<String, dynamic>.from(tokenJson as Map));
      },
    );
  }

  Future<AuthTokens> login({
    required String identifier,
    required String password,
    required String deviceId,
  }) async {
    return _api.post<AuthTokens>(
      '/auth/login',
      {
        'identifier': identifier,
        'password': password,
        'device_id': deviceId,
      },
      (d) => AuthTokens.fromJson(Map<String, dynamic>.from(d as Map)),
    );
  }

  Future<UserMe> me() async {
    return _api.get<UserMe>('/me', (d) => UserMe.fromJson(Map<String, dynamic>.from(d as Map)));
  }

  Future<List<Map<String, dynamic>>> sessions() async {
    return _api.get<List<Map<String, dynamic>>>(
      '/auth/sessions',
      (d) => (d as List).map((e) => Map<String, dynamic>.from(e as Map)).toList(),
    );
  }

  Future<void> revokeSession(String sessionId) async {
    await _api.post<Map<String, dynamic>>('/auth/sessions/$sessionId/revoke', const {}, (d) => Map<String, dynamic>.from(d as Map));
  }

  Future<void> changePassword({required String currentPassword, required String newPassword}) async {
    await _api.post<Map<String, dynamic>>(
      '/auth/change-password',
      {'current_password': currentPassword, 'new_password': newPassword},
      (d) => Map<String, dynamic>.from(d as Map),
    );
  }

  Future<Map<String, dynamic>> exportData() async {
    return _api.get<Map<String, dynamic>>('/auth/export-data', (d) => Map<String, dynamic>.from(d as Map));
  }

  Future<void> deleteAccount({required String password, String? reason}) async {
    await _api.post<Map<String, dynamic>>(
      '/auth/delete-account',
      {'password': password, if (reason != null && reason.isNotEmpty) 'reason': reason},
      (d) => Map<String, dynamic>.from(d as Map),
    );
  }
}
