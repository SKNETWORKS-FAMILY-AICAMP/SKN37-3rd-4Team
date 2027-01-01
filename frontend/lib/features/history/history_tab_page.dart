import 'package:material_ui/material_ui.dart';

import '../../core/app_theme.dart';
import '../../core/recycle_api_client.dart';
import '../../shared/skeleton_box.dart';
import '../home/chat_controller.dart';

/// 하단 '대화기록' 탭 전용 화면.
///
/// 세션을 선택하면 대화 내용을 불러와 채팅 화면으로 전환(중앙 로고 모핑 트리거)합니다.
class HistoryTabPage extends StatefulWidget {
  const HistoryTabPage({
    super.key,
    required this.apiClient,
    required this.currentSessionId,
    required this.onSelectSession,
    required this.onDeletedSession,
    required this.onStartNewChat,
  });

  final RecycleApiClient apiClient;
  final String? currentSessionId;
  final void Function(String sessionId, List<UiChatMessage> messages)
      onSelectSession;
  final ValueChanged<String> onDeletedSession;
  final VoidCallback onStartNewChat;

  @override
  State<HistoryTabPage> createState() => _HistoryTabPageState();
}

class _HistoryTabPageState extends State<HistoryTabPage> {
  final TextEditingController _searchCtrl = TextEditingController();
  List<SessionSummary> _sessions = const [];
  bool _loading = true;
  String? _loadingSessionId;
  String? _error;

  @override
  void initState() {
    super.initState();
    _loadSessions();
  }

  @override
  void dispose() {
    _searchCtrl.dispose();
    super.dispose();
  }

