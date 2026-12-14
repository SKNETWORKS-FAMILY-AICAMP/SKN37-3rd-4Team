import 'dart:typed_data';

import 'package:file_picker/file_picker.dart';
import 'package:image_picker/image_picker.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/recycle_api_client.dart';
import '../easter_eggs/easter_egg.dart';

enum PhotoSourceOption { camera, gallery, file }

class PickedPhotoData {
  const PickedPhotoData({required this.bytes, required this.name});

  final Uint8List bytes;
  final String name;
}

typedef PhotoPickerHandler = Future<PickedPhotoData?> Function(
  PhotoSourceOption source,
);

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

class ChatSection extends StatefulWidget {
  const ChatSection({
    super.key,
    required this.apiClient,
    required this.region,
    required this.onSirenTriggered,
    required this.onMeasuredTurn,
    this.photoPicker,
  });

  final RecycleApiClient apiClient;
  final RegionSelection region;
  final VoidCallback onSirenTriggered;
  final void Function(double elapsedSeconds, bool isFallback) onMeasuredTurn;
  final PhotoPickerHandler? photoPicker;

  @override
  State<ChatSection> createState() => _ChatSectionState();
}

class _ChatSectionState extends State<ChatSection> {
  final TextEditingController _queryController = TextEditingController();
  final ScrollController _scrollController = ScrollController();
  final ImagePicker _picker = ImagePicker();
  final List<UiChatMessage> _messages = [];

  String _sessionId = _newSessionId();
  String _selectedLang = 'auto';
  bool _isSending = false;
  String? _liveStatus;
  Uint8List? _pendingImageBytes;
  String _pendingImageName = 'upload.jpg';

  static String _newSessionId() => 'fl-${DateTime.now().millisecondsSinceEpoch}';

  static const _examples = [
    '페트병은 어떻게 버려?',
    '소파 버리는 비용은 얼마야?',
    '우리 동네 배출 요일을 알려줘.',
  ];

  @override
  void dispose() {
    _queryController.dispose();
    _scrollController.dispose();
    super.dispose();
  }

