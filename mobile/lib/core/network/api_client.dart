/// Typed HTTP client (SRS §8.1 — Dio + interceptors + auth refresh).
///
/// - Attaches Bearer access token to every request.
/// - On 401, refreshes once via the refresh token (rotation), retries, and
///   signals logout on failure.
/// - Parses the backend { data } / { error } envelope.
library;

import 'package:dio/dio.dart';

import '../config/app_config.dart';
import '../security/token_store.dart';
import 'api_models.dart';

class ApiException implements Exception {
  final int? statusCode;
  final ApiError error;

  ApiException(this.error, {this.statusCode});

  @override
  String toString() => error.message;
}

class ApiClient {
  ApiClient({
    required TokenStore tokenStore,
    Dio? dio,
  })  : _tokenStore = tokenStore,
        _dio = dio ?? Dio() {
    _dio.options.baseUrl = '${AppConfig.apiBaseUrl}/${AppConfig.apiVersion}';
    _dio.options.headers['Accept'] = 'application/json';
    _dio.options.connectTimeout = const Duration(seconds: 15);
    _dio.options.receiveTimeout = const Duration(seconds: 30);

    _dio.interceptors.add(
      InterceptorsWrapper(
        onRequest: (options, handler) async {
          final token = await _tokenStore.accessToken;
          if (token != null) {
            options.headers['Authorization'] = 'Bearer $token';
          }
          final businessId = await _tokenStore.activeBusinessId;
          if (businessId != null) {
            options.headers['X-Business-ID'] = businessId;
          }
          handler.next(options);
        },
        onError: (err, handler) async {
          final shouldRefresh = err.response?.statusCode == 401 &&
              !err.requestOptions.path.endsWith('/auth/refresh');
          if (shouldRefresh) {
            final refreshed = await _tryRefresh();
            if (refreshed) {
              final token = await _tokenStore.accessToken;
              err.requestOptions.headers['Authorization'] = 'Bearer $token';
              try {
                final response = await _dio.fetch(err.requestOptions);
                return handler.resolve(response);
              } catch (retryErr) {
                return handler.next(retryErr as DioException);
              }
            }
          }
          handler.next(err);
        },
      ),
    );
  }

  final TokenStore _tokenStore;
  final Dio _dio;
  bool _refreshing = false;

  Future<bool> _tryRefresh() async {
    if (_refreshing) return false;
    _refreshing = true;
    try {
      final refresh = await _tokenStore.refreshToken;
      if (refresh == null) return false;
      final resp = await _dio.post<Map<String, dynamic>>(
        '/auth/refresh',
        data: {'refresh_token': refresh},
      );
      final env = resp.data;
      if (env == null) return false;
      final data = env['data'] as Map<String, dynamic>?;
      if (data == null) return false;
      await _tokenStore.saveTokens(
        accessToken: data['access_token'] as String,
        refreshToken: data['refresh_token'] as String,
        userId: data['user_id'] as String,
      );
      return true;
    } catch (_) {
      await _tokenStore.clear();
      return false;
    } finally {
      _refreshing = false;
    }
  }

  Future<T> post<T>(
    String path,
    Map<String, dynamic> body,
    T Function(dynamic) parse, {
    Map<String, String>? headers,
  }) async {
    try {
      final resp = await _dio.post<Map<String, dynamic>>(
        path,
        data: body,
        options: headers != null ? Options(headers: headers) : null,
      );
      return _parse<T>(resp, parse);
    } on DioException catch (e) {
      throw _toApiException(e);
    }
  }

  Future<T> patch<T>(
    String path,
    Map<String, dynamic> body,
    T Function(dynamic) parse,
  ) async {
    try {
      final resp = await _dio.patch<Map<String, dynamic>>(path, data: body);
      return _parse<T>(resp, parse);
    } on DioException catch (e) {
      throw _toApiException(e);
    }
  }

  Future<T> put<T>(
    String path,
    Map<String, dynamic> body,
    T Function(dynamic) parse,
  ) async {
    try {
      final resp = await _dio.put<Map<String, dynamic>>(path, data: body);
      return _parse<T>(resp, parse);
    } on DioException catch (e) {
      throw _toApiException(e);
    }
  }

  Future<T> get<T>(String path, T Function(dynamic) parse) async {
    try {
      final resp = await _dio.get<Map<String, dynamic>>(path);
      return _parse<T>(resp, parse);
    } on DioException catch (e) {
      throw _toApiException(e);
    }
  }

  T _parse<T>(Response<Map<String, dynamic>> resp, T Function(dynamic) parse) {
    final data = resp.data;
    if (data == null) {
      throw ApiException(const ApiError(code: 'EMPTY', message: 'Empty response'));
    }
    if (data.containsKey('error')) {
      throw ApiException(
        ApiError.fromJson(data['error'] as Map<String, dynamic>),
        statusCode: resp.statusCode,
      );
    }
    return parse(data['data']);
  }

  ApiException _toApiException(DioException e) {
    final body = e.response?.data;
    if (body is Map && body['error'] is Map) {
      return ApiException(
        ApiError.fromJson(body['error'] as Map<String, dynamic>),
        statusCode: e.response?.statusCode,
      );
    }
    if (body is Map && body['detail'] is String) {
      return ApiException(
        ApiError(
          code: 'HTTP_${e.response?.statusCode ?? 0}',
          message: body['detail'] as String,
        ),
        statusCode: e.response?.statusCode,
      );
    }
    final statusCode = e.response?.statusCode;
    if (statusCode != null) {
      return ApiException(
        ApiError(code: 'HTTP_$statusCode', message: 'Server error ($statusCode)'),
        statusCode: statusCode,
      );
    }
    return ApiException(
      const ApiError(
        code: 'NETWORK',
        message: 'Cannot reach server. Check that the backend is running.',
      ),
    );
  }
}
