import 'dart:typed_data';

import 'package:file_picker/file_picker.dart';
import 'package:image_picker/image_picker.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/recycle_api_client.dart';
import '../easter_eggs/easter_egg.dart';

const Map<String, String> chatLanguageLabels = {
  'auto': '🌐 자동 (Auto)',
  'ko': '🇰🇷 한국어',
  'en': '🇺🇸 English',
  'zh-CN': '🇨🇳 中文(简体)',
  'zh-TW': '🇹🇼 中文(繁體)',
  'vi': '🇻🇳 Tiếng Việt',
  'th': '🇹🇭 ภาษาไทย',
  'ja': '🇯🇵 日本語',
  'uz': '🇺🇿 Oʻzbekcha',
  'ru': '🇷🇺 Русский',
};

enum PhotoSourceOption { camera, gallery, file }

class PickedPhotoData {
  const PickedPhotoData({required this.bytes, required this.name});

  final Uint8List bytes;
  final String name;
}

typedef PhotoPickerHandler = Future<PickedPhotoData?> Function(
  PhotoSourceOption source,
);

class UiChatMessage {
  UiChatMessage({
    required this.isUser,
    this.text = '',
    this.imageBytes,
    this.answer,
    this.easterEggType,
    this.feedbackRating,
  });

  final bool isUser;
  final String text;
  final Uint8List? imageBytes;
  final DisposalAnswer? answer;
  final String? easterEggType;
  String? feedbackRating;
}

/// 분리배출 상담 탭의 상태와 API 스트리밍·사진 첨부 로직을 관리하는 컨트롤러.
class ChatController extends ChangeNotifier {
  ChatController({
    required this.apiClient,
    required this.onSirenTriggered,
    required this.onMeasuredTurn,
    this.photoPicker,
    ImagePicker? imagePicker,
  }) : _picker = imagePicker ?? ImagePicker();

  final RecycleApiClient apiClient;
  final VoidCallback onSirenTriggered;
  final void Function(double elapsedSeconds, bool isFallback) onMeasuredTurn;
  final PhotoPickerHandler? photoPicker;
  final ImagePicker _picker;

  final List<UiChatMessage> messages = [];
  String sessionId = _newSessionId();
  String selectedLang = 'auto';
  bool isSending = false;
  String? liveStatus;
  Uint8List? pendingImageBytes;
  String pendingImageName = 'upload.jpg';
  bool _disposed = false;

  static String _newSessionId() => 'fl-${DateTime.now().millisecondsSinceEpoch}';

  void _notifyIfAlive() {
    if (!_disposed) {
      notifyListeners();
    }
  }

  @override
  void dispose() {
    _disposed = true;
    super.dispose();
  }

  void setLanguage(String lang) {
    if (selectedLang == lang) return;
    selectedLang = lang;
    _notifyIfAlive();
  }

  void clearPendingImage() {
    pendingImageBytes = null;
    _notifyIfAlive();
  }

  void resetChat() {
    if (isSending) return;
    messages.clear();
    sessionId = _newSessionId();
    pendingImageBytes = null;
    _notifyIfAlive();
  }

  void loadSession(String sid, List<UiChatMessage> loaded) {
    sessionId = sid;
    messages
      ..clear()
      ..addAll(loaded);
    _notifyIfAlive();
  }

  void handleDeletedSession(String sid) {
    if (sid != sessionId) return;
    messages.clear();
    sessionId = _newSessionId();
    _notifyIfAlive();
  }

  Future<PickedPhotoData?> _defaultPickPhotoBySource(
    PhotoSourceOption source,
  ) async {
    if (source == PhotoSourceOption.file) {
      final files = await FilePicker.pickFiles(
        type: FileType.custom,
        allowedExtensions: const ['jpg', 'jpeg', 'png', 'webp', 'bmp', 'gif'],
      );
      if (files.isEmpty) return null;
      final file = files.first;
      final bytes = await file.readAsBytes();
      return PickedPhotoData(
        bytes: bytes,
        name: file.name.isNotEmpty ? file.name : 'upload.jpg',
      );
    }

    final picked = await _picker.pickImage(
      source: source == PhotoSourceOption.camera
          ? ImageSource.camera
          : ImageSource.gallery,
      maxWidth: 1600,
      imageQuality: 85,
    );
    if (picked == null) return null;
    return PickedPhotoData(
      bytes: await picked.readAsBytes(),
      name: picked.name.isNotEmpty ? picked.name : 'upload.jpg',
    );
  }

  Future<bool> pickPhoto(PhotoSourceOption source) async {
    final handler = photoPicker ?? _defaultPickPhotoBySource;
    final data = await handler(source);
    if (data == null || _disposed) return false;
    pendingImageBytes = data.bytes;
    pendingImageName = data.name;
    _notifyIfAlive();
    return true;
  }