  void _scrollToBottom() {
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (_scrollController.hasClients) {
        _scrollController.animateTo(
          _scrollController.position.maxScrollExtent,
          duration: const Duration(milliseconds: 220),
          curve: Curves.easeOut,
        );
      }
    });
  }

  void _resetChat() {
    if (_isSending) return;
    setState(() {
      _messages.clear();
      _sessionId = _newSessionId();
      _pendingImageBytes = null;
    });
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

  Future<void> _pickPhoto() async {
    final chosenSource = await showModalBottomSheet<PhotoSourceOption>(
      context: context,
      showDragHandle: true,
      builder: (ctx) => SafeArea(
        child: Padding(
          padding: const EdgeInsets.fromLTRB(12, 0, 12, 16),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              const Padding(
                padding: EdgeInsets.symmetric(horizontal: 8, vertical: 6),
                child: Text(
                  '📸 사진 첨부 방식 선택',
                  style: TextStyle(fontSize: 16, fontWeight: FontWeight.w700),
                ),
              ),
              ListTile(
                leading: const Icon(Icons.photo_camera_outlined),
                title: const Text('카메라로 바로 찍기'),
                subtitle: const Text('지금 촬영해서 바로 분리배출 질문하기'),
                onTap: () => Navigator.of(ctx).pop(PhotoSourceOption.camera),
              ),
              ListTile(
                leading: const Icon(Icons.photo_library_outlined),
                title: const Text('갤러리에서 선택'),
                subtitle: const Text('사진 앨범에서 이미지 고르기'),
                onTap: () => Navigator.of(ctx).pop(PhotoSourceOption.gallery),
              ),
              ListTile(
                leading: const Icon(Icons.folder_open_outlined),
                title: const Text('내 파일에서 선택'),
                subtitle: const Text('다운로드·문서 폴더의 이미지 파일 불러오기'),
                onTap: () => Navigator.of(ctx).pop(PhotoSourceOption.file),
              ),
            ],
          ),
        ),
      ),
    );
    if (chosenSource == null) return;

    try {
      final handler = widget.photoPicker ?? _defaultPickPhotoBySource;
      final data = await handler(chosenSource);
      if (data == null || !mounted) return;
      setState(() {
        _pendingImageBytes = data.bytes;
        _pendingImageName = data.name;
      });
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('사진을 불러오지 못했습니다: $e')),
      );
    }
  }

  List<Map<String, String>> _buildHistoryPayload() {
    final recent = <Map<String, String>>[];
    for (final m in _messages.reversed.take(6).toList().reversed) {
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

  Future<void> _sendQuery([String? overrideQuery, bool photoOnly = false]) async {
    final image = photoOnly || overrideQuery == null ? _pendingImageBytes : null;
    final imageName = _pendingImageName;
    final rawText = overrideQuery ??
        (_queryController.text.trim().isNotEmpty
            ? _queryController.text.trim()
            : (image != null ? '사진 속 품목의 분리배출 방법을 알려주세요.' : ''));
    if (rawText.isEmpty && image == null) return;
    if (_isSending) return;

    if (overrideQuery == null) {
      _queryController.clear();
    }

    final historyPayload = _buildHistoryPayload();
    setState(() {
      _messages.add(UiChatMessage(isUser: true, text: rawText, imageBytes: image));
      _pendingImageBytes = null;
      _isSending = true;
      _liveStatus = image != null ? '사진을 분석하고 있습니다...' : '질의를 분석하고 있습니다...';
    });
    _scrollToBottom();

    if (image == null) {
      final egg = detectChatEasterEgg(rawText);
      if (egg != null) {
        if (egg.type == 'siren') {
          widget.onSirenTriggered();
        }
        setState(() {
          _messages.add(
            UiChatMessage(
              isUser: false,
              text: egg.answer,
              easterEggType: egg.type,
            ),
          );
          _isSending = false;
          _liveStatus = null;
        });
        _scrollToBottom();
        return;
      }
    }

    final sw = Stopwatch()..start();
    try {
      DisposalAnswer? finalAnswer;
      String? errorDetail;

      final stream = image != null
          ? widget.apiClient.streamVisionChat(
              query: rawText,
              imageBytes: image,
              filename: imageName,
              region: widget.region.regionText,
              sessionId: _sessionId,
              lang: _selectedLang,
              history: historyPayload,
            )
          : widget.apiClient.streamChat(
              query: rawText,
              region: widget.region.regionText,
              sessionId: _sessionId,
              lang: _selectedLang,
              history: historyPayload,
            );

      await for (final event in stream) {
        if (!mounted) return;
        if (event.statusLabel != null) {
          setState(() => _liveStatus = event.statusLabel);
        } else if (event.answer != null) {
          finalAnswer = event.answer;
        } else if (event.errorDetail != null) {
          errorDetail = event.errorDetail;
        }
      }

      sw.stop();
      if (!mounted) return;
      if (finalAnswer != null) {
        widget.onMeasuredTurn(sw.elapsedMilliseconds / 1000.0, finalAnswer.isFallback);
      }
      setState(() {
        if (finalAnswer != null) {
          _messages.add(UiChatMessage(isUser: false, answer: finalAnswer));
        } else {
          _messages.add(
            UiChatMessage(
              isUser: false,
              text: errorDetail ?? '답변을 처리하지 못했습니다.',
            ),
          );
        }
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _messages.add(
          UiChatMessage(
            isUser: false,
            text: '요청 처리 중 오류가 발생했습니다: $e',
          ),
        );
      });
    } finally {
      if (mounted) {
        setState(() {
          _isSending = false;
          _liveStatus = null;
        });
        _scrollToBottom();
      }
    }
  }

  Future<void> _sendFeedback(int msgIdx, String rating) async {
    final msg = _messages[msgIdx];
    if (msg.feedbackRating == rating) return;
    final prevQuery = msgIdx > 0 && _messages[msgIdx - 1].isUser
        ? _messages[msgIdx - 1].text
        : '(질문)';
    try {
      await widget.apiClient.submitFeedback(
        query: prevQuery,
        rating: rating,
        sessionId: _sessionId,
        answerSummary: msg.answer?.summaryText ?? msg.text,
        region: widget.region.regionText,
        isFallback: msg.answer?.isFallback ?? false,
      );
      if (!mounted) return;
      setState(() => msg.feedbackRating = rating);
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('피드백이 저장되었습니다.'), duration: Duration(seconds: 1)),
      );
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('피드백 저장 실패: $e')),
      );
    }
  }

  Future<void> _openHistoryAndRulesSheet() async {
    await showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      builder: (ctx) => _HistoryAndRulesSheet(
        apiClient: widget.apiClient,
        currentSessionId: _sessionId,
        hasMessages: _messages.isNotEmpty,
        onLoadSession: (sid, loaded) {
          setState(() {
            _sessionId = sid;
            _messages
              ..clear()
              ..addAll(loaded);
          });
          Navigator.of(ctx).pop();
        },
        onDeletedSession: (sid) {
          if (sid == _sessionId) {
            setState(() {
              _messages.clear();
              _sessionId = _newSessionId();
            });
          }
        },
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final colorScheme = Theme.of(context).colorScheme;
    return Column(
      children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(12, 4, 12, 4),
          child: Row(
            children: [
              const Expanded(
                child: Text(
                  '분리배출 상담',
                  style: TextStyle(fontSize: 16, fontWeight: FontWeight.w800),
                ),
              ),
              PopupMenuButton<String>(
                enabled: !_isSending,
                initialValue: _selectedLang,
                onSelected: (val) => setState(() => _selectedLang = val),
                itemBuilder: (_) => chatLanguageLabels.entries
                    .map((e) => PopupMenuItem(value: e.key, child: Text(e.value)))
                    .toList(),
                child: Container(
                  padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 5),
                  decoration: BoxDecoration(
                    border: Border.all(color: Colors.black26),
                    borderRadius: BorderRadius.circular(16),
                  ),
                  child: Text(
                    chatLanguageLabels[_selectedLang] ?? '🌐 자동',
                    style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w600),
                  ),
                ),
              ),
              const SizedBox(width: 6),
              OutlinedButton.icon(
                onPressed: _isSending ? null : _openHistoryAndRulesSheet,
                icon: const Icon(Icons.history, size: 15),
                label: const Text('기록·규칙', style: TextStyle(fontSize: 12)),
                style: OutlinedButton.styleFrom(
                  visualDensity: VisualDensity.compact,
                  padding: const EdgeInsets.symmetric(horizontal: 8),
                ),
              ),
              const SizedBox(width: 6),
              OutlinedButton(
                onPressed: _isSending ? null : _resetChat,
                style: OutlinedButton.styleFrom(
                  visualDensity: VisualDensity.compact,
                  padding: const EdgeInsets.symmetric(horizontal: 8),
                ),
                child: const Text('새 대화', style: TextStyle(fontSize: 12)),
              ),
            ],
          ),
        ),
        Expanded(
          child: Container(
            margin: const EdgeInsets.symmetric(horizontal: 12),
            decoration: BoxDecoration(
              color: Colors.white,
              borderRadius: BorderRadius.circular(16),
              border: Border.all(color: const Color(0xFF2F6B57), width: 1.8),
            ),
            child: Column(
              children: [
                Expanded(
                  child: _messages.isEmpty
                      ? ListView(
                          padding: const EdgeInsets.all(14),
                          children: [
                            const Text(
                              '♻️ 안녕하세요! 버리려는 물건을 질문하거나 사진을 보내주세요.',
                              style: TextStyle(fontWeight: FontWeight.w600),
                            ),
                            const SizedBox(height: 12),
                            const Text('추천 질문',
                                style: TextStyle(fontSize: 12, color: Colors.black54)),
                            const SizedBox(height: 6),
                            for (final q in _examples)
                              Padding(
                                padding: const EdgeInsets.only(bottom: 6),
                                child: OutlinedButton(
                                  onPressed: _isSending ? null : () => _sendQuery(q),
                                  child: Align(
                                    alignment: Alignment.centerLeft,
                                    child: Text(q),
                                  ),
                                ),
                              ),
                          ],
                        )
                      : ListView.builder(
                          controller: _scrollController,
                          padding: const EdgeInsets.all(12),
                          itemCount: _messages.length + (_isSending ? 1 : 0),
                          itemBuilder: (context, index) {
                            if (index >= _messages.length) {
                              return Card(
                                color: const Color(0xFFF0FDF4),
                                child: ListTile(
                                  dense: true,
                                  leading: const SizedBox(
                                    width: 18,
                                    height: 18,
                                    child: CircularProgressIndicator(strokeWidth: 2),
                                  ),
                                  title: Text(_liveStatus ?? '생각중...'),
                                ),
                              );
                            }
                            final msg = _messages[index];
                            if (msg.isUser) {
                              return Align(
                                alignment: Alignment.centerRight,
                                child: Container(
                                  margin: const EdgeInsets.only(bottom: 8, left: 48),
                                  padding: const EdgeInsets.all(10),
                                  decoration: BoxDecoration(
                                    color: colorScheme.primary,
                                    borderRadius: BorderRadius.circular(14),
                                  ),
                                  child: Column(
                                    crossAxisAlignment: CrossAxisAlignment.end,
                                    children: [
                                      if (msg.imageBytes != null) ...[
                                        ClipRRect(
                                          borderRadius: BorderRadius.circular(8),
                                          child: Image.memory(
                                            msg.imageBytes!,
                                            width: 160,
                                            fit: BoxFit.cover,
                                          ),
                                        ),
                                        const SizedBox(height: 6),
                                      ],
                                      Text(
                                        msg.text,
                                        style: TextStyle(color: colorScheme.onPrimary),
                                      ),
                                    ],
                                  ),
                                ),
                              );
                            }
                            if (msg.easterEggType != null) {
                              return Padding(
                                padding: const EdgeInsets.only(bottom: 8),
                                child: EasterEggChatCard(eggType: msg.easterEggType!),
                              );
                            }
                            return _AssistantResponseCard(
                              message: msg,
                              onFeedback: (rating) => _sendFeedback(index, rating),
                            );
                          },
                        ),
                ),
                if (_pendingImageBytes != null)
                  Container(
                    padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
                    decoration: const BoxDecoration(
                      color: Color(0xFFF6FAF7),
                      border: Border(top: BorderSide(color: Color(0xFFE5E7EB))),
                    ),
                    child: Row(
                      children: [
                        ClipRRect(
                          borderRadius: BorderRadius.circular(6),
                          child: Image.memory(
                            _pendingImageBytes!,
                            width: 48,
                            height: 48,
                            fit: BoxFit.cover,
                          ),
                        ),
                        const SizedBox(width: 8),
                        Expanded(
                          child: FilledButton.tonal(
                            onPressed: _isSending ? null : () => _sendQuery(null, true),
                            child: const Text('사진만 보내기'),
                          ),
                        ),
                        IconButton(
                          onPressed: () => setState(() => _pendingImageBytes = null),
                          icon: const Icon(Icons.close, size: 18),
                        ),
                      ],
                    ),
                  ),
                Padding(
                  padding: const EdgeInsets.fromLTRB(8, 6, 8, 8),
                  child: Row(
                    children: [
                      IconButton.outlined(
                        onPressed: _isSending ? null : _pickPhoto,
                        icon: const Icon(Icons.add_photo_alternate_outlined),
                        tooltip: '사진 첨부',
                      ),
                      const SizedBox(width: 6),
                      Expanded(
                        child: TextField(
                          controller: _queryController,
                          enabled: !_isSending,
                          minLines: 1,
                          maxLines: 4,
                          textInputAction: TextInputAction.send,
                          onSubmitted: (_) => _sendQuery(),
                          decoration: const InputDecoration(
                            isDense: true,
                            border: OutlineInputBorder(),
                            hintText: '분리배출 질문 입력 (다국어 가능)',
                          ),
                        ),
                      ),
                      const SizedBox(width: 6),
                      IconButton.filled(
                        onPressed: _isSending ? null : () => _sendQuery(),
                        icon: const Icon(Icons.arrow_upward),
                      ),
                    ],
                  ),
                ),
              ],
            ),
          ),
        ),
        const SizedBox(height: 6),
      ],
    );
  }
}

