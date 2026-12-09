// Shared test doubles for BusinessOS AI widget tests.
//
// These stand in for the platform secure storage and the network layer so
// widget tests run fast and deterministically (SRS §15.2 — no real backends,
// no real Keychain/Keystore in unit tests).

import 'package:businessos_ai/core/network/api_client.dart';
import 'package:businessos_ai/core/security/token_store.dart';

/// In-memory token store — never touches platform secure storage.
class FakeTokenStore extends TokenStore {
  String? access;
  String? refresh;
  String? uid;
  String? businessId;

  @override
  Future<void> saveTokens({
    required String accessToken,
    required String refreshToken,
    required String userId,
  }) async {
    access = accessToken;
    refresh = refreshToken;
    uid = userId;
  }

  @override
  Future<String?> get accessToken async => access;

  @override
  Future<String?> get refreshToken async => refresh;

  @override
  Future<String?> get userId async => uid;

  @override
  Future<String?> get activeBusinessId async => businessId;

  @override
  Future<void> setActiveBusinessId(String? id) async {
    businessId = id;
  }

  @override
  Future<void> clear() async {
    access = null;
    refresh = null;
    uid = null;
    businessId = null;
  }
}

/// API client that never hits the network.
///
/// `get` returns an empty list for list endpoints (so dashboards/modules show
/// their empty states); `post` throws so tests fail loudly on unexpected writes.
class FakeApiClient extends ApiClient {
  FakeApiClient() : super(tokenStore: FakeTokenStore());

  @override
  Future<T> get<T>(String path, T Function(dynamic) parse) async {
    return parse(const <dynamic>[]);
  }

  @override
  Future<T> post<T>(
    String path,
    Map<String, dynamic> body,
    T Function(dynamic) parse, {
    Map<String, String>? headers,
  }) async {
    throw StateError('Unexpected POST in widget test: $path');
  }

  @override
  Future<T> put<T>(
    String path,
    Map<String, dynamic> body,
    T Function(dynamic) parse,
  ) async {
    return parse(const <dynamic>[]);
  }
}
