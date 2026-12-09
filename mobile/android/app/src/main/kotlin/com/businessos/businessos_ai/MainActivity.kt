package com.businessos.businessos_ai

import android.Manifest
import android.app.Activity
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Bundle
import android.speech.RecognitionListener
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer
import android.speech.tts.TextToSpeech
import androidx.core.app.ActivityCompat
import androidx.core.content.ContextCompat
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel
import java.util.Locale

class MainActivity : FlutterActivity(), TextToSpeech.OnInitListener {
    companion object {
        private const val CHANNEL = "businessos/voice"
        private const val REQ_RECOGNIZE_SPEECH = 4101
        private const val REQ_AUDIO_PERMISSION = 4102
    }

    private var tts: TextToSpeech? = null
    private var ttsReady: Boolean = false
    private var pendingSpeakText: String? = null
    private var pendingSpeakLang: String = "en"
    private var pendingSpeechResult: MethodChannel.Result? = null
    private var pendingSpeechLang: String = "en"
    private var speechRecognizer: SpeechRecognizer? = null

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        tts = TextToSpeech(this, this)

        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, CHANNEL)
            .setMethodCallHandler { call, result ->
                when (call.method) {
                    "listen" -> {
                        val lang = call.argument<String>("language") ?: "en"
                        startVoiceCapture(lang, result)
                    }
                    "speak" -> {
                        val text = call.argument<String>("text") ?: ""
                        val lang = call.argument<String>("language") ?: "en"
                        speakText(text, lang)
                        result.success(true)
                    }
                    "stopSpeaking" -> {
                        tts?.stop()
                        result.success(true)
                    }
                    else -> result.notImplemented()
                }
            }
    }

    private fun startVoiceCapture(lang: String, result: MethodChannel.Result) {
        if (pendingSpeechResult != null) {
            result.error("BUSY", "Speech recognition already in progress", null)
            return
        }
        pendingSpeechResult = result
        pendingSpeechLang = lang

        val localeTag = when (lang) {
            "ur" -> "ur-PK"
            "roman_ur" -> "en-PK"
            else -> "en-US"
        }

        val intent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
            putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
            putExtra(RecognizerIntent.EXTRA_LANGUAGE, localeTag)
            putExtra(RecognizerIntent.EXTRA_PROMPT, "Speak your BusinessOS command...")
        }

        if (intent.resolveActivity(packageManager) != null) {
            startActivityForResult(intent, REQ_RECOGNIZE_SPEECH)
            return
        }

        // Fallback to in-process SpeechRecognizer if available
        if (ContextCompat.checkSelfPermission(this, Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            ActivityCompat.requestPermissions(this, arrayOf(Manifest.permission.RECORD_AUDIO), REQ_AUDIO_PERMISSION)
            return
        }
        startDirectRecognizer(localeTag)
    }

    private fun startDirectRecognizer(localeTag: String) {
        val res = pendingSpeechResult ?: return
        if (!SpeechRecognizer.isRecognitionAvailable(this)) {
            pendingSpeechResult = null
            res.error(
                "UNAVAILABLE",
                "Speech recognition service is not installed on this device/emulator. Type or edit your command directly.",
                null
            )
            return
        }

        speechRecognizer?.destroy()
        speechRecognizer = SpeechRecognizer.createSpeechRecognizer(this).apply {
            setRecognitionListener(object : RecognitionListener {
                override fun onReadyForSpeech(params: Bundle?) {}
                override fun onBeginningOfSpeech() {}
                override fun onRmsChanged(rmsdB: Float) {}
                override fun onBufferReceived(buffer: ByteArray?) {}
                override fun onEndOfSpeech() {}
                override fun onPartialResults(partialResults: Bundle?) {}
                override fun onEvent(eventType: Int, params: Bundle?) {}

                override fun onError(error: Int) {
                    val active = pendingSpeechResult ?: return
                    pendingSpeechResult = null
                    active.error("STT_ERROR", "Speech recognizer error ($error)", null)
                }

                override fun onResults(results: Bundle?) {
                    val active = pendingSpeechResult ?: return
                    pendingSpeechResult = null
                    val matches = results?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)
                    val scores = results?.getFloatArray(SpeechRecognizer.CONFIDENCE_SCORES)
                    val top = matches?.firstOrNull() ?: ""
                    val conf = if (scores != null && scores.isNotEmpty() && scores[0] >= 0f) scores[0].toDouble() else 0.9
                    active.success(mapOf("text" to top, "confidence" to conf))
                }
            })
        }

        val recognizerIntent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
            putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
            putExtra(RecognizerIntent.EXTRA_LANGUAGE, localeTag)
        }
        speechRecognizer?.startListening(recognizerIntent)
    }

    override fun onRequestPermissionsResult(
        requestCode: Int,
        permissions: Array<out String>,
        grantResults: IntArray
    ) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults)
        if (requestCode == REQ_AUDIO_PERMISSION) {
            val granted = grantResults.isNotEmpty() && grantResults[0] == PackageManager.PERMISSION_GRANTED
            if (granted) {
                val localeTag = when (pendingSpeechLang) {
                    "ur" -> "ur-PK"
                    "roman_ur" -> "en-PK"
                    else -> "en-US"
                }
                startDirectRecognizer(localeTag)
            } else {
                val active = pendingSpeechResult
                pendingSpeechResult = null
                active?.error("PERMISSION_DENIED", "Microphone permission denied", null)
            }
        }
    }

    @Deprecated("Deprecated in Java")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        if (requestCode == REQ_RECOGNIZE_SPEECH) {
            val active = pendingSpeechResult ?: return
            pendingSpeechResult = null
            if (resultCode == Activity.RESULT_OK && data != null) {
                val matches = data.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS)
                val scores = data.getFloatArrayExtra(RecognizerIntent.EXTRA_CONFIDENCE_SCORES)
                val top = matches?.firstOrNull() ?: ""
                val conf = if (scores != null && scores.isNotEmpty() && scores[0] >= 0f) scores[0].toDouble() else 0.92
                active.success(mapOf("text" to top, "confidence" to conf))
            } else {
                active.success(mapOf("text" to "", "confidence" to 1.0))
            }
        }
    }

    override fun onInit(status: Int) {
        if (status == TextToSpeech.SUCCESS) {
            ttsReady = true
            pendingSpeakText?.let { text ->
                speakText(text, pendingSpeakLang)
                pendingSpeakText = null
            }
        }
    }

    private fun speakText(text: String, lang: String) {
        if (!ttsReady) {
            pendingSpeakText = text
            pendingSpeakLang = lang
            return
        }
        val locale = if (lang == "ur") Locale("ur", "PK") else Locale.US
        tts?.language = locale
        tts?.speak(text, TextToSpeech.QUEUE_FLUSH, null, "businessos-tts")
    }

    override fun onDestroy() {
        speechRecognizer?.destroy()
        tts?.stop()
        tts?.shutdown()
        super.onDestroy()
    }
}
