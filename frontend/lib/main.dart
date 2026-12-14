import 'package:material_ui/material_ui.dart';

import 'core/recycle_api_client.dart';

void main() {
  runApp(RecycleAllApp());
}

const Map<String, String> _supportedLanguages = {
  'auto': '🌐 자동 감지 (Auto)',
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

class RecycleAllApp extends StatelessWidget {
  RecycleAllApp({super.key, RecycleApiClient? apiClient})
      : apiClient = apiClient ?? RecycleApiClient();

  final RecycleApiClient apiClient;

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Re:Cycle All',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        useMaterial3: true,
        colorScheme: ColorScheme.fromSeed(
          seedColor: const Color(0xFF2F6B57),
          surface: const Color(0xFFF6FAF7),
        ),
      ),
      home: MainShellPage(apiClient: apiClient),
    );
  }
}

class ChatMessageEntry {
  const ChatMessageEntry({
    required this.isUser,
    this.text = '',
    this.answer,
  });

  final bool isUser;
  final String text;
  final DisposalAnswer? answer;
}

class MainShellPage extends StatefulWidget {
  const MainShellPage({super.key, required this.apiClient});

  final RecycleApiClient apiClient;

  @override
  State<MainShellPage> createState() => _MainShellPageState();
}

class _MainShellPageState extends State<MainShellPage> {
  int _tabIndex = 0;
  BackendHealth? _health;
  bool _checkingHealth = true;

  @override
  void initState() {
    super.initState();
    _refreshHealth();
  }

  Future<void> _refreshHealth() async {
    setState(() => _checkingHealth = true);
    final result = await widget.apiClient.checkHealth();
    if (!mounted) return;
    setState(() {
      _health = result;
      _checkingHealth = false;
    });
  }

  @override
  Widget build(BuildContext context) {
    final pages = [
      ChatTestScreen(apiClient: widget.apiClient),
      const _PlaceholderFeaturePage(
        icon: Icons.calendar_today_outlined,
        title: '배출 일정 (구축 예정)',
        endpointHint: 'GET /api/v1/schedule · GET /api/v1/meta/regions',
        description: '상단 동네 설정에 맞춰 재활용·음식물·일반쓰레기 요일과 배출 시간을 보여 줄 화면입니다.',
      ),
      const _PlaceholderFeaturePage(
        icon: Icons.location_on_outlined,
        title: '주변 수거 장소 지도 (구축 예정)',
        endpointHint: 'GET /api/v1/collection-points/nearby',
        description: '내 GPS 또는 지역 기준 의류수거함·폐건전지·폐의약품 수거함 지도를 연결할 화면입니다.',
      ),
      const _PlaceholderFeaturePage(
        icon: Icons.search_outlined,
        title: '상세 검색 (구축 예정)',
        endpointHint: 'GET /api/v1/catalog/* · POST /api/v1/price/lookup',
        description: '품목 사전, 분리배출 마크 도감, Q&A, 종량제·대형폐기물 수수료 조회를 연결할 화면입니다.',
      ),
    ];

    return Scaffold(
      appBar: AppBar(
        title: const Text(
          '♻ Re:Cycle All',
          style: TextStyle(fontWeight: FontWeight.w800),
        ),
        actions: [
          Padding(
            padding: const EdgeInsets.only(right: 12),
            child: _HealthStatusChip(
              health: _health,
              loading: _checkingHealth,
              onTap: _refreshHealth,
            ),
          ),
        ],
      ),
      body: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 720),
          child: pages[_tabIndex],
        ),
      ),
      bottomNavigationBar: NavigationBar(
        selectedIndex: _tabIndex,
        onDestinationSelected: (idx) => setState(() => _tabIndex = idx),
        destinations: const [
          NavigationDestination(icon: Icon(Icons.chat_bubble_outline), label: 'AI 상담'),
          NavigationDestination(icon: Icon(Icons.calendar_today_outlined), label: '배출 일정'),
          NavigationDestination(icon: Icon(Icons.map_outlined), label: '수거 장소'),
          NavigationDestination(icon: Icon(Icons.search_outlined), label: '상세 검색'),
        ],
      ),
    );
  }
}

class _HealthStatusChip extends StatelessWidget {
  const _HealthStatusChip({
    required this.health,
    required this.loading,
    required this.onTap,
  });

  final BackendHealth? health;
  final bool loading;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final ok = health?.isHealthy == true;
    final label = loading
        ? 'API 확인중...'
        : ok
            ? 'FastAPI 연결됨 (${health!.collectionCount}건)'
            : 'API 미연결 (재확인)';

    return ActionChip(
      avatar: Icon(
        ok ? Icons.check_circle : Icons.cloud_off,
        size: 16,
        color: ok ? const Color(0xFF1B5E20) : const Color(0xFFB71C1C),
      ),
      label: Text(label, style: const TextStyle(fontSize: 12)),
      onPressed: onTap,
    );
  }
}

