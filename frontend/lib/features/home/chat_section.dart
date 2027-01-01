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
    this.activeSpaceName,
    this.activeSpaceRuleCount = 0,
    this.defaultLanguage,
    this.onTapActiveSpace,
    this.showComposer = true,
  });

  final RecycleApiClient apiClient;
  final RegionSelection region;
  final VoidCallback onSirenTriggered;
  final void Function(double elapsedSeconds, bool isFallback) onMeasuredTurn;
  final PhotoPickerHandler? photoPicker;
  final ValueChanged<String>? onSessionIdChanged;
  final VoidCallback? onRulesUpdated;
  final String? activeSpaceName;
  final int activeSpaceRuleCount;
  final String? defaultLanguage;
  final VoidCallback? onTapActiveSpace;
  final bool showComposer;

  @override
  State<ChatSection> createState() => ChatSectionState();
}

class ChatSectionState extends State<ChatSection> {
  final TextEditingController _queryController = TextEditingController();
  final ScrollController _scrollController = ScrollController();
  late final ChatController _controller;

  static const _examples = [
    '페트병은 어떻게 버려?',
    '소파 버리는 비용은 얼마야?',
    '우리 동네 배출 요일을 알려줘.',
  ];

  String get currentSessionId => _controller.sessionId;

  void loadExternalSession(String sessionId, List<UiChatMessage> loaded) {
    _controller.loadSession(sessionId, loaded);
    widget.onSessionIdChanged?.call(sessionId);
    _scrollToBottom();
  }

  void handleExternalDeletedSession(String sessionId) {
    _controller.handleDeletedSession(sessionId);
    widget.onSessionIdChanged?.call(_controller.sessionId);
  }

  void startNewChat() {
    _controller.resetChat();
    widget.onSessionIdChanged?.call(_controller.sessionId);
  }

  /// 외부(메인 셸 모핑 위젯)에서 실제 채팅 입력창을 직접 렌더링할 때 사용합니다.
  Widget buildComposerBar({bool decorated = false}) {
    return ListenableBuilder(
      listenable: _controller,
      builder: (context, _) => ChatComposerBar(
        controller: _queryController,
        selectedLang: _controller.selectedLang,
        isSending: _controller.isSending,
        onSelectLang: _controller.setLanguage,
        onPickPhoto: _pickPhoto,
        onSend: () => _sendQuery(),
        decorated: decorated,
      ),
    );
  }

