/// App configuration (SRS §8.1). Injected via --dart-define at build time.
///
/// Production secrets never belong here (§16.2). The base URL points at the
/// FastAPI backend; override per environment, e.g.:
///   flutter run --dart-define=API_BASE_URL=https://api.businessos.example
abstract final class AppConfig {
  static const String apiBaseUrl = String.fromEnvironment(
    'API_BASE_URL',
    defaultValue: 'http://10.0.2.2:8000', // Android emulator loopback
  );

  static const String appName = 'BusinessOS AI';
  static const String apiVersion = 'v1';
}