  List<Map<String, String>> _buildHistoryPayload() {
    final recent = <Map<String, String>>[];
    for (final m in messages.reversed.take(6).toList().reversed) {
      if (m.easterEggType != null) continue;
      if (m.isUser && m.text.isNotEmpty) {
        recent.add({'role': 'user', 'content': m.text});
      } else if (!m.isUser && m.answer != null) {
        recent.add({'role': 'assistant', 'content': m.answer!.summaryText});
      } else if (!m.isUser && m.text.isNotEmpty) {
        recent.add({'role': 'assistant', 'content': m.text});
      }
    }
    return recent;
  }

  Future<void> sendQuery({
    required RegionSelection region,
    required String inputText,
    String? overrideQuery,
    bool photoOnly = false,
    VoidCallback? onBeforeStream,
  }) async {
    final image = photoOnly || overrideQuery == null ? pendingImageBytes : null;
    final imageName = pendingImageName;
    final trimmedInput = inputText.trim();
    final rawText = overrideQuery ??
        (trimmedInput.isNotEmpty
            ? trimmedInput
            : (image != null ? '사진 속 품목의 분리배출 방법을 알려주세요.' : ''));
    if (rawText.isEmpty && image == null) return;
    if (isSending) return;

    final historyPayload = _buildHistoryPayload();
    messages.add(UiChatMessage(isUser: true, text: rawText, imageBytes: image));
    pendingImageBytes = null;
    isSending = true;
    liveStatus = image != null ? '사진을 분석하고 있습니다...' : '질의를 분석하고 있습니다...';
    _notifyIfAlive();
    onBeforeStream?.call();

    if (image == null) {
      final egg = detectChatEasterEgg(rawText);
      if (egg != null) {
        if (egg.type == 'siren') {
          onSirenTriggered();
        }
        messages.add(
          UiChatMessage(
            isUser: false,
            text: egg.answer,
            easterEggType: egg.type,
          ),
        );
        isSending = false;
        liveStatus = null;
        _notifyIfAlive();
        onBeforeStream?.call();
        return;
      }
    }

    final sw = Stopwatch()..start();
    try {
      DisposalAnswer? finalAnswer;
      String? errorDetail;

      final stream = image != null
          ? apiClient.streamVisionChat(
              query: rawText,
              imageBytes: image,
              filename: imageName,
              region: region.regionText,
              sessionId: sessionId,
              lang: selectedLang,
              history: historyPayload,
            )
          : apiClient.streamChat(
              query: rawText,
              region: region.regionText,
              sessionId: sessionId,
              lang: selectedLang,
              history: historyPayload,
            );

      await for (final event in stream) {
        if (_disposed) return;
        if (event.statusLabel != null) {
          liveStatus = event.statusLabel;
          _notifyIfAlive();
        } else if (event.answer != null) {
          finalAnswer = event.answer;
        } else if (event.errorDetail != null) {
          errorDetail = event.errorDetail;
        }
      }

      sw.stop();
      if (_disposed) return;
      if (finalAnswer != null) {
        onMeasuredTurn(sw.elapsedMilliseconds / 1000.0, finalAnswer.isFallback);
      }
      messages.add(
        finalAnswer != null
            ? UiChatMessage(isUser: false, answer: finalAnswer)
            : UiChatMessage(
                isUser: false,
                text: errorDetail ?? '답변을 처리하지 못했습니다.',
              ),
      );
      _notifyIfAlive();
    } catch (e) {
      if (_disposed) return;
      messages.add(
        UiChatMessage(
          isUser: false,
          text: '요청 처리 중 오류가 발생했습니다: $e',
        ),
      );
      _notifyIfAlive();
    } finally {
      if (!_disposed) {
        isSending = false;
        liveStatus = null;
        _notifyIfAlive();
        onBeforeStream?.call();
      }
    }
  }

  Future<void> submitFeedback({
    required int msgIdx,
    required String rating,
    required RegionSelection region,
  }) async {
    final msg = messages[msgIdx];
    if (msg.feedbackRating == rating) return;
    final prevQuery = msgIdx > 0 && messages[msgIdx - 1].isUser
        ? messages[msgIdx - 1].text
        : '(질문)';
    await apiClient.submitFeedback(
      query: prevQuery,
      rating: rating,
      sessionId: sessionId,
      answerSummary: msg.answer?.summaryText ?? msg.text,
      region: region.regionText,
      isFallback: msg.answer?.isFallback ?? false,
    );
    if (_disposed) return;
    msg.feedbackRating = rating;
    _notifyIfAlive();
  }
}
