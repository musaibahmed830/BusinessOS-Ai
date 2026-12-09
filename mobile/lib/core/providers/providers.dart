/// Riverpod providers (SRS §8.1 — Riverpod, single pattern).
library;

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../network/api_client.dart';
import '../security/token_store.dart';

// Core singletons
final tokenStoreProvider = Provider<TokenStore>((ref) => TokenStore());

final apiClientProvider = Provider<ApiClient>(
  (ref) => ApiClient(tokenStore: ref.watch(tokenStoreProvider)),
);

// ---- Auth session state ----
enum AuthStatus { unknown, signedOut, signedIn }

class AuthState {
  final AuthStatus status;
  final String? userId;

  const AuthState({required this.status, this.userId});

  const AuthState.unknown() : this(status: AuthStatus.unknown);
  const AuthState.signedOut() : this(status: AuthStatus.signedOut);
  const AuthState.signedIn(String userId) : this(status: AuthStatus.signedIn, userId: userId);
}

class AuthNotifier extends StateNotifier<AuthState> {
  AuthNotifier(this._store) : super(const AuthState.unknown());

  final TokenStore _store;

  Future<void> init() async {
    final userId = await _store.userId;
    state = userId == null ? const AuthState.signedOut() : AuthState.signedIn(userId);
  }

  Future<void> signIn({
    required String accessToken,
    required String refreshToken,
    required String userId,
  }) async {
    await _store.saveTokens(accessToken: accessToken, refreshToken: refreshToken, userId: userId);
    state = AuthState.signedIn(userId);
  }

  Future<void> signOut() async {
    await _store.clear();
    state = const AuthState.signedOut();
  }
}

final authStateProvider = StateNotifierProvider<AuthNotifier, AuthState>((ref) {
  return AuthNotifier(ref.watch(tokenStoreProvider));
});

// ---- Active business ----
class ActiveBusinessNotifier extends StateNotifier<String?> {
  ActiveBusinessNotifier(this._store) : super(null);

  final TokenStore _store;

  Future<void> init() async {
    state = await _store.activeBusinessId;
  }

  Future<void> set(String? businessId) async {
    await _store.setActiveBusinessId(businessId);
    state = businessId;
  }
}

final activeBusinessProvider =
    StateNotifierProvider<ActiveBusinessNotifier, String?>((ref) {
  return ActiveBusinessNotifier(ref.watch(tokenStoreProvider));
});

// ---- App Theme & Locale preferences ----
final themeModeProvider = StateProvider<ThemeMode>((ref) => ThemeMode.system);
final appLocaleProvider = StateProvider<Locale>((ref) => const Locale('en'));

// ---- Tenant feature flags & operational settings ----
const defaultFeatureSettings = <String, String>{
  'feature_sales': 'true',
  'feature_inventory': 'true',
  'feature_crm': 'true',
  'feature_finance': 'true',
  'feature_purchases': 'true',
  'feature_hr': 'true',
  'feature_tasks': 'true',
  'feature_ai_assistant': 'true',
  'allow_negative_stock': 'false',
  'finance_maker_checker': 'false',
  'ai_retain_audio': 'false',
  'notifications_enabled': 'true',
};

class BusinessSettingsNotifier extends StateNotifier<Map<String, String>> {
  BusinessSettingsNotifier(this._api, this._ref) : super(Map<String, String>.from(defaultFeatureSettings));

  final ApiClient _api;
  final Ref _ref;

  bool isEnabled(String key, {bool defaultValue = true}) {
    final v = state[key];
    if (v == null || v.isEmpty) return defaultValue;
    return v.toLowerCase() == 'true';
  }

  Future<void> load([String? businessId]) async {
    final id = businessId ?? _ref.read(activeBusinessProvider);
    if (id == null) return;
    try {
      final res = await _api.get<Map<String, String>>(
        '/businesses/$id/settings',
        (d) {
          final merged = Map<String, String>.from(defaultFeatureSettings);
          for (final item in (d as List)) {
            final m = Map<String, dynamic>.from(item as Map);
            merged[m['key'].toString()] = (m['value'] ?? '').toString();
          }
          return merged;
        },
      );
      state = res;
    } catch (_) {
      // Keep defaults when offline or unconfigured
    }
  }

  Future<void> setFlag(String key, bool value) async {
    final id = _ref.read(activeBusinessProvider);
    final strVal = value ? 'true' : 'false';
    state = {...state, key: strVal};
    if (id == null) return;
    try {
      final res = await _api.put<Map<String, String>>(
        '/businesses/$id/settings',
        {key: strVal},
        (d) {
          final merged = Map<String, String>.from(defaultFeatureSettings);
          for (final item in (d as List)) {
            final m = Map<String, dynamic>.from(item as Map);
            merged[m['key'].toString()] = (m['value'] ?? '').toString();
          }
          return merged;
        },
      );
      state = res;
    } catch (_) {
      // Revert on failure
      state = {...state, key: value ? 'false' : 'true'};
      rethrow;
    }
  }
}

final businessSettingsProvider =
    StateNotifierProvider<BusinessSettingsNotifier, Map<String, String>>((ref) {
  return BusinessSettingsNotifier(ref.watch(apiClientProvider), ref);
});