class ChatTestScreen extends StatefulWidget {
  const ChatTestScreen({super.key, required this.apiClient});

  final RecycleApiClient apiClient;

  @override
  State<ChatTestScreen> createState() => _ChatTestScreenState();
}

class _ChatTestScreenState extends State<ChatTestScreen> {
  final TextEditingController _queryController = TextEditingController();
  final TextEditingController _regionController = TextEditingController();
  final List<ChatMessageEntry> _messages = [];
  final String _sessionId = 'flutter-${DateTime.now().millisecondsSinceEpoch}';

  String _selectedLang = 'auto';
  bool _isSending = false;
  String? _liveStatus;

  static const _sampleQueries = [
    '페트병은 어떻게 버려?',
    '서울 강남구 20L 종량제봉투 가격 알려줘',
    'How do I throw away a plastic takeout cup?',
  ];

  @override
  void dispose() {
    _queryController.dispose();
    _regionController.dispose();
    super.dispose();
  }

  Future<void> _sendQuery([String? overrideQuery]) async {
    final text = (overrideQuery ?? _queryController.text).trim();
    if (text.isEmpty || _isSending) return;

    if (overrideQuery == null) {
      _queryController.clear();
    }

    setState(() {
      _messages.add(ChatMessageEntry(isUser: true, text: text));
      _isSending = true;
      _liveStatus = 'FastAPI 서버로 요청을 전송하고 있습니다...';
    });

    try {
      DisposalAnswer? finalAnswer;
      String? errorDetail;

      await for (final event in widget.apiClient.streamChat(
        query: text,
        region: _regionController.text,
        sessionId: _sessionId,
        lang: _selectedLang,
      )) {
        if (!mounted) return;
        if (event.statusLabel != null) {
          setState(() => _liveStatus = event.statusLabel);
        } else if (event.answer != null) {
          finalAnswer = event.answer;
        } else if (event.errorDetail != null) {
          errorDetail = event.errorDetail;
        }
      }

      if (!mounted) return;
      setState(() {
        if (finalAnswer != null) {
          _messages.add(ChatMessageEntry(isUser: false, answer: finalAnswer));
        } else {
          _messages.add(
            ChatMessageEntry(
              isUser: false,
              text: errorDetail ?? '응답을 수신하지 못했습니다.',
            ),
          );
        }
      });
    } catch (error) {
      if (!mounted) return;
      setState(() {
        _messages.add(
          ChatMessageEntry(
            isUser: false,
            text: '백엔드 연결 오류: $error\n\nFastAPI 서버(${widget.apiClient.baseUrl}) 실행 여부를 확인해 주세요.',
          ),
        );
      });
    } finally {
      if (mounted) {
        setState(() {
          _isSending = false;
          _liveStatus = null;
        });
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final colorScheme = Theme.of(context).colorScheme;
    return Column(
      children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(12, 8, 12, 4),
          child: Row(
            children: [
              Expanded(
                flex: 3,
                child: TextField(
                  controller: _regionController,
                  decoration: const InputDecoration(
                    isDense: true,
                    border: OutlineInputBorder(),
                    prefixIcon: Icon(Icons.place_outlined, size: 18),
                    hintText: '지역 (예: 서울특별시 성북구)',
                  ),
                ),
              ),
              const SizedBox(width: 8),
              Expanded(
                flex: 2,
                child: DropdownButtonFormField<String>(
                  initialValue: _selectedLang,
                  isExpanded: true,
                  decoration: const InputDecoration(
                    isDense: true,
                    border: OutlineInputBorder(),
                    contentPadding: EdgeInsets.symmetric(horizontal: 10, vertical: 10),
                  ),
                  items: _supportedLanguages.entries
                      .map(
                        (e) => DropdownMenuItem<String>(
                          value: e.key,
                          child: Text(e.value, overflow: TextOverflow.ellipsis),
                        ),
                      )
                      .toList(),
                  onChanged: _isSending
                      ? null
                      : (val) => setState(() => _selectedLang = val ?? 'auto'),
                ),
              ),
            ],
          ),
        ),
        Expanded(
          child: _messages.isEmpty
              ? ListView(
                  padding: const EdgeInsets.all(16),
                  children: [
                    Card(
                      color: colorScheme.primaryContainer.withValues(alpha: 0.45),
                      child: Padding(
                        padding: const EdgeInsets.all(16),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            const Text(
                              'Flutter ↔ FastAPI 첫 연동 준비 완료!',
                              style: TextStyle(fontSize: 16, fontWeight: FontWeight.w700),
                            ),
                            const SizedBox(height: 6),
                            Text(
                              '연결 주소: ${widget.apiClient.baseUrl}\n아래 추천 질문을 눌러 실시간 SSE 응답을 테스트해 보세요.',
                              style: const TextStyle(fontSize: 13),
                            ),
                          ],
                        ),
                      ),
                    ),
                    const SizedBox(height: 12),
                    ..._sampleQueries.map(
                      (q) => Padding(
                        padding: const EdgeInsets.only(bottom: 8),
                        child: OutlinedButton.icon(
                          onPressed: _isSending ? null : () => _sendQuery(q),
                          icon: const Icon(Icons.bolt, size: 18),
                          label: Align(
                            alignment: Alignment.centerLeft,
                            child: Text(q),
                          ),
                        ),
                      ),
                    ),
                  ],
                )
              : ListView.builder(
                  padding: const EdgeInsets.all(12),
                  itemCount: _messages.length + (_isSending ? 1 : 0),
                  itemBuilder: (context, index) {
                    if (index >= _messages.length) {
                      return Card(
                        child: ListTile(
                          leading: const SizedBox(
                            width: 18,
                            height: 18,
                            child: CircularProgressIndicator(strokeWidth: 2),
                          ),
                          title: Text(_liveStatus ?? '응답 생성 중...'),
                        ),
                      );
                    }
                    final msg = _messages[index];
                    if (msg.isUser) {
                      return Align(
                        alignment: Alignment.centerRight,
                        child: Container(
                          margin: const EdgeInsets.only(bottom: 8, left: 48),
                          padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
                          decoration: BoxDecoration(
                            color: colorScheme.primary,
                            borderRadius: BorderRadius.circular(14),
                          ),
                          child: Text(
                            msg.text,
                            style: TextStyle(color: colorScheme.onPrimary),
                          ),
                        ),
                      );
                    }
                    if (msg.answer != null) {
                      return _AnswerCard(answer: msg.answer!);
                    }
                    return Card(
                      margin: const EdgeInsets.only(bottom: 8, right: 32),
                      child: Padding(
                        padding: const EdgeInsets.all(12),
                        child: Text(msg.text),
                      ),
                    );
                  },
                ),
        ),
        Padding(
          padding: const EdgeInsets.fromLTRB(12, 4, 12, 12),
          child: Row(
            children: [
              Expanded(
                child: TextField(
                  controller: _queryController,
                  enabled: !_isSending,
                  onSubmitted: (_) => _sendQuery(),
                  decoration: const InputDecoration(
                    border: OutlineInputBorder(),
                    hintText: '분리배출 질문을 입력하세요 (한국어/외국어 가능)',
                  ),
                ),
              ),
              const SizedBox(width: 8),
              FilledButton(
                onPressed: _isSending ? null : () => _sendQuery(),
                child: const Icon(Icons.send),
              ),
            ],
          ),
        ),
      ],
    );
  }
}

