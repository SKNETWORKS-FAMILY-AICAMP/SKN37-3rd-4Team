import 'dart:typed_data';

import 'package:material_ui/material_ui.dart';

import '../../core/app_theme.dart';
import '../../core/recycle_api_client.dart';
import '../easter_eggs/easter_egg.dart';
import 'assistant_response_card.dart';
import 'chat_controller.dart';
import 'history_and_rules_sheet.dart';

export 'chat_controller.dart';

class ChatSection extends StatefulWidget {
  const ChatSection({
    super.key,
    required this.apiClient,
    required this.region,
    required this.onSirenTriggered,
    required this.onMeasuredTurn,
    this.photoPicker,
    this.onSessionIdChanged,
    this.onRulesUpdated,
  });

  final RecycleApiClient apiClient;
  final RegionSelection region;
  final VoidCallback onSirenTriggered;
  final void Function(double elapsedSeconds, bool isFallback) onMeasuredTurn;
  final PhotoPickerHandler? photoPicker;
  final ValueChanged<String>? onSessionIdChanged;
  final VoidCallback? onRulesUpdated;

  @override
  State<ChatSection> createState() => _ChatSectionState();
}

class _ChatSectionState extends State<ChatSection> {
  final TextEditingController _queryController = TextEditingController();
  final ScrollController _scrollController = ScrollController();
  late final ChatController _controller;

  static const _examples = [
    '페트병은 어떻게 버려?',
    '소파 버리는 비용은 얼마야?',
    '우리 동네 배출 요일을 알려줘.',
  ];

  @override
  void initState() {
    super.initState();
    _controller = ChatController(
      apiClient: widget.apiClient,
      onSirenTriggered: widget.onSirenTriggered,
      onMeasuredTurn: widget.onMeasuredTurn,
      photoPicker: widget.photoPicker,
    );
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) widget.onSessionIdChanged?.call(_controller.sessionId);
    });
  }

  @override
  void dispose() {
    _controller.dispose();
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
      await _controller.pickPhoto(chosenSource);
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('사진을 불러오지 못했습니다: $e')),
      );
    }
  }

  Future<void> _sendQuery([String? overrideQuery, bool photoOnly = false]) async {
    final inputText = _queryController.text;
    if (overrideQuery == null && inputText.trim().isNotEmpty) {
      _queryController.clear();
    } else if (overrideQuery == null) {
      _queryController.clear();
    }
    await _controller.sendQuery(
      region: widget.region,
      inputText: inputText,
      overrideQuery: overrideQuery,
      photoOnly: photoOnly,
      onBeforeStream: _scrollToBottom,
    );
  }

  Future<void> _sendFeedback(int msgIdx, String rating) async {
    try {
      await _controller.submitFeedback(
        msgIdx: msgIdx,
        rating: rating,
        region: widget.region,
      );
      if (!mounted) return;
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
      builder: (ctx) => HistoryAndRulesSheet(
        apiClient: widget.apiClient,
        currentSessionId: _controller.sessionId,
        hasMessages: _controller.messages.isNotEmpty,
        onLoadSession: (sid, loaded) {
          _controller.loadSession(sid, loaded);
          widget.onSessionIdChanged?.call(sid);
          Navigator.of(ctx).pop();
        },
        onDeletedSession: (sid) {
          _controller.handleDeletedSession(sid);
          widget.onSessionIdChanged?.call(_controller.sessionId);
        },
        onRulesUpdated: widget.onRulesUpdated,
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final colorScheme = Theme.of(context).colorScheme;
    return ListenableBuilder(
      listenable: _controller,
      builder: (context, _) {
        final messages = _controller.messages;
        final isSending = _controller.isSending;
        final pendingImage = _controller.pendingImageBytes;

        return Column(
          children: [
            _ChatHeaderBar(
              selectedLang: _controller.selectedLang,
              isSending: isSending,
              onSelectLang: _controller.setLanguage,
              onOpenHistory: _openHistoryAndRulesSheet,
              onResetChat: () {
                _controller.resetChat();
                widget.onSessionIdChanged?.call(_controller.sessionId);
              },
            ),
            Expanded(
              child: Container(
                margin: const EdgeInsets.symmetric(horizontal: 12),
                decoration: BoxDecoration(
                  color: Colors.white,
                  borderRadius: BorderRadius.circular(16),
                  border: Border.all(color: AppColors.seedGreen, width: 1.8),
                ),
                child: Column(
                  children: [
                    Expanded(
                      child: messages.isEmpty
                          ? ListView(
                              padding: const EdgeInsets.all(14),
                              children: [
                                const Text(
                                  '♻️ 안녕하세요! 버리려는 물건을 질문하거나 사진을 보내주세요.',
                                  style: TextStyle(fontWeight: FontWeight.w600),
                                ),
                                const SizedBox(height: 12),
                                const Text(
                                  '추천 질문',
                                  style: TextStyle(fontSize: 12, color: Colors.black54),
                                ),
                                const SizedBox(height: 6),
                                for (final q in _examples)
                                  Padding(
                                    padding: const EdgeInsets.only(bottom: 6),
                                    child: OutlinedButton(
                                      onPressed: isSending ? null : () => _sendQuery(q),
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
                              itemCount: messages.length + (isSending ? 1 : 0),
                              itemBuilder: (context, index) {
                                if (index >= messages.length) {
                                  return Card(
                                    color: AppColors.softGreenBg,
                                    child: ListTile(
                                      dense: true,
                                      leading: const SizedBox(
                                        width: 18,
                                        height: 18,
                                        child: CircularProgressIndicator(strokeWidth: 2),
                                      ),
                                      title: Text(_controller.liveStatus ?? '생각중...'),
                                    ),
                                  );
                                }
                                final msg = messages[index];
                                if (msg.isUser) {
                                  return _UserMessageBubble(
                                    message: msg,
                                    colorScheme: colorScheme,
                                  );
                                }
                                if (msg.easterEggType != null) {
                                  return Padding(
                                    padding: const EdgeInsets.only(bottom: 8),
                                    child: EasterEggChatCard(eggType: msg.easterEggType!),
                                  );
                                }
                                return AssistantResponseCard(
                                  message: msg,
                                  onFeedback: (rating) => _sendFeedback(index, rating),
                                );
                              },
                            ),
                    ),
                    if (pendingImage != null)
                      _PendingImagePreview(
                        imageBytes: pendingImage,
                        isSending: isSending,
                        onSendPhotoOnly: () => _sendQuery(null, true),
                        onClear: _controller.clearPendingImage,
                      ),
                    _ChatComposerBar(
                      controller: _queryController,
                      isSending: isSending,
                      onPickPhoto: _pickPhoto,
                      onSend: () => _sendQuery(),
                    ),
                  ],
                ),
              ),
            ),
            const SizedBox(height: 6),
          ],
        );
      },
    );
  }
}

class _ChatHeaderBar extends StatelessWidget {
  const _ChatHeaderBar({
    required this.selectedLang,
    required this.isSending,
    required this.onSelectLang,
    required this.onOpenHistory,
    required this.onResetChat,
  });

  final String selectedLang;
  final bool isSending;
  final ValueChanged<String> onSelectLang;
  final VoidCallback onOpenHistory;
  final VoidCallback onResetChat;

  @override
  Widget build(BuildContext context) {
    return Padding(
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
            enabled: !isSending,
            initialValue: selectedLang,
            onSelected: onSelectLang,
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
                chatLanguageLabels[selectedLang] ?? '🌐 자동',
                style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w600),
              ),
            ),
          ),
          const SizedBox(width: 6),
          OutlinedButton.icon(
            onPressed: isSending ? null : onOpenHistory,
            icon: const Icon(Icons.history, size: 15),
            label: const Text('기록·규칙', style: TextStyle(fontSize: 12)),
            style: OutlinedButton.styleFrom(
              visualDensity: VisualDensity.compact,
              padding: const EdgeInsets.symmetric(horizontal: 8),
            ),
          ),
          const SizedBox(width: 6),
          OutlinedButton(
            onPressed: isSending ? null : onResetChat,
            style: OutlinedButton.styleFrom(
              visualDensity: VisualDensity.compact,
              padding: const EdgeInsets.symmetric(horizontal: 8),
            ),
            child: const Text('새 대화', style: TextStyle(fontSize: 12)),
          ),
        ],
      ),
    );
  }
}

