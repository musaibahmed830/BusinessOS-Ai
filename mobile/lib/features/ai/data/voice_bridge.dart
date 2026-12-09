/// Native Android/iOS voice & TTS bridge using a single MethodChannel (`businessos/voice`).
/// Degrades gracefully in widget tests or platforms without speech engines.
library;

import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

class VoiceCaptureResult {
  final String text;
  final double confidence;
  final String? errorMessage;

  const VoiceCaptureResult({
    required this.text,
    this.confidence = 1.0,
    this.errorMessage,
  });
}

class VoiceBridge {
  static const MethodChannel _channel = MethodChannel('businessos/voice');

  Future<VoiceCaptureResult> listen({String language = 'en'}) async {
    try {
      final raw = await _channel.invokeMethod<dynamic>('listen', {'language': language});
      if (raw is Map) {
        return VoiceCaptureResult(
          text: (raw['text'] ?? '').toString(),
          confidence: double.tryParse((raw['confidence'] ?? '1.0').toString()) ?? 1.0,
        );
      }
      return const VoiceCaptureResult(text: '');
    } on MissingPluginException {
      return const VoiceCaptureResult(
        text: '',
        errorMessage: 'On-device microphone STT is unavailable here. Type or edit your command directly.',
      );
    } on PlatformException catch (e) {
      return VoiceCaptureResult(
        text: '',
        errorMessage: e.message ?? 'Could not capture speech. Type or edit your command directly.',
      );
    }
  }

  Future<void> speak(String text, {String language = 'en'}) async {
    if (text.trim().isEmpty) return;
    try {
      await _channel.invokeMethod<dynamic>('speak', {'text': text, 'language': language});
    } on MissingPluginException {
      // Ignore in tests/desktop
    } on PlatformException {
      // Ignore TTS errors cleanly
    }
  }

  Future<void> stopSpeaking() async {
    try {
      await _channel.invokeMethod<dynamic>('stopSpeaking');
    } on MissingPluginException {
      // Ignore
    } on PlatformException {
      // Ignore
    }
  }
}

final voiceBridgeProvider = Provider<VoiceBridge>((ref) => VoiceBridge());
