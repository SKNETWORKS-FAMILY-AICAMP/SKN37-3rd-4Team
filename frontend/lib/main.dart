import 'package:material_ui/material_ui.dart';

import 'core/location_service.dart';
import 'core/recycle_api_client.dart';
import 'features/easter_eggs/easter_egg.dart';
import 'features/home/chat_section.dart';
import 'features/home/home_schedule_card.dart';
import 'features/performance/performance_page.dart';
import 'features/search/search_page.dart';
import 'shared/region_picker_sheet.dart';

void main() {
  runApp(RecycleAllApp());
}

class RecycleAllApp extends StatelessWidget {
  RecycleAllApp({
    super.key,
    RecycleApiClient? apiClient,
    this.locationFetcher,
    this.photoPicker,
  }) : apiClient = apiClient ?? RecycleApiClient();

  final RecycleApiClient apiClient;
  final GpsLocationFetcher? locationFetcher;
  final PhotoPickerHandler? photoPicker;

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
      home: MainShellPage(
        apiClient: apiClient,
        locationFetcher: locationFetcher,
        photoPicker: photoPicker,
      ),
    );
  }
}

class MainShellPage extends StatefulWidget {
  const MainShellPage({
    super.key,
    required this.apiClient,
    this.locationFetcher,
    this.photoPicker,
  });

  final RecycleApiClient apiClient;
  final GpsLocationFetcher? locationFetcher;
  final PhotoPickerHandler? photoPicker;

  @override
  State<MainShellPage> createState() => _MainShellPageState();
}

class _MainShellPageState extends State<MainShellPage> {
  int _tabIndex = 0;
  RegionSelection _region = const RegionSelection();
  BackendHealth? _health;
  bool _checkingHealth = true;
  bool _sirenActive = false;
  int _logoTapCount = 0;
  final List<double> _clientLatencies = [];
  int _clientFallbacks = 0;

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

  Future<void> _pickRegion() async {
    final picked = await showRegionPickerSheet(
      context,
      apiClient: widget.apiClient,
      current: _region,
      locationFetcher: widget.locationFetcher,
    );
    if (picked != null && mounted) {
      setState(() => _region = picked);
    }
  }

  void _onLogoTapped() {
    setState(() => _logoTapCount++);
    if (_logoTapCount >= 5) {
      _logoTapCount = 0;
      showDialog<void>(
        context: context,
        builder: (_) => const EasterEggQuizDialog(),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    final ok = _health?.isHealthy == true;
    return Scaffold(
      appBar: AppBar(
        titleSpacing: 12,
        title: GestureDetector(
          onTap: _onLogoTapped,
          child: const Text(
            '♻ Re:Cycle All',
            style: TextStyle(fontWeight: FontWeight.w800),
          ),
        ),
        actions: [
          Padding(
            padding: const EdgeInsets.only(right: 6),
            child: ActionChip(
              avatar: const Icon(Icons.location_on, size: 15),
              label: Text(
                _region.displayLabel,
                style: const TextStyle(fontSize: 12),
              ),
              onPressed: _pickRegion,
            ),
          ),
          Padding(
            padding: const EdgeInsets.only(right: 10),
            child: Tooltip(
              message: _checkingHealth
                  ? 'API 확인중...'
                  : ok
                      ? 'FastAPI 연결됨 (Chroma ${_health!.collectionCount}건)'
                      : 'FastAPI 미연결 (눌러서 재시도)',
              child: InkWell(
                onTap: _refreshHealth,
                borderRadius: BorderRadius.circular(16),
                child: Padding(
                  padding: const EdgeInsets.all(6),
                  child: Icon(
                    ok ? Icons.cloud_done : Icons.cloud_off,
                    size: 20,
                    color: ok ? const Color(0xFF1B5E20) : const Color(0xFFB71C1C),
                  ),
                ),
              ),
            ),
          ),
        ],
      ),
      body: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 960),
          child: Column(
            children: [
              if (_sirenActive)
                Container(
                  margin: const EdgeInsets.fromLTRB(12, 6, 12, 0),
                  padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
                  decoration: BoxDecoration(
                    color: const Color(0xFFFEE2E2),
                    borderRadius: BorderRadius.circular(10),
                    border: Border.all(color: const Color(0xFFEF4444)),
                  ),
                  child: Row(
                    children: [
                      const Expanded(
                        child: Text(
                          '🚨 긴급 환경보안관 경보 발동 중! (장난입니다 😅 실제 신고 아님)',
                          style: TextStyle(fontSize: 12, fontWeight: FontWeight.w700),
                        ),
                      ),
                      TextButton(
                        onPressed: () => setState(() => _sirenActive = false),
                        child: const Text('🙇 자수·해제'),
                      ),
                    ],
                  ),
                ),
              Expanded(
                child: IndexedStack(
                  index: _tabIndex,
                  children: [
                    Column(
                      children: [
                        HomeScheduleCard(
                          apiClient: widget.apiClient,
                          region: _region,
                          onTapSetRegion: _pickRegion,
                        ),
                        Expanded(
                          child: ChatSection(
                            apiClient: widget.apiClient,
                            region: _region,
                            photoPicker: widget.photoPicker,
                            onSirenTriggered: () => setState(() => _sirenActive = true),
                            onMeasuredTurn: (sec, fallback) {
                              setState(() {
                                _clientLatencies.add(sec);
                                if (fallback) _clientFallbacks++;
                              });
                            },
                          ),
                        ),
                      ],
                    ),
                    SearchPage(
                      apiClient: widget.apiClient,
                      region: _region,
                      locationFetcher: widget.locationFetcher,
                    ),
                    PerformancePage(
                      apiClient: widget.apiClient,
                      clientLatencies: _clientLatencies,
                      clientFallbackCount: _clientFallbacks,
                    ),
                  ],
                ),
              ),
            ],
          ),
        ),
      ),
      bottomNavigationBar: NavigationBar(
        selectedIndex: _tabIndex,
        onDestinationSelected: (idx) => setState(() => _tabIndex = idx),
        destinations: const [
          NavigationDestination(icon: Icon(Icons.home_outlined), label: '홈'),
          NavigationDestination(icon: Icon(Icons.search_outlined), label: '상세검색'),
          NavigationDestination(icon: Icon(Icons.analytics_outlined), label: '성능'),
        ],
      ),
    );
  }
}