class _AnswerCard extends StatelessWidget {
  const _AnswerCard({required this.answer});

  final DisposalAnswer answer;

  @override
  Widget build(BuildContext context) {
    return Card(
      margin: const EdgeInsets.only(bottom: 10, right: 24),
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              '${answer.item} · ${answer.disposalCategory}',
              style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w700),
            ),
            if (answer.steps.isNotEmpty) ...[
              const SizedBox(height: 8),
              for (var i = 0; i < answer.steps.length; i++)
                Padding(
                  padding: const EdgeInsets.only(bottom: 4),
                  child: Text('${i + 1}. ${answer.steps[i]}'),
                ),
            ],
            if (answer.warnings.isNotEmpty) ...[
              const SizedBox(height: 6),
              for (final w in answer.warnings)
                Text('• $w', style: const TextStyle(color: Color(0xFF7F1D1D))),
            ],
            if (answer.localOrFacilityNote != null &&
                answer.localOrFacilityNote!.trim().isNotEmpty) ...[
              const SizedBox(height: 6),
              Text(
                answer.localOrFacilityNote!,
                style: const TextStyle(fontSize: 12, color: Color(0xFF2F6B57)),
              ),
            ],
            if (answer.citations.isNotEmpty) ...[
              const SizedBox(height: 8),
              Wrap(
                spacing: 6,
                runSpacing: 4,
                children: answer.citations
                    .map(
                      (c) => Chip(
                        label: Text(c.title, style: const TextStyle(fontSize: 11)),
                        visualDensity: VisualDensity.compact,
                      ),
                    )
                    .toList(),
              ),
            ],
          ],
        ),
      ),
    );
  }
}

class _PlaceholderFeaturePage extends StatelessWidget {
  const _PlaceholderFeaturePage({
    required this.icon,
    required this.title,
    required this.endpointHint,
    required this.description,
  });

  final IconData icon;
  final String title;
  final String endpointHint;
  final String description;

  @override
  Widget build(BuildContext context) {
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(24),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(icon, size: 48, color: const Color(0xFF2F6B57)),
            const SizedBox(height: 12),
            Text(title, style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w700)),
            const SizedBox(height: 8),
            Text(description, textAlign: TextAlign.center),
            const SizedBox(height: 10),
            SelectableText(
              endpointHint,
              style: const TextStyle(fontSize: 12, color: Colors.black54),
            ),
          ],
        ),
      ),
    );
  }
}
