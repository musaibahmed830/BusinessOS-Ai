/// Secure token storage (SRS §11 — Android Keystore / iOS Keychain).
///
/// Access + refresh tokens live in platform secure storage, never in
/// SharedPreferences or plain files. A session cookie is NOT used.
library;

import 'package:flutter_secure_storage/flutter_secure_storage.dart';

class TokenStore {
  TokenStore({FlutterSecureStorage? storage})
      : _storage = storage ??
            const FlutterSecureStorage(
              aOptions: AndroidOptions(encryptedSharedPreferences: true),
              iOptions: IOSOptions(accessibility: KeychainAccessibility.first_unlock_this_device),
            );

  final FlutterSecureStorage _storage;

  static const _kAccess = 'bos_access_token';
  static const _kRefresh = 'bos_refresh_token';
  static const _kUserId = 'bos_user_id';
  static const _kBusinessId = 'bos_active_business_id';

  Future<void> saveTokens({
    required String accessToken,
    required String refreshToken,
    required String userId,
  }) async {
    await Future.wait([
      _storage.write(key: _kAccess, value: accessToken),
      _storage.write(key: _kRefresh, value: refreshToken),
      _storage.write(key: _kUserId, value: userId),
    ]);
  }

  Future<String?> get accessToken => _storage.read(key: _kAccess);
  Future<String?> get refreshToken => _storage.read(key: _kRefresh);
  Future<String?> get userId => _storage.read(key: _kUserId);

  Future<void> setActiveBusinessId(String? id) async {
    if (id == null) {
      await _storage.delete(key: _kBusinessId);
    } else {
      await _storage.write(key: _kBusinessId, value: id);
    }
  }

  Future<String?> get activeBusinessId => _storage.read(key: _kBusinessId);

  Future<void> clear() async {
    await Future.wait([
      _storage.delete(key: _kAccess),
      _storage.delete(key: _kRefresh),
      _storage.delete(key: _kUserId),
      _storage.delete(key: _kBusinessId),
    ]);
  }
}