class _AssistantResponseCard extends StatelessWidget {
  const _AssistantResponseCard({
    required this.message,
    required this.onFeedback,
  });

  final UiChatMessage message;
  final void Function(String rating) onFeedback;

  @override
  Widget build(BuildContext context) {
    final ans = message.answer;
    return Card(
      margin: const EdgeInsets.only(bottom: 10, right: 20),
      color: const Color(0xFFF8FAFC),
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            if (ans != null) ...[
              Text(
                '${ans.item} · ${ans.disposalCategory}',
                style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w700),
              ),
              const SizedBox(height: 6),
              for (var i = 0; i < ans.steps.length; i++)
                Padding(
                  padding: const EdgeInsets.only(bottom: 4),
                  child: Text('${i + 1}. ${ans.steps[i]}'),
                ),
              if (ans.warnings.isNotEmpty) ...[
                const SizedBox(height: 4),
                for (final w in ans.warnings)
                  Text('• $w', style: const TextStyle(color: Color(0xFF991B1B))),
              ],
              if (ans.localOrFacilityNote != null &&
                  ans.localOrFacilityNote!.trim().isNotEmpty) ...[
                const SizedBox(height: 6),
                Text(
                  ans.localOrFacilityNote!,
                  style: const TextStyle(fontSize: 12, color: Color(0xFF2F6B57)),
                ),
              ],
              if (ans.citations.isNotEmpty)
                ExpansionTile(
                  tilePadding: EdgeInsets.zero,
                  dense: true,
                  title: const Text('출처 및 검색 근거', style: TextStyle(fontSize: 12)),
                  children: ans.citations
                      .map(
                        (c) => Align(
                          alignment: Alignment.centerLeft,
                          child: Padding(
                            padding: const EdgeInsets.only(bottom: 4),
                            child: Text('• ${c.title} (${c.docId})',
                                style: const TextStyle(fontSize: 11)),
                          ),
                        ),
                      )
                      .toList(),
                ),
            ] else
              Text(message.text),
            const SizedBox(height: 6),
            Row(
              children: [
                const Text('답변 평가: ', style: TextStyle(fontSize: 11, color: Colors.black54)),
                ChoiceChip(
                  label: const Text('도움 됨', style: TextStyle(fontSize: 11)),
                  selected: message.feedbackRating == 'helpful',
                  onSelected: (_) => onFeedback('helpful'),
                  visualDensity: VisualDensity.compact,
                ),
                const SizedBox(width: 6),
                ChoiceChip(
                  label: const Text('도움 안 됨', style: TextStyle(fontSize: 11)),
                  selected: message.feedbackRating == 'unhelpful',
                  onSelected: (_) => onFeedback('unhelpful'),
                  visualDensity: VisualDensity.compact,
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }
}

class _HistoryAndRulesSheet extends StatefulWidget {
  const _HistoryAndRulesSheet({
    required this.apiClient,
    required this.currentSessionId,
    required this.hasMessages,
    required this.onLoadSession,
    required this.onDeletedSession,
  });

  final RecycleApiClient apiClient;
  final String currentSessionId;
  final bool hasMessages;
  final void Function(String sessionId, List<UiChatMessage> messages) onLoadSession;
  final void Function(String sessionId) onDeletedSession;

  @override
  State<_HistoryAndRulesSheet> createState() => _HistoryAndRulesSheetState();
}

class _HistoryAndRulesSheetState extends State<_HistoryAndRulesSheet> {
  final TextEditingController _searchController = TextEditingController();
  final TextEditingController _renameController = TextEditingController();
  final TextEditingController _spaceNameController = TextEditingController();
  final TextEditingController _rulesController = TextEditingController();

  List<SessionSummary> _sessions = [];
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    _loadData();
  }

  @override
  void dispose() {
    _searchController.dispose();
    _renameController.dispose();
    _spaceNameController.dispose();
    _rulesController.dispose();
    super.dispose();
  }

  Future<void> _loadData() async {
    setState(() => _loading = true);
    try {
      final list = await widget.apiClient.listSessions(query: _searchController.text);
      CustomRulesData? custom;
      try {
        custom = await widget.apiClient.getCustomRules(widget.currentSessionId);
      } catch (_) {}
      if (!mounted) return;
      setState(() {
        _sessions = list;
        if (custom != null) {
          _spaceNameController.text = custom.spaceName ?? '';
          _rulesController.text = custom.rules.join('\n');
        }
        _loading = false;
      });
    } catch (_) {
      if (!mounted) return;
      setState(() => _loading = false);
    }
  }

  Future<void> _loadSessionMessages(String sid) async {
    final entries = await widget.apiClient.listSessionHistory(sid);
    final loaded = <UiChatMessage>[];
    for (final e in entries) {
      loaded.add(UiChatMessage(isUser: true, text: e.query));
      loaded.add(
        UiChatMessage(
          isUser: false,
          answer: e.answer,
          text: e.disposalCategory,
        ),
      );
    }
    widget.onLoadSession(sid, loaded);
  }

  @override
  Widget build(BuildContext context) {
    return DraggableScrollableSheet(
      expand: false,
      initialChildSize: 0.78,
      maxChildSize: 0.94,
      builder: (context, scrollCtrl) => ListView(
        controller: scrollCtrl,
        padding: const EdgeInsets.fromLTRB(16, 4, 16, 24),
        children: [
          const Text('💬 대화 기록 & 공간 커스텀 규칙',
              style: TextStyle(fontSize: 17, fontWeight: FontWeight.w800)),
          const SizedBox(height: 10),
          ExpansionTile(
            title: const Text('우리 아파트·공간 커스텀 규칙 설정'),
            children: [
              TextField(
                controller: _spaceNameController,
                decoration: const InputDecoration(
                  isDense: true,
                  border: OutlineInputBorder(),
                  labelText: '공간명 (예: OO아파트 101동)',
                ),
              ),
              const SizedBox(height: 8),
              TextField(
                controller: _rulesController,
                maxLines: 3,
                decoration: const InputDecoration(
                  border: OutlineInputBorder(),
                  labelText: '규칙 입력 (줄바꿈 구분)',
                  hintText: '투명페트병은 수요일에만 배출\n우유팩은 1층 별도함 사용',
                ),
              ),
              const SizedBox(height: 8),
              Row(
                children: [
                  OutlinedButton(
                    onPressed: () async {
                      await widget.apiClient.clearCustomRules(widget.currentSessionId);
                      _spaceNameController.clear();
                      _rulesController.clear();
                    },
                    child: const Text('초기화'),
                  ),
                  const SizedBox(width: 8),
                  Expanded(
                    child: FilledButton(
                      onPressed: () async {
                        if (_rulesController.text.trim().isEmpty) return;
                        await widget.apiClient.saveCustomRules(
                          sessionId: widget.currentSessionId,
                          rawText: _rulesController.text,
                          spaceName: _spaceNameController.text,
                        );
                        if (!context.mounted) return;
                        ScaffoldMessenger.of(context).showSnackBar(
                          const SnackBar(content: Text('커스텀 규칙이 저장되었습니다.')),
                        );
                      },
                      child: const Text('규칙 저장'),
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 8),
            ],
          ),
          const Divider(),
          if (widget.hasMessages) ...[
            Row(
              children: [
                Expanded(
                  child: TextField(
                    controller: _renameController,
                    decoration: const InputDecoration(
                      isDense: true,
                      border: OutlineInputBorder(),
                      hintText: '현재 대화 제목 변경',
                    ),
                  ),
                ),
                const SizedBox(width: 8),
                FilledButton.tonal(
                  onPressed: () async {
                    final t = _renameController.text.trim();
                    if (t.isEmpty) return;
                    await widget.apiClient.renameSession(widget.currentSessionId, t);
                    _renameController.clear();
                    await _loadData();
                  },
                  child: const Text('제목 저장'),
                ),
              ],
            ),
            const SizedBox(height: 10),
          ],
          TextField(
            controller: _searchController,
            onSubmitted: (_) => _loadData(),
            decoration: InputDecoration(
              isDense: true,
              border: const OutlineInputBorder(),
              hintText: '저장된 대화 검색 (품목·질문·지역)',
              suffixIcon: IconButton(
                onPressed: _loadData,
                icon: const Icon(Icons.search),
              ),
            ),
          ),
          const SizedBox(height: 10),
          if (_loading)
            const Center(child: Padding(padding: EdgeInsets.all(20), child: CircularProgressIndicator()))
          else if (_sessions.isEmpty)
            const Padding(
              padding: EdgeInsets.all(12),
              child: Text('저장된 대화가 아직 없습니다.', style: TextStyle(color: Colors.black54)),
            )
          else
            for (final s in _sessions)
              Card(
                child: ListTile(
                  title: Text(
                    s.sessionId == widget.currentSessionId ? '${s.title} (현재)' : s.title,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                  ),
                  subtitle: Text('${s.region ?? '전국'} · ${s.turnCount}턴'),
                  trailing: Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      TextButton(
                        onPressed: () => _loadSessionMessages(s.sessionId),
                        child: const Text('불러오기'),
                      ),
                      IconButton(
                        icon: const Icon(Icons.delete_outline, size: 20),
                        onPressed: () async {
                          await widget.apiClient.deleteSession(s.sessionId);
                          widget.onDeletedSession(s.sessionId);
                          await _loadData();
                        },
                      ),
                    ],
                  ),
                ),
              ),
        ],
      ),
    );
  }
}