class _UserMessageBubble extends StatelessWidget {
  const _UserMessageBubble({
    required this.message,
    required this.colorScheme,
  });

  final UiChatMessage message;
  final ColorScheme colorScheme;

  @override
  Widget build(BuildContext context) {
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
            if (message.imageBytes != null) ...[
              ClipRRect(
                borderRadius: BorderRadius.circular(8),
                child: Image.memory(
                  message.imageBytes!,
                  width: 160,
                  fit: BoxFit.cover,
                ),
              ),
              const SizedBox(height: 6),
            ],
            Text(
              message.text,
              style: TextStyle(color: colorScheme.onPrimary),
            ),
          ],
        ),
      ),
    );
  }
}

class _PendingImagePreview extends StatelessWidget {
  const _PendingImagePreview({
    required this.imageBytes,
    required this.isSending,
    required this.onSendPhotoOnly,
    required this.onClear,
  });

  final Uint8List imageBytes;
  final bool isSending;
  final VoidCallback onSendPhotoOnly;
  final VoidCallback onClear;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
      decoration: const BoxDecoration(
        color: AppColors.surfaceMint,
        border: Border(top: BorderSide(color: AppColors.borderGray)),
      ),
      child: Row(
        children: [
          ClipRRect(
            borderRadius: BorderRadius.circular(6),
            child: Image.memory(
              imageBytes,
              width: 48,
              height: 48,
              fit: BoxFit.cover,
            ),
          ),
          const SizedBox(width: 8),
          Expanded(
            child: FilledButton.tonal(
              onPressed: isSending ? null : onSendPhotoOnly,
              child: const Text('사진만 보내기'),
            ),
          ),
          IconButton(
            onPressed: onClear,
            icon: const Icon(Icons.close, size: 18),
          ),
        ],
      ),
    );
  }
}

class _ChatComposerBar extends StatelessWidget {
  const _ChatComposerBar({
    required this.controller,
    required this.isSending,
    required this.onPickPhoto,
    required this.onSend,
  });

  final TextEditingController controller;
  final bool isSending;
  final VoidCallback onPickPhoto;
  final VoidCallback onSend;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.fromLTRB(8, 6, 8, 8),
      child: Row(
        children: [
          IconButton.outlined(
            onPressed: isSending ? null : onPickPhoto,
            icon: const Icon(Icons.add_photo_alternate_outlined),
            tooltip: '사진 첨부',
          ),
          const SizedBox(width: 6),
          Expanded(
            child: TextField(
              controller: controller,
              enabled: !isSending,
              minLines: 1,
              maxLines: 4,
              textInputAction: TextInputAction.send,
              onSubmitted: (_) => onSend(),
              decoration: const InputDecoration(
                isDense: true,
                border: OutlineInputBorder(),
                hintText: '분리배출 질문 입력 (다국어 가능)',
              ),
            ),
          ),
          const SizedBox(width: 6),
          IconButton.filled(
            onPressed: isSending ? null : onSend,
            icon: const Icon(Icons.arrow_upward),
          ),
        ],
      ),
    );
  }
}
