import 'package:material_ui/material_ui.dart';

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
  });

  final RecycleApiClient apiClient;
  final String currentSessionId;
  final bool hasMessages;
  final void Function(String sessionId, List<UiChatMessage> messages) onLoadSession;
  final void Function(String sessionId) onDeletedSession;
  final VoidCallback? onRulesUpdated;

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
          const Text(
            '💬 대화 기록 & 공간 커스텀 규칙',
            style: TextStyle(fontSize: 17, fontWeight: FontWeight.w800),
          ),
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
            const Center(
              child: Padding(
                padding: EdgeInsets.all(20),
                child: CircularProgressIndicator(),
              ),
            )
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