  Future<void> _loadSessions() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final list = await widget.apiClient.listSessions(query: _searchCtrl.text);
      if (!mounted) return;
      setState(() {
        _sessions = list;
        _loading = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _error = '대화기록을 불러오지 못했습니다: $e';
        _loading = false;
      });
    }
  }

  Future<void> _openSession(SessionSummary session) async {
    setState(() => _loadingSessionId = session.sessionId);
    try {
      final entries =
          await widget.apiClient.listSessionHistory(session.sessionId);
      final converted = <UiChatMessage>[];
      for (final e in entries) {
        converted.add(UiChatMessage(isUser: true, text: e.query));
        if (e.answer != null) {
          converted.add(UiChatMessage(isUser: false, answer: e.answer));
        } else {
          converted.add(UiChatMessage(isUser: false, text: e.disposalCategory));
        }
      }
      if (!mounted) return;
      widget.onSelectSession(session.sessionId, converted);
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('대화를 불러오지 못했습니다: $e')),
      );
    } finally {
      if (mounted) setState(() => _loadingSessionId = null);
    }
  }

  Future<void> _renameSession(SessionSummary session) async {
    final ctrl = TextEditingController(text: session.title);
    final updated = await showDialog<String>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text(
          '대화 제목 수정',
          style: TextStyle(fontSize: 16.5, fontWeight: FontWeight.w800),
        ),
        content: TextField(
          controller: ctrl,
          autofocus: true,
          decoration: const InputDecoration(hintText: '새 제목 입력'),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(ctx).pop(),
            child: const Text('취소'),
          ),
          FilledButton(
            onPressed: () => Navigator.of(ctx).pop(ctrl.text.trim()),
            child: const Text('저장'),
          ),
        ],
      ),
    );
    ctrl.dispose();
    if (updated == null || updated.isEmpty) return;
    try {
      await widget.apiClient.renameSession(session.sessionId, updated);
      await _loadSessions();
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('제목 수정 실패: $e')),
      );
    }
  }

  Future<void> _deleteSession(SessionSummary session) async {
    final confirm = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text(
          '대화 삭제',
          style: TextStyle(fontSize: 16.5, fontWeight: FontWeight.w800),
        ),
        content: Text('\'${session.title}\' 대화를 삭제할까요?'),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(ctx).pop(false),
            child: const Text('취소'),
          ),
          FilledButton(
            onPressed: () => Navigator.of(ctx).pop(true),
            style: FilledButton.styleFrom(backgroundColor: AppColors.dangerText),
            child: const Text('삭제'),
          ),
        ],
      ),
    );
    if (confirm != true) return;
    try {
      await widget.apiClient.deleteSession(session.sessionId);
      widget.onDeletedSession(session.sessionId);
      await _loadSessions();
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('삭제 실패: $e')),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    return Column(
      children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 14, 16, 10),
          child: Row(
            children: [
              const Expanded(
                child: Text(
                  '대화기록',
                  style: TextStyle(
                    fontSize: 18,
                    fontWeight: FontWeight.w800,
                    color: AppColors.textPrimary,
                    letterSpacing: -0.3,
                  ),
                ),
              ),
              FilledButton.tonalIcon(
                onPressed: widget.onStartNewChat,
                style: FilledButton.styleFrom(
                  backgroundColor: AppColors.primarySoft,
                  foregroundColor: AppColors.deepForest,
                  padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
                  minimumSize: Size.zero,
                ),
                icon: const Icon(Icons.add_comment_outlined, size: 16),
                label: const Text(
                  '새 대화',
                  style: TextStyle(fontSize: 12.5, fontWeight: FontWeight.w700),
                ),
              ),
            ],
          ),
        ),
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 0, 16, 10),
          child: TextField(
            controller: _searchCtrl,
            textInputAction: TextInputAction.search,
            onSubmitted: (_) => _loadSessions(),
            decoration: InputDecoration(
              isDense: true,
              filled: true,
              fillColor: AppColors.bgInput,
              hintText: '지난 질문 검색 (예: 페트병, 아이스팩)',
              prefixIcon: const Icon(
                Icons.search_rounded,
                size: 19,
                color: AppColors.textTertiary,
              ),
              suffixIcon: IconButton(
                onPressed: _loadSessions,
                icon: const Icon(
                  Icons.refresh_rounded,
                  size: 18,
                  color: AppColors.textSecondary,
                ),
              ),
              border: OutlineInputBorder(
                borderRadius: BorderRadius.circular(12),
                borderSide: BorderSide.none,
              ),
            ),
          ),
        ),
        const Divider(height: 1, thickness: 1, color: AppColors.borderGray),
        Expanded(
          child: _loading
              ? ListView.separated(
                  padding: const EdgeInsets.fromLTRB(16, 12, 16, 96),
                  itemCount: 4,
                  separatorBuilder: (_, _) => const SizedBox(height: 10),
                  itemBuilder: (_, _) => const SkeletonCard(height: 84),
                )
              : _error != null
                  ? Center(
                      child: Padding(
                        padding: const EdgeInsets.all(24),
                        child: Column(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            Text(
                              _error!,
                              textAlign: TextAlign.center,
                              style: const TextStyle(color: AppColors.dangerText),
                            ),
                            const SizedBox(height: 12),
                            OutlinedButton(
                              onPressed: _loadSessions,
                              child: const Text('다시 시도'),
                            ),
                          ],
                        ),
                      ),
                    )
                  : _sessions.isEmpty
                      ? Center(
                          child: Padding(
                            padding: const EdgeInsets.all(28),
                            child: Column(
                              mainAxisSize: MainAxisSize.min,
                              children: [
                                const Icon(
                                  Icons.chat_bubble_outline_rounded,
                                  size: 40,
                                  color: AppColors.textDisabled,
                                ),
                                const SizedBox(height: 10),
                                const Text(
                                  '저장된 대화가 아직 없어요',
                                  style: TextStyle(
                                    fontSize: 15,
                                    fontWeight: FontWeight.w700,
                                    color: AppColors.textPrimary,
                                  ),
                                ),
                                const SizedBox(height: 6),
                                const Text(
                                  '하단 중앙 ♻ 버튼을 눌러 첫 분리배출 질문을 시작해 보세요.',
                                  textAlign: TextAlign.center,
                                  style: TextStyle(
                                    fontSize: 13,
                                    color: AppColors.textSecondary,
                                  ),
                                ),
                                const SizedBox(height: 14),
                                FilledButton(
                                  onPressed: widget.onStartNewChat,
                                  child: const Text('대화 시작하기'),
                                ),
                              ],
                            ),
                          ),
                        )
                      : RefreshIndicator(
                          onRefresh: _loadSessions,
                          child: ListView.separated(
                            padding: const EdgeInsets.fromLTRB(16, 12, 16, 96),
                            itemCount: _sessions.length,
                            separatorBuilder: (_, _) => const SizedBox(height: 8),
                            itemBuilder: (context, idx) {
                              final s = _sessions[idx];
                              final isCurrent =
                                  s.sessionId == widget.currentSessionId;
                              final isBusy = _loadingSessionId == s.sessionId;
                              return InkWell(
                                onTap: isBusy ? null : () => _openSession(s),
                                borderRadius: BorderRadius.circular(14),
                                child: Container(
                                  padding: const EdgeInsets.fromLTRB(14, 12, 8, 12),
                                  decoration: BoxDecoration(
                                    color: isCurrent
                                        ? AppColors.primarySoft
                                        : AppColors.bgCanvas,
                                    borderRadius: BorderRadius.circular(14),
                                    border: Border.all(
                                      color: isCurrent
                                          ? AppColors.primaryBorder
                                          : AppColors.borderGray,
                                    ),
                                  ),
                                  child: Row(
                                    children: [
                                      Expanded(
                                        child: Column(
                                          crossAxisAlignment:
                                              CrossAxisAlignment.start,
                                          children: [
                                            Row(
                                              children: [
                                                Expanded(
                                                  child: Text(
                                                    s.title.isNotEmpty
                                                        ? s.title
                                                        : '분리배출 상담',
                                                    maxLines: 1,
                                                    overflow: TextOverflow.ellipsis,
                                                    style: const TextStyle(
                                                      fontSize: 14.5,
                                                      fontWeight: FontWeight.w800,
                                                      color: AppColors.textPrimary,
                                                    ),
                                                  ),
                                                ),
                                                const SizedBox(width: 6),
                                                Text(
                                                  '${s.turnCount}턴',
                                                  style: const TextStyle(
                                                    fontSize: 11.5,
                                                    fontWeight: FontWeight.w700,
                                                    color: AppColors.seedGreen,
                                                  ),
                                                ),
                                              ],
                                            ),
                                            if (s.lastMessagePreview.isNotEmpty) ...[
                                              const SizedBox(height: 4),
                                              Text(
                                                s.lastMessagePreview,
                                                maxLines: 1,
                                                overflow: TextOverflow.ellipsis,
                                                style: const TextStyle(
                                                  fontSize: 12.5,
                                                  color: AppColors.textSecondary,
                                                ),
                                              ),
                                            ],
                                            const SizedBox(height: 4),
                                            Text(
                                              [
                                                if (s.region != null &&
                                                    s.region!.isNotEmpty)
                                                  s.region!,
                                                if (s.updatedAt.length >= 16)
                                                  s.updatedAt.substring(0, 16).replaceAll('T', ' '),
                                              ].join(' · '),
                                              style: const TextStyle(
                                                fontSize: 11,
                                                color: AppColors.textTertiary,
                                              ),
                                            ),
                                          ],
                                        ),
                                      ),
                                      if (isBusy)
                                        const Padding(
                                          padding: EdgeInsets.all(10),
                                          child: SizedBox(
                                            width: 18,
                                            height: 18,
                                            child: CircularProgressIndicator(
                                              strokeWidth: 2,
                                              color: AppColors.seedGreen,
                                            ),
                                          ),
                                        )
                                      else
                                        PopupMenuButton<String>(
                                          icon: const Icon(
                                            Icons.more_vert_rounded,
                                            size: 19,
                                            color: AppColors.textTertiary,
                                          ),
                                          onSelected: (v) {
                                            if (v == 'rename') {
                                              _renameSession(s);
                                            } else if (v == 'delete') {
                                              _deleteSession(s);
                                            }
                                          },
                                          itemBuilder: (_) => const [
                                            PopupMenuItem(
                                              value: 'rename',
                                              child: Text('제목 수정'),
                                            ),
                                            PopupMenuItem(
                                              value: 'delete',
                                              child: Text(
                                                '삭제',
                                                style: TextStyle(
                                                  color: AppColors.dangerText,
                                                ),
                                              ),
                                            ),
                                          ],
                                        ),
                                    ],
                                  ),
                                ),
                              );
                            },
                          ),
                        ),
        ),
      ],
    );
  }
}
