import AVFoundation
import Flutter
import Speech
import UIKit

@main
@objc class AppDelegate: FlutterAppDelegate {
  private let synthesizer = AVSpeechSynthesizer()
  private var speechRecognizer: SFSpeechRecognizer?
  private var recognitionRequest: SFSpeechAudioBufferRecognitionRequest?
  private var recognitionTask: SFSpeechRecognitionTask?
  private let audioEngine = AVAudioEngine()

  override func application(
    _ application: UIApplication,
    didFinishLaunchingWithOptions launchOptions: [UIApplication.LaunchOptionsKey: Any]?
  ) -> Bool {
    GeneratedPluginRegistrant.register(with: self)

    if let controller = window?.rootViewController as? FlutterViewController {
      let channel = FlutterMethodChannel(
        name: "businessos/voice",
        binaryMessenger: controller.binaryMessenger
      )
      channel.setMethodCallHandler { [weak self] call, result in
        guard let self = self else { return }
        switch call.method {
        case "listen":
          let args = call.arguments as? [String: Any]
          let lang = args?["language"] as? String ?? "en"
          self.startListening(language: lang, result: result)
        case "speak":
          let args = call.arguments as? [String: Any]
          let text = args?["text"] as? String ?? ""
          let lang = args?["language"] as? String ?? "en"
          self.speak(text: text, language: lang)
          result(true)
        case "stopSpeaking":
          self.synthesizer.stopSpeaking(at: .immediate)
          result(true)
        default:
          result(FlutterMethodNotImplemented)
        }
      }
    }

    return super.application(application, didFinishLaunchingWithOptions: launchOptions)
  }

  private func speak(text: String, language: String) {
    guard !text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else { return }
    if synthesizer.isSpeaking {
      synthesizer.stopSpeaking(at: .immediate)
    }
    let utterance = AVSpeechUtterance(string: text)
    utterance.voice = AVSpeechSynthesisVoice(language: language == "ur" ? "ur-PK" : "en-US")
    synthesizer.speak(utterance)
  }

  private func startListening(language: String, result: @escaping FlutterResult) {
    SFSpeechRecognizer.requestAuthorization { [weak self] authStatus in
      DispatchQueue.main.async {
        guard let self = self else { return }
        guard authStatus == .authorized else {
          result(FlutterError(
            code: "PERMISSION_DENIED",
            message: "Speech recognition permission not granted. Enable it in Settings or type your command.",
            details: nil
          ))
          return
        }

        let localeId = language == "ur" ? "ur-PK" : (language == "roman_ur" ? "en-PK" : "en-US")
        self.speechRecognizer = SFSpeechRecognizer(locale: Locale(identifier: localeId)) ?? SFSpeechRecognizer()
        guard let recognizer = self.speechRecognizer, recognizer.isAvailable else {
          result(FlutterError(
            code: "UNAVAILABLE",
            message: "Speech recognizer unavailable right now. Type or edit your command directly.",
            details: nil
          ))
          return
        }

        self.audioEngine.stop()
        self.audioEngine.inputNode.removeTap(onBus: 0)
        self.recognitionTask?.cancel()

        do {
          let session = AVAudioSession.sharedInstance()
          try session.setCategory(.record, mode: .measurement, options: .duckOthers)
          try session.setActive(true, options: .notifyOthersOnDeactivation)

          let request = SFSpeechAudioBufferRecognitionRequest()
          request.shouldReportPartialResults = false
          self.recognitionRequest = request

          let inputNode = self.audioEngine.inputNode
          let format = inputNode.outputFormat(forBus: 0)
          inputNode.installTap(onBus: 0, bufferSize: 1024, format: format) { buffer, _ in
            request.append(buffer)
          }

          self.audioEngine.prepare()
          try self.audioEngine.start()

          var resolved = false
          self.recognitionTask = recognizer.recognitionTask(with: request) { [weak self] res, err in
            guard let self = self else { return }
            if let res = res, res.isFinal, !resolved {
              resolved = true
              self.stopAudioCapture()
              result([
                "text": res.bestTranscription.formattedString,
                "confidence": 0.92,
              ])
            } else if err != nil, !resolved {
              resolved = true
              self.stopAudioCapture()
              result(FlutterError(
                code: "STT_ERROR",
                message: "Could not recognize speech. Type or edit your command directly.",
                details: nil
              ))
            }
          }

          DispatchQueue.main.asyncAfter(deadline: .now() + 6.0) { [weak self] in
            self?.recognitionRequest?.endAudio()
          }
        } catch {
          self.stopAudioCapture()
          result(FlutterError(
            code: "AUDIO_ERROR",
            message: "Could not start microphone capture. Type your command directly.",
            details: nil
          ))
        }
      }
    }
  }

  private func stopAudioCapture() {
    if audioEngine.isRunning {
      audioEngine.stop()
    }
    audioEngine.inputNode.removeTap(onBus: 0)
    recognitionRequest?.endAudio()
    recognitionRequest = nil
    recognitionTask = nil
  }
}