  @override
  void initState() {
    super.initState();
    _controller = ChatController(
      apiClient: widget.apiClient,
      onSirenTriggered: widget.onSirenTriggered,
      onMeasuredTurn: widget.onMeasuredTurn,
      photoPicker: widget.photoPicker,
    );
    if (widget.defaultLanguage != null && widget.defaultLanguage!.isNotEmpty) {
      _controller.setLanguage(widget.defaultLanguage!);
    }
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) widget.onSessionIdChanged?.call(_controller.sessionId);
    });
  }

  @override
  void didUpdateWidget(covariant ChatSection oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (widget.defaultLanguage != null &&
        widget.defaultLanguage != oldWidget.defaultLanguage &&
        widget.defaultLanguage!.isNotEmpty) {
      _controller.setLanguage(widget.defaultLanguage!);
    }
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
      backgroundColor: AppColors.bgCanvas,
      builder: (ctx) => SafeArea(
        child: Padding(
          padding: const EdgeInsets.fromLTRB(16, 0, 16, 20),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              const Padding(
                padding: EdgeInsets.symmetric(horizontal: 4, vertical: 8),
                child: Text(
                  '사진 첨부 방식 선택',
                  style: TextStyle(
                    fontSize: 17,
                    fontWeight: FontWeight.w800,
                    color: AppColors.textPrimary,
                  ),
                ),
              ),
              _PhotoOptionTile(
                icon: Icons.photo_camera_outlined,
                title: '카메라로 바로 찍기',
                subtitle: '지금 촬영해서 바로 분리배출 질문하기',
                onTap: () => Navigator.of(ctx).pop(PhotoSourceOption.camera),
              ),
              _PhotoOptionTile(
                icon: Icons.photo_library_outlined,
                title: '갤러리에서 선택',
                subtitle: '사진 앨범에서 이미지 고르기',
                onTap: () => Navigator.of(ctx).pop(PhotoSourceOption.gallery),
              ),
              _PhotoOptionTile(
                icon: Icons.folder_open_outlined,
                title: '내 파일에서 선택',
                subtitle: '다운로드·문서 폴더의 이미지 파일 불러오기',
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
        const SnackBar(
          content: Text('피드백이 저장되었습니다.'),
          duration: Duration(seconds: 1),
        ),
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
      backgroundColor: AppColors.bgCanvas,
      builder: (ctx) => HistoryAndRulesSheet(
        apiClient: widget.apiClient,
        currentSessionId: _controller.sessionId,
        hasMessages: _controller.messages.isNotEmpty,
        rulesOnly: true,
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
              activeSpaceName: widget.activeSpaceName,
              activeSpaceRuleCount: widget.activeSpaceRuleCount,
              isSending: isSending,
              onTapActiveSpace: widget.onTapActiveSpace,
              onOpenHistory: _openHistoryAndRulesSheet,
              onResetChat: () {
                _controller.resetChat();
                widget.onSessionIdChanged?.call(_controller.sessionId);
              },
            ),
            const Divider(height: 1, thickness: 1, color: AppColors.borderGray),
            Expanded(
              child: Container(
                color: AppColors.bgCanvas,
                child: Column(
                  children: [
                    Expanded(
                      child: messages.isEmpty
                          ? ListView(
                              padding:
                                  const EdgeInsets.fromLTRB(16, 20, 16, 16),
                              children: [
                                Container(
                                  padding: const EdgeInsets.all(16),
                                  decoration: BoxDecoration(
                                    color: AppColors.bgSubtle,
                                    borderRadius: BorderRadius.circular(16),
                                    border:
                                        Border.all(color: AppColors.borderGray),
                                  ),
                                  child: Row(
                                    crossAxisAlignment:
                                        CrossAxisAlignment.start,
                                    children: [
                                      Container(
                                        width: 38,
                                        height: 38,
                                        decoration: BoxDecoration(
                                          color: AppColors.primarySoft,
                                          borderRadius:
                                              BorderRadius.circular(12),
                                        ),
                                        child: const Icon(
                                          Icons.recycling_rounded,
                                          color: AppColors.seedGreen,
                                          size: 22,
                                        ),
                                      ),
                                      const SizedBox(width: 12),
                                      const Expanded(
                                        child: Column(
                                          crossAxisAlignment:
                                              CrossAxisAlignment.start,
                                          children: [
                                            Text(
                                              '무엇을 버리시나요?',
                                              style: TextStyle(
                                                fontSize: 15.5,
                                                fontWeight: FontWeight.w800,
                                                color: AppColors.textPrimary,
                                              ),
                                            ),
                                            SizedBox(height: 4),
                                            Text(
                                              '물건 이름을 물어보거나 사진을 보내면 우리 동네 기준 분리배출 방법을 알려드려요.',
                                              style: TextStyle(
                                                fontSize: 13,
                                                height: 1.45,
                                                color: AppColors.textSecondary,
                                              ),
                                            ),
                                          ],
                                        ),
                                      ),
                                    ],
                                  ),
                                ),
                                const SizedBox(height: 18),
                                const Text(
                                  '자주 묻는 질문으로 시작해보세요',
                                  style: TextStyle(
                                    fontSize: 12.5,
                                    fontWeight: FontWeight.w700,
                                    color: AppColors.textTertiary,
                                  ),
                                ),
                                const SizedBox(height: 8),
                                for (final q in _examples)
                                  Padding(
                                    padding: const EdgeInsets.only(bottom: 8),
                                    child: InkWell(
                                      borderRadius: BorderRadius.circular(12),
                                      onTap: isSending
                                          ? null
                                          : () => _sendQuery(q),
                                      child: Container(
                                        padding: const EdgeInsets.symmetric(
                                          horizontal: 14,
                                          vertical: 13,
                                        ),
                                        decoration: BoxDecoration(
                                          color: AppColors.bgSubtle,
                                          borderRadius:
                                              BorderRadius.circular(12),
                                          border: Border.all(
                                            color: AppColors.borderGray,
                                          ),
                                        ),
                                        child: Row(
                                          children: [
                                            const Icon(
                                              Icons.chat_bubble_outline_rounded,
                                              size: 16,
                                              color: AppColors.seedGreen,
                                            ),
                                            const SizedBox(width: 10),
                                            Expanded(
                                              child: Text(
                                                q,
                                                style: const TextStyle(
                                                  fontSize: 14,
                                                  fontWeight: FontWeight.w600,
                                                  color: AppColors.textPrimary,
                                                ),
                                              ),
                                            ),
                                            const Icon(
                                              Icons.chevron_right_rounded,
                                              size: 18,
                                              color: AppColors.textTertiary,
                                            ),
                                          ],
                                        ),
                                      ),
                                    ),
                                  ),
                              ],
                            )
                          : ListView.builder(
                              controller: _scrollController,
                              padding:
                                  const EdgeInsets.fromLTRB(16, 14, 16, 14),
                              itemCount: messages.length + (isSending ? 1 : 0),
                              itemBuilder: (context, index) {
                                if (index >= messages.length) {
                                  return Container(
                                    margin: const EdgeInsets.only(
                                      bottom: 10,
                                      right: 48,
                                    ),
                                    padding: const EdgeInsets.symmetric(
                                      horizontal: 14,
                                      vertical: 12,
                                    ),
                                    decoration: BoxDecoration(
                                      color: AppColors.primarySoft,
                                      borderRadius: BorderRadius.circular(14),
                                    ),
                                    child: Row(
                                      mainAxisSize: MainAxisSize.min,
                                      children: [
                                        const SizedBox(
                                          width: 16,
                                          height: 16,
                                          child: CircularProgressIndicator(
                                            strokeWidth: 2,
                                            color: AppColors.seedGreen,
                                          ),
                                        ),
                                        const SizedBox(width: 10),
                                        Flexible(
                                          child: Text(
                                            _controller.liveStatus ?? '생각중...',
                                            style: const TextStyle(
                                              fontSize: 13,
                                              fontWeight: FontWeight.w600,
                                              color: AppColors.deepForest,
                                            ),
                                          ),
                                        ),
                                      ],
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
                                    padding: const EdgeInsets.only(bottom: 10),
                                    child: EasterEggChatCard(
                                      eggType: msg.easterEggType!,
                                    ),
                                  );
                                }
                                return AssistantResponseCard(
                                  message: msg,
                                  onFeedback: (rating) =>
                                      _sendFeedback(index, rating),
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
                    if (widget.showComposer)
                      ChatComposerBar(
                        controller: _queryController,
                        selectedLang: _controller.selectedLang,
                        isSending: isSending,
                        onSelectLang: _controller.setLanguage,
                        onPickPhoto: _pickPhoto,
                        onSend: () => _sendQuery(),
                      )
                    else
                      const SizedBox(height: ChatComposerBar.reservedHeight),
                  ],
                ),
              ),
            ),
          ],
        );
      },
    );
  }
}

class _PhotoOptionTile extends StatelessWidget {
  const _PhotoOptionTile({
    required this.icon,
    required this.title,
    required this.subtitle,
    required this.onTap,
  });

  final IconData icon;
  final String title;
  final String subtitle;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return ListTile(
      contentPadding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
      leading: Container(
        width: 40,
        height: 40,
        decoration: BoxDecoration(
          color: AppColors.primarySoft,
          borderRadius: BorderRadius.circular(12),
        ),
        child: Icon(icon, color: AppColors.seedGreen, size: 20),
      ),
      title: Text(
        title,
        style: const TextStyle(
          fontSize: 14.5,
          fontWeight: FontWeight.w700,
          color: AppColors.textPrimary,
        ),
      ),
      subtitle: Text(
        subtitle,
        style: const TextStyle(fontSize: 12, color: AppColors.textSecondary),
      ),
      onTap: onTap,
    );
  }
}

class _ChatHeaderBar extends StatelessWidget {
  const _ChatHeaderBar({
    required this.activeSpaceName,
    required this.activeSpaceRuleCount,
    required this.isSending,
    required this.onTapActiveSpace,
    required this.onOpenHistory,
    required this.onResetChat,
  });

  final String? activeSpaceName;
  final int activeSpaceRuleCount;
  final bool isSending;
  final VoidCallback? onTapActiveSpace;
  final VoidCallback onOpenHistory;
  final VoidCallback onResetChat;

  @override
  Widget build(BuildContext context) {
    final hasSpace = activeSpaceName != null && activeSpaceName!.trim().isNotEmpty;
    return Padding(
      padding: const EdgeInsets.fromLTRB(16, 9, 16, 9),
      child: Row(
        children: [
          Expanded(
            child: InkWell(
              onTap: onTapActiveSpace,
              borderRadius: BorderRadius.circular(10),
              child: Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Icon(
                    hasSpace
                        ? Icons.apartment_rounded
                        : Icons.chat_bubble_outline_rounded,
                    size: 16,
                    color: AppColors.seedGreen,
                  ),
                  const SizedBox(width: 6),
                  Flexible(
                    child: Text(
                      hasSpace
                          ? '$activeSpaceName · 규칙 $activeSpaceRuleCount건'
                          : '분리배출 AI 상담',
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(
                        fontSize: 14,
                        fontWeight: FontWeight.w800,
                        color: AppColors.textPrimary,
                        letterSpacing: -0.2,
                      ),
                    ),
                  ),
                ],
              ),
            ),
          ),
          const SizedBox(width: 6),
          InkWell(
            borderRadius: BorderRadius.circular(18),
            onTap: isSending ? null : onOpenHistory,
            child: Container(
              padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
              decoration: BoxDecoration(
                color: AppColors.bgInput,
                borderRadius: BorderRadius.circular(18),
              ),
              child: const Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Icon(
                    Icons.rule_folder_outlined,
                    size: 14,
                    color: AppColors.textSecondary,
                  ),
                  SizedBox(width: 4),
                  Text(
                    '세션 규칙',
                    style: TextStyle(
                      fontSize: 11.5,
                      fontWeight: FontWeight.w600,
                      color: AppColors.textPrimary,
                    ),
                  ),
                ],
              ),
            ),
          ),
          const SizedBox(width: 6),
          InkWell(
            borderRadius: BorderRadius.circular(18),
            onTap: isSending ? null : onResetChat,
            child: Container(
              padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
              decoration: BoxDecoration(
                color: AppColors.bgInput,
                borderRadius: BorderRadius.circular(18),
              ),
              child: const Text(
                '새 대화',
                style: TextStyle(
                  fontSize: 11.5,
                  fontWeight: FontWeight.w600,
                  color: AppColors.textPrimary,
                ),
              ),
            ),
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
        margin: const EdgeInsets.only(bottom: 10, left: 56),
        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
        decoration: const BoxDecoration(
          color: AppColors.seedGreen,
          borderRadius: BorderRadius.only(
            topLeft: Radius.circular(18),
            topRight: Radius.circular(18),
            bottomLeft: Radius.circular(18),
            bottomRight: Radius.circular(4),
          ),
        ),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.end,
          children: [
            if (message.imageBytes != null) ...[
              ClipRRect(
                borderRadius: BorderRadius.circular(10),
                child: Image.memory(
                  message.imageBytes!,
                  width: 170,
                  fit: BoxFit.cover,
                ),
              ),
              const SizedBox(height: 8),
            ],
            Text(
              message.text,
              style: const TextStyle(
                color: Colors.white,
                fontSize: 14.5,
                height: 1.4,
              ),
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
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
      decoration: const BoxDecoration(
        color: AppColors.bgSubtle,
        border: Border(top: BorderSide(color: AppColors.borderGray)),
      ),
      child: Row(
        children: [
          ClipRRect(
            borderRadius: BorderRadius.circular(8),
            child: Image.memory(
              imageBytes,
              width: 48,
              height: 48,
              fit: BoxFit.cover,
            ),
          ),
          const SizedBox(width: 10),
          Expanded(
            child: FilledButton.tonal(
              onPressed: isSending ? null : onSendPhotoOnly,
              style: FilledButton.styleFrom(
                backgroundColor: AppColors.primarySoft,
                foregroundColor: AppColors.deepForest,
                minimumSize: const Size(0, 40),
              ),
              child: const Text(
                '사진만 보내기',
                style: TextStyle(fontWeight: FontWeight.w700),
              ),
            ),
          ),
          const SizedBox(width: 4),
          IconButton(
            onPressed: onClear,
            icon: const Icon(
              Icons.close_rounded,
              size: 20,
              color: AppColors.textTertiary,
            ),
          ),
        ],
      ),
    );
  }
}

/// 2단 구성 채팅 입력창 (1행: 전체 폭 입력창 / 2행: 사진·언어 칩 + 전송 버튼).
class ChatComposerBar extends StatelessWidget {
  const ChatComposerBar({
    super.key,
    required this.controller,
    required this.selectedLang,
    required this.isSending,
    required this.onSelectLang,
    required this.onPickPhoto,
    required this.onSend,
    this.decorated = true,
  });

  static const double capsuleRadius = 26.0;
  static const double capsuleHeight = 100.0;
  static const double reservedHeight = 118.0;

  final TextEditingController controller;
  final String selectedLang;
  final bool isSending;
  final ValueChanged<String> onSelectLang;
  final VoidCallback onPickPhoto;
  final VoidCallback onSend;
  final bool decorated;

  @override
  Widget build(BuildContext context) {
    final langChipLabel = (chatLanguageLabels[selectedLang] ?? '자동')
        .replaceAll(' (Auto)', '');
    final content = Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        TextField(
          controller: controller,
          enabled: !isSending,
          minLines: 1,
          maxLines: 4,
          textInputAction: TextInputAction.send,
          onSubmitted: (_) => onSend(),
          style: const TextStyle(
            fontSize: 15,
            color: AppColors.textPrimary,
          ),
          decoration: const InputDecoration(
            isDense: true,
            filled: false,
            hintText: '분리배출 질문 입력 (다국어 가능)',
            hintStyle: TextStyle(
              fontSize: 14.5,
              color: AppColors.textTertiary,
            ),
            contentPadding: EdgeInsets.fromLTRB(18, 14, 18, 6),
            border: InputBorder.none,
            enabledBorder: InputBorder.none,
            focusedBorder: InputBorder.none,
          ),
        ),
        Padding(
          padding: const EdgeInsets.fromLTRB(12, 2, 10, 10),
          child: Row(
            children: [
              Tooltip(
                message: '사진 첨부',
                child: InkWell(
                  onTap: isSending ? null : onPickPhoto,
                  borderRadius: BorderRadius.circular(999),
                  child: Container(
                    padding: const EdgeInsets.symmetric(
                      horizontal: 11,
                      vertical: 6.5,
                    ),
                    decoration: BoxDecoration(
                      color: AppColors.bgCanvas,
                      borderRadius: BorderRadius.circular(999),
                      border: Border.all(color: AppColors.borderGray),
                    ),
                    child: const Row(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        Icon(
                          Icons.add_photo_alternate_outlined,
                          size: 16,
                          color: AppColors.textSecondary,
                        ),
                        SizedBox(width: 5),
                        Text(
                          '사진',
                          style: TextStyle(
                            fontSize: 12.5,
                            fontWeight: FontWeight.w700,
                            color: AppColors.textPrimary,
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
              ),
              const SizedBox(width: 8),
              PopupMenuButton<String>(
                enabled: !isSending,
                initialValue: selectedLang,
                onSelected: onSelectLang,
                itemBuilder: (_) => chatLanguageLabels.entries
                    .map((e) => PopupMenuItem(value: e.key, child: Text(e.value)))
                    .toList(),
                child: Container(
                  padding: const EdgeInsets.symmetric(
                    horizontal: 11,
                    vertical: 6.5,
                  ),
                  decoration: BoxDecoration(
                    color: AppColors.bgCanvas,
                    borderRadius: BorderRadius.circular(999),
                    border: Border.all(color: AppColors.borderGray),
                  ),
                  child: Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      Text(
                        langChipLabel,
                        style: const TextStyle(
                          fontSize: 12.5,
                          fontWeight: FontWeight.w700,
                          color: AppColors.textPrimary,
                        ),
                      ),
                      const SizedBox(width: 2),
                      const Icon(
                        Icons.keyboard_arrow_down_rounded,
                        size: 16,
                        color: AppColors.textSecondary,
                      ),
                    ],
                  ),
                ),
              ),
              const Spacer(),
              InkWell(
                onTap: isSending ? null : onSend,
                borderRadius: BorderRadius.circular(999),
                child: Container(
                  width: 36,
                  height: 36,
                  decoration: BoxDecoration(
                    color: isSending ? AppColors.textDisabled : AppColors.seedGreen,
                    shape: BoxShape.circle,
                  ),
                  child: const Icon(
                    Icons.arrow_upward_rounded,
                    size: 19,
                    color: Colors.white,
                  ),
                ),
              ),
            ],
          ),
        ),
      ],
    );

    if (!decorated) return content;

    return Padding(
      padding: const EdgeInsets.fromLTRB(12, 4, 12, 10),
      child: Container(
        decoration: BoxDecoration(
          color: AppColors.bgSubtle,
          borderRadius: BorderRadius.circular(capsuleRadius),
          border: Border.all(color: AppColors.borderStrong),
          boxShadow: [
            BoxShadow(
              color: Colors.black.withValues(alpha: 0.07),
              blurRadius: 14,
              offset: const Offset(0, 4),
            ),
          ],
        ),
        child: content,
      ),
    );
  }
}
