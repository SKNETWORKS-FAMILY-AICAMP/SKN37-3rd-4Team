import 'package:material_ui/material_ui.dart';

import '../../core/app_theme.dart';
import '../../core/recycle_api_client.dart';
import 'chat_controller.dart';

/// 대화 기록 관리 및 우리 아파트/공간 커스텀 규칙 설정 시트.
class HistoryAndRulesSheet extends StatefulWidget {
  const HistoryAndRulesSheet({
    super.key,
    required this.apiClient,
    required this.currentSessionId,
    required this.hasMessages,
    required this.onLoadSession,
    required this.onDeletedSession,
    this.onRulesUpdated,
    this.rulesOnly = false,
  });

  final RecycleApiClient apiClient;
  final String currentSessionId;
  final bool hasMessages;
  final void Function(String sessionId, List<UiChatMessage> messages)
      onLoadSession;
  final void Function(String sessionId) onDeletedSession;
  final VoidCallback? onRulesUpdated;
  final bool rulesOnly;

  @override
  State<HistoryAndRulesSheet> createState() => _HistoryAndRulesSheetState();
}

class _HistoryAndRulesSheetState extends State<HistoryAndRulesSheet> {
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
      final list = widget.rulesOnly
          ? const <SessionSummary>[]
          : await widget.apiClient.listSessions(query: _searchController.text);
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
    if (widget.rulesOnly) {
      return Padding(
        padding: EdgeInsets.fromLTRB(
          20,
          4,
          20,
          MediaQuery.of(context).viewInsets.bottom + 24,
        ),
        child: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              const Text(
                '현재 세션 커스텀 규칙',
                style: TextStyle(
                  fontSize: 18,
                  fontWeight: FontWeight.w800,
                  color: AppColors.textPrimary,
                  letterSpacing: -0.3,
                ),
              ),
              const SizedBox(height: 4),
              const Text(
                '이 대화 세션에만 임시로 적용할 우리 아파트·건물 규칙을 입력할 수 있어요.',
                style: TextStyle(fontSize: 12.5, color: AppColors.textSecondary),
              ),
              const SizedBox(height: 14),
              if (_loading)
                const Padding(
                  padding: EdgeInsets.symmetric(vertical: 20),
                  child: Center(
                    child: CircularProgressIndicator(
                      color: AppColors.seedGreen,
                    ),
                  ),
                )
              else ...[
                TextField(
                  controller: _spaceNameController,
                  decoration: const InputDecoration(
                    isDense: true,
                    labelText: '공간명 (예: OO아파트 101동)',
                  ),
                ),
                const SizedBox(height: 10),
                TextField(
                  controller: _rulesController,
                  minLines: 3,
                  maxLines: 6,
                  decoration: const InputDecoration(
                    labelText: '규칙 입력 (줄바꿈 구분)',
                    hintText: '투명페트병은 수요일에만 배출\n우유팩은 1층 별도함 사용',
                  ),
                ),
                const SizedBox(height: 14),
                Row(
                  children: [
                    OutlinedButton(
                      onPressed: () async {
                        await widget.apiClient
                            .clearCustomRules(widget.currentSessionId);
                        _spaceNameController.clear();
                        _rulesController.clear();
                        widget.onRulesUpdated?.call();
                        if (!context.mounted) return;
                        ScaffoldMessenger.of(context).showSnackBar(
                          const SnackBar(content: Text('세션 규칙이 초기화되었습니다.')),
                        );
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
                          widget.onRulesUpdated?.call();
                          if (!context.mounted) return;
                          Navigator.of(context).pop();
                          ScaffoldMessenger.of(context).showSnackBar(
                            const SnackBar(content: Text('세션 커스텀 규칙이 저장되었습니다.')),
                          );
                        },
                        child: const Text('규칙 저장'),
                      ),
                    ),
                  ],
                ),
              ],
            ],
          ),
        ),
      );
    }
    return DraggableScrollableSheet(
      expand: false,
      initialChildSize: 0.78,
      maxChildSize: 0.94,
      builder: (context, scrollCtrl) => ListView(
        controller: scrollCtrl,
        padding: const EdgeInsets.fromLTRB(20, 4, 20, 24),
        children: [
          const Text(
            '대화 기록 & 공간 커스텀 규칙',
            style: TextStyle(
              fontSize: 19,
              fontWeight: FontWeight.w800,
              color: AppColors.textPrimary,
              letterSpacing: -0.3,
            ),
          ),
          const SizedBox(height: 12),
          Container(
            decoration: BoxDecoration(
              color: AppColors.bgSubtle,
              borderRadius: BorderRadius.circular(14),
              border: Border.all(color: AppColors.borderGray),
            ),
            child: Theme(
              data: Theme.of(context).copyWith(dividerColor: Colors.transparent),
              child: ExpansionTile(
                tilePadding: const EdgeInsets.symmetric(horizontal: 14),
                childrenPadding: const EdgeInsets.fromLTRB(14, 0, 14, 14),
                leading: const Icon(
                  Icons.home_work_outlined,
                  color: AppColors.seedGreen,
                  size: 20,
                ),
                title: const Text(
                  '우리 아파트·공간 커스텀 규칙 설정',
                  style: TextStyle(
                    fontSize: 14,
                    fontWeight: FontWeight.w700,
                    color: AppColors.textPrimary,
                  ),
                ),
                children: [
                  TextField(
                    controller: _spaceNameController,
                    decoration: const InputDecoration(
                      isDense: true,
                      labelText: '공간명 (예: OO아파트 101동)',
                    ),
                  ),
                  const SizedBox(height: 10),
                  TextField(
                    controller: _rulesController,
                    maxLines: 3,
                    decoration: const InputDecoration(
                      labelText: '규칙 입력 (줄바꿈 구분)',
                      hintText: '투명페트병은 수요일에만 배출\n우유팩은 1층 별도함 사용',
                    ),
                  ),
                  const SizedBox(height: 10),
                  Row(
                    children: [
                      OutlinedButton(
                        onPressed: () async {
                          await widget.apiClient
                              .clearCustomRules(widget.currentSessionId);
                          _spaceNameController.clear();
                          _rulesController.clear();
                          widget.onRulesUpdated?.call();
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
                            widget.onRulesUpdated?.call();
                            if (!context.mounted) return;
                            ScaffoldMessenger.of(context).showSnackBar(
                              const SnackBar(
                                content: Text('커스텀 규칙이 저장되었습니다.'),
                              ),
                            );
                          },
                          child: const Text('규칙 저장'),
                        ),
                      ),
                    ],
                  ),
                ],
              ),
            ),
          ),
          const SizedBox(height: 16),
          if (widget.hasMessages) ...[
            Row(
              children: [
                Expanded(
                  child: TextField(
                    controller: _renameController,
                    decoration: const InputDecoration(
                      isDense: true,
                      hintText: '현재 대화 제목 변경',
                    ),
                  ),
                ),
                const SizedBox(width: 8),
                FilledButton.tonal(
                  onPressed: () async {
                    final t = _renameController.text.trim();
                    if (t.isEmpty) return;
                    await widget.apiClient
                        .renameSession(widget.currentSessionId, t);
                    _renameController.clear();
                    await _loadData();
                  },
                  style: FilledButton.styleFrom(
                    backgroundColor: AppColors.primarySoft,
                    foregroundColor: AppColors.deepForest,
                    minimumSize: const Size(0, 44),
                  ),
                  child: const Text('제목 저장'),
                ),
              ],
            ),
            const SizedBox(height: 12),
          ],
          TextField(
            controller: _searchController,
            onSubmitted: (_) => _loadData(),
            decoration: InputDecoration(
              isDense: true,
              hintText: '저장된 대화 검색 (품목·질문·지역)',
              prefixIcon: const Icon(
                Icons.search_rounded,
                size: 20,
                color: AppColors.textTertiary,
              ),
              suffixIcon: IconButton(
                onPressed: _loadData,
                icon: const Icon(
                  Icons.arrow_forward_rounded,
                  size: 18,
                  color: AppColors.seedGreen,
                ),
              ),
            ),
          ),
          const SizedBox(height: 14),
          if (_loading)
            const Center(
              child: Padding(
                padding: EdgeInsets.all(24),
                child: CircularProgressIndicator(color: AppColors.seedGreen),
              ),
            )
          else if (_sessions.isEmpty)
            const Padding(
              padding: EdgeInsets.symmetric(vertical: 24),
              child: Center(
                child: Text(
                  '저장된 대화가 아직 없습니다.',
                  style: TextStyle(color: AppColors.textTertiary, fontSize: 13.5),
                ),
              ),
            )
          else
            for (final s in _sessions)
              Container(
                margin: const EdgeInsets.only(bottom: 8),
                decoration: BoxDecoration(
                  color: s.sessionId == widget.currentSessionId
                      ? AppColors.primarySoft
                      : Colors.white,
                  borderRadius: BorderRadius.circular(14),
                  border: Border.all(
                    color: s.sessionId == widget.currentSessionId
                        ? AppColors.primaryBorder
                        : AppColors.borderGray,
                  ),
                ),
                child: ListTile(
                  contentPadding: const EdgeInsets.fromLTRB(14, 4, 8, 4),
                  title: Text(
                    s.sessionId == widget.currentSessionId
                        ? '${s.title} (현재)'
                        : s.title,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(
                      fontSize: 14.5,
                      fontWeight: FontWeight.w700,
                      color: AppColors.textPrimary,
                    ),
                  ),
                  subtitle: Text(
                    '${s.region ?? '전국'} · ${s.turnCount}턴',
                    style: const TextStyle(
                      fontSize: 12,
                      color: AppColors.textSecondary,
                    ),
                  ),
                  trailing: Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      TextButton(
                        onPressed: () => _loadSessionMessages(s.sessionId),
                        child: const Text('불러오기'),
                      ),
                      IconButton(
                        icon: const Icon(
                          Icons.delete_outline_rounded,
                          size: 20,
                          color: AppColors.textTertiary,
                        ),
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
