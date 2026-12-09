/// BusinessOS AI visual identity (SRS §7.3).
///
/// Deep navy/ink for trust, teal/blue for primary actions, neutral off-white
/// surfaces, semantic green/amber/red for status only. Dark + light mode.
/// Fonts must render Urdu/Arabic correctly (Noto Sans Arabic / Noto Nastaliq
/// Urdu) — see font families in pubspec / platform assets.
library;

import 'package:flutter/material.dart';

abstract final class AppColors {
  // Base palette
  static const Color ink = Color(0xFF0F1B2D); // deep navy
  static const Color primary = Color(0xFF0E7C86); // teal
  static const Color primaryDark = Color(0xFF0A5B63);
  static const Color surface = Color(0xFFF7F8FA); // off-white
  static const Color surfaceDark = Color(0xFF12181F);

  // Semantic status colours — never the only signal (SRS §7.5)
  static const Color success = Color(0xFF2E7D32);
  static const Color warning = Color(0xFFB26A00);
  static const Color danger = Color(0xFFC62828);
  static const Color info = Color(0xFF1565C0);
}

abstract final class AppTheme {
  static ThemeData light() => _build(Brightness.light);

  static ThemeData dark() => _build(Brightness.dark);

  static ThemeData _build(Brightness brightness) {
    final isLight = brightness == Brightness.light;
    final scheme = ColorScheme.fromSeed(
      seedColor: AppColors.primary,
      brightness: brightness,
      primary: isLight ? AppColors.primary : AppColors.primaryDark,
      surface: isLight ? AppColors.surface : AppColors.surfaceDark,
    );

    return ThemeData(
      useMaterial3: true,
      colorScheme: scheme,
      scaffoldBackgroundColor: scheme.surface,
      appBarTheme: AppBarTheme(
        backgroundColor: scheme.surface,
        foregroundColor: scheme.onSurface,
        elevation: 0,
        centerTitle: false,
      ),
      cardTheme: CardThemeData(
        elevation: 0,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(16),
          side: BorderSide(color: scheme.outlineVariant.withValues(alpha: 0.4)),
        ),
      ),
      filledButtonTheme: FilledButtonThemeData(
        style: FilledButton.styleFrom(
          minimumSize: const Size(48, 48), // touch target ≥ 44-48pt (SRS §7.5)
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
        ),
      ),
      inputDecorationTheme: InputDecorationTheme(
        filled: true,
        border: OutlineInputBorder(borderRadius: BorderRadius.circular(12)),
      ),
      textTheme: const TextTheme(
        titleLarge: TextStyle(fontWeight: FontWeight.w700),
        bodyMedium: TextStyle(height: 1.35),
      ),
    );
  }
}
