import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import 'core/app_theme.dart';
import 'core/auth_controller.dart';
import 'core/location_service.dart';
import 'core/recycle_api_client.dart';
import 'features/auth/auth_sheet.dart';
import 'features/auth/welcome_gate_page.dart';
import 'features/easter_eggs/easter_egg.dart';
import 'features/home/chat_section.dart';
import 'features/home/home_schedule_card.dart';
import 'features/performance/performance_page.dart';
import 'features/search/search_page.dart';
import 'shared/region_picker_sheet.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  await SystemChrome.setPreferredOrientations([
    DeviceOrientation.portraitUp,
  ]);
  runApp(RecycleAllApp());
}

class RecycleAllApp extends StatelessWidget {
  RecycleAllApp({
    super.key,
    RecycleApiClient? apiClient,
    this.locationFetcher,
    this.photoPicker,
    this.authController,
    this.initialGuestMode = false,
  }) : apiClient = apiClient ?? RecycleApiClient();

  final RecycleApiClient apiClient;
  final GpsLocationFetcher? locationFetcher;
  final PhotoPickerHandler? photoPicker;
  final AuthController? authController;
  final bool initialGuestMode;

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Re:Cycle All',
      debugShowCheckedModeBanner: false,
      theme: AppTheme.light(),
      home: _AppEntryShell(
        apiClient: apiClient,
        locationFetcher: locationFetcher,
        photoPicker: photoPicker,
        authController: authController,
        initialGuestMode: initialGuestMode,
      ),
    );
  }
}

class _AppEntryShell extends StatefulWidget {
  const _AppEntryShell({
    required this.apiClient,
    this.locationFetcher,
    this.photoPicker,
    this.authController,
    this.initialGuestMode = false,
  });

  final RecycleApiClient apiClient;
  final GpsLocationFetcher? locationFetcher;
  final PhotoPickerHandler? photoPicker;
  final AuthController? authController;
  final bool initialGuestMode;

  @override
  State<_AppEntryShell> createState() => _AppEntryShellState();
}

class _AppEntryShellState extends State<_AppEntryShell> {
  late final AuthController _authController;
  late final bool _ownsAuthController;
  late bool _enteredAsGuest;

  @override
  void initState() {
    super.initState();
    _ownsAuthController = widget.authController == null;
    _authController =
        widget.authController ?? AuthController(apiClient: widget.apiClient);
    _enteredAsGuest = widget.initialGuestMode;
    _authController.init();
  }

  @override
  void dispose() {
    if (_ownsAuthController) {
      _authController.dispose();
    }
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: _authController,
      builder: (context, _) {
        if (_authController.initializing && !_enteredAsGuest) {
          return const Scaffold(
            backgroundColor: AppColors.surfaceMint,
            body: Center(child: CircularProgressIndicator()),
          );
        }
        if (!_authController.isLoggedIn && !_enteredAsGuest) {
          return WelcomeGatePage(
            authController: _authController,
            onContinueAsGuest: () => setState(() => _enteredAsGuest = true),
          );
        }
        return MainShellPage(
          apiClient: widget.apiClient,
          locationFetcher: widget.locationFetcher,
          photoPicker: widget.photoPicker,
          authController: _authController,
          onLoggedOut: () => setState(() => _enteredAsGuest = false),
        );
      },
    );
  }
}

class MainShellPage extends StatefulWidget {
  const MainShellPage({
    super.key,
    required this.apiClient,
    required this.authController,
    this.locationFetcher,
    this.photoPicker,
    this.onLoggedOut,
  });

  final RecycleApiClient apiClient;
  final AuthController authController;
  final GpsLocationFetcher? locationFetcher;
  final PhotoPickerHandler? photoPicker;
  final VoidCallback? onLoggedOut;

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
  String? _activeSessionId;

  @override
  void initState() {
    super.initState();
    final user = widget.authController.user;
    if (user != null && user.hasSavedRegion) {
      _region = user.toRegionSelection();
    }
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
      if (widget.authController.isLoggedIn) {
        await widget.authController.syncRegion(picked);
      }
    }
  }

  Future<void> _openAuthSheet() async {
    await showAuthSheet(
      context,
      authController: widget.authController,
      currentRegion: _region,
      currentSessionId: _activeSessionId,
      onApplyRegion: (synced) {
        if (!mounted) return;
        setState(() => _region = synced);
      },
      onLoggedOut: widget.onLoggedOut,
    );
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
          ListenableBuilder(
            listenable: widget.authController,
            builder: (context, _) {
              final user = widget.authController.user;
              final label = user == null
                  ? '로그인'
                  : (user.nickname.isNotEmpty ? user.nickname : '내 계정');
              return Padding(
                padding: const EdgeInsets.only(right: 4),
                child: ActionChip(
                  avatar: Icon(
                    user == null ? Icons.person_outline : Icons.verified_user,
                    size: 15,
                    color: user == null ? null : AppColors.seedGreen,
                  ),
                  label: ConstrainedBox(
                    constraints: const BoxConstraints(maxWidth: 72),
                    child: Text(
                      label,
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(fontSize: 12),
                    ),
                  ),
                  onPressed: _openAuthSheet,
                ),
              );
            },
          ),
          Padding(
            padding: const EdgeInsets.only(right: 4),
            child: ActionChip(
              avatar: const Icon(Icons.location_on, size: 15),
              label: ConstrainedBox(
                constraints: const BoxConstraints(maxWidth: 88),
                child: Text(
                  _region.displayLabel,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(fontSize: 12),
                ),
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
                    color: ok ? AppColors.statusHealthy : AppColors.statusOffline,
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
                    color: AppColors.sirenBg,
                    borderRadius: BorderRadius.circular(10),
                    border: Border.all(color: AppColors.sirenBorder),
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
                            onSessionIdChanged: (sid) => _activeSessionId = sid,
                            onRulesUpdated: widget.authController.refreshProfile,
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
