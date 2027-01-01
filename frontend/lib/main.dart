import 'dart:async';

import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import 'core/app_theme.dart';
import 'core/auth_controller.dart';
import 'core/location_service.dart';
import 'core/recycle_api_client.dart';
import 'features/auth/auth_sheet.dart';
import 'features/auth/welcome_gate_page.dart';
import 'features/easter_eggs/easter_egg.dart';
import 'features/history/history_tab_page.dart';
import 'features/home/app_loading_screen.dart';
import 'features/home/chat_section.dart';
import 'features/home/home_dashboard_page.dart';
import 'features/notifications/notifications_page.dart';
import 'features/search/nearby_places_view.dart';
import 'features/search/search_page.dart';
import 'features/settings/account_and_inquiry_page.dart';
import 'features/settings/my_managed_spaces_page.dart';
import 'features/settings/my_spaces_page.dart';
import 'features/settings/nearby_spaces_page.dart';
import 'features/settings/settings_page.dart';
import 'shared/region_picker_sheet.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  await SystemChrome.setPreferredOrientations([
    DeviceOrientation.portraitUp,
  ]);
  SystemChrome.setSystemUIOverlayStyle(
    const SystemUiOverlayStyle(
      statusBarColor: Colors.transparent,
      statusBarIconBrightness: Brightness.dark,
    ),
  );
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
          return const AppLoadingScreen(subLabel: '계정 정보를 확인하고 있어요');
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

/// 메인 앱 네비게이션 셸.
///
/// View 인덱스 구성:
/// - `0`: 메인 홈 대시보드 (상단 로고 탭 시 복귀, 초기 진입 화면)
/// - `1`: 상세검색
/// - `2`: 대화기록
/// - `3`: 주변수거함
/// - `4`: 환경설정
/// - `5`: AI 채팅 (중앙 원형 로고 FAB 모핑 진입 / 대화기록 선택 진입)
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

class _MainShellPageState extends State<MainShellPage>
    with SingleTickerProviderStateMixin {
  static const int _viewHome = 0;
  static const int _viewSearch = 1;
  static const int _viewChat = 5;

  final GlobalKey<ChatSectionState> _chatKey = GlobalKey<ChatSectionState>();

  int _viewIndex = _viewHome;
  bool _bootstrapping = true;
  bool _switchingSpace = false;

  RegionSelection _region = const RegionSelection();
  BackendHealth? _health;
  bool _checkingHealth = true;
  bool _sirenActive = false;
  int _logoTapCount = 0;
  String? _activeSessionId;

  // 공간 & 설정 & 팁 상태
  List<UserSpace> _mySpaces = const [];
  List<SharedSpace> _managedSpaces = const [];
  SharedSpace? _guestActiveSpace;
  SharedSpace? _suggestedSpace;
  UserAppSettings _settings = const UserAppSettings();
  RecyclingTip? _currentTip;
  bool _loadingTip = false;
  final List<int> _seenTipIds = <int>[];
  int _unreadNotificationCount = 0;

  // FAB 툴팁 & 로고 버튼 ↔ 실제 채팅 입력창 모핑 애니메이션 상태
  bool _showFabTooltip = true;
  Timer? _fabTooltipTimer;
  late final AnimationController _morphController;
  bool _morphActive = false;
  bool _morphToChat = true;

  UserSpace? get _activeUserSpace {
    for (final s in _mySpaces) {
      if (s.isActive) return s;
    }
    return null;
  }

  String? get _activeSpaceName =>
      _activeUserSpace?.spaceName ?? _guestActiveSpace?.name;

  int get _activeSpaceRuleCount =>
      _activeUserSpace?.rules.length ?? _guestActiveSpace?.rules.length ?? 0;

  @override
  void initState() {
    super.initState();
    final user = widget.authController.user;
    if (user != null && user.hasSavedRegion) {
      _region = user.toRegionSelection();
    }
    _morphController = AnimationController(
      vsync: this,
      duration: const Duration(milliseconds: 440),
      reverseDuration: const Duration(milliseconds: 380),
    )..addStatusListener((status) {
        if (status == AnimationStatus.completed ||
            status == AnimationStatus.dismissed) {
          if (mounted && _morphActive) {
            setState(() => _morphActive = false);
          }
        }
      });

    _bootstrapInitialData();
  }

  @override
  void dispose() {
    _fabTooltipTimer?.cancel();
    _morphController.dispose();
    super.dispose();
  }

  Future<void> _bootstrapInitialData() async {
    final tasks = <Future<void>>[
      _refreshHealth(),
      _loadRandomTip(resetOnExhausted: true),
      if (widget.authController.isLoggedIn) ...[
        _loadUserSpacesAndManaged(),
        _loadUserSettings(),
        _loadUnreadNotifications(),
      ],
    ];
    try {
      await Future.wait(tasks).timeout(const Duration(seconds: 5));
    } catch (_) {
      // 일부 API가 느리거나 오프라인이어도 안전하게 홈으로 진입
    }
    if (!mounted) return;
    setState(() => _bootstrapping = false);
    _startFabTooltipTimer();
  }

  void _startFabTooltipTimer() {
    _fabTooltipTimer?.cancel();
    _fabTooltipTimer = Timer(const Duration(seconds: 7), () {
      if (mounted && _showFabTooltip) {
        setState(() => _showFabTooltip = false);
      }
    });
  }

  Future<void> _refreshHealth() async {
    if (mounted) setState(() => _checkingHealth = true);
    final result = await widget.apiClient.checkHealth();
    if (!mounted) return;
    setState(() {
      _health = result;
      _checkingHealth = false;
    });
  }

  Future<void> _loadUserSpacesAndManaged() async {
    if (!widget.authController.isLoggedIn) return;
    try {
      final results = await Future.wait([
        widget.apiClient.fetchMySpaces(),
        widget.apiClient.fetchMyManagedSpaces(),
      ]);
      if (!mounted) return;
      final myRes =
          results[0] as ({int? activeUserSpaceId, List<UserSpace> items});
      final managed = results[1] as List<SharedSpace>;
      setState(() {
        _mySpaces = myRes.items;
        _managedSpaces = managed;
        final active = _activeUserSpace;
        if (active != null &&
            (active.province ?? '').isNotEmpty &&
            (active.district ?? '').isNotEmpty) {
          _region = RegionSelection(
            province: active.province ?? '',
            district: active.district ?? '',
            neighborhood: active.neighborhood ?? '',
          );
        }
      });
    } catch (_) {}
  }

  Future<void> _loadUserSettings() async {
    if (!widget.authController.isLoggedIn) return;
    try {
      final s = await widget.apiClient.fetchUserSettings();
      if (!mounted) return;
      setState(() => _settings = s);
    } catch (_) {}
  }

  Future<void> _loadUnreadNotifications() async {
    if (!widget.authController.isLoggedIn) {
      if (mounted && _unreadNotificationCount != 0) {
        setState(() => _unreadNotificationCount = 0);
      }
      return;
    }
    try {
      final res = await widget.apiClient.fetchMyNotifications(limit: 50);
      if (!mounted) return;
      setState(() => _unreadNotificationCount = res.unreadCount);
    } catch (_) {}
  }

  Future<void> _openNotificationsPage() async {
    await Navigator.of(context).push(
      MaterialPageRoute<void>(
        builder: (navCtx) => NotificationsPage(
          apiClient: widget.apiClient,
          authController: widget.authController,
          onTapLogin: _openAuthSheet,
          onUnreadCountChanged: (count) {
            if (mounted) setState(() => _unreadNotificationCount = count);
          },
          onOpenInquiry: () {
            Navigator.of(navCtx).push(
              MaterialPageRoute<void>(
                builder: (_) => CustomerInquiryPage(
                  apiClient: widget.apiClient,
                  authController: widget.authController,
                  onTapLogin: _openAuthSheet,
                ),
              ),
            );
          },
          onOpenMySpaces: () {
            Navigator.of(navCtx).push(
              MaterialPageRoute<void>(
                builder: (_) => MySpacesPage(
                  apiClient: widget.apiClient,
                  authController: widget.authController,
                  currentRegion: _region,
                  activeSessionId: _activeSessionId,
                  guestActiveSpace: _guestActiveSpace,
                  locationFetcher: widget.locationFetcher,
                  onSpacesChanged: _loadUserSpacesAndManaged,
                  onGuestSpaceApplied: _applyGuestSpace,
                ),
              ),
            );
          },
          onOpenManagedSpaces: () {
            Navigator.of(navCtx).push(
              MaterialPageRoute<void>(
                builder: (_) => MyManagedSpacesPage(
                  apiClient: widget.apiClient,
                  currentRegion: _region,
                  locationFetcher: widget.locationFetcher,
                  onSpacesUpdated: _loadUserSpacesAndManaged,
                ),
              ),
            );
          },
        ),
      ),
    );
    if (mounted && widget.authController.isLoggedIn) {
      await _loadUnreadNotifications();
    }
  }

  Future<void> _loadRandomTip({bool resetOnExhausted = false}) async {
    if (mounted) setState(() => _loadingTip = true);
    try {
      final spaceType = _activeUserSpace?.tipSpaceType ??
          (_guestActiveSpace != null ? 'office' : 'common');
      final tip = await widget.apiClient.fetchRandomTip(
        spaceType: spaceType,
        excludeIds: _seenTipIds,
      );
      if (!mounted) return;
      if (!_seenTipIds.contains(tip.id)) {
        _seenTipIds.add(tip.id);
        if (_seenTipIds.length > 10) {
          _seenTipIds.removeAt(0);
        }
      } else if (resetOnExhausted) {
        _seenTipIds
          ..clear()
          ..add(tip.id);
      }
      setState(() {
        _currentTip = tip;
        _loadingTip = false;
      });
    } catch (_) {
      if (mounted) setState(() => _loadingTip = false);
    }
  }

  void _triggerMorph({required bool toChat}) {
    setState(() {
      _morphToChat = toChat;
      _morphActive = true;
    });
    if (toChat) {
      _morphController.forward(from: _morphController.value);
    } else {
      _morphController.reverse(from: _morphController.value);
    }
  }

  void _enterChatView() {
    if (_showFabTooltip) {
      _showFabTooltip = false;
      _fabTooltipTimer?.cancel();
    }
    if (_viewIndex == _viewChat) return;
    setState(() => _viewIndex = _viewChat);
    _triggerMorph(toChat: true);
  }

  /// 다른 탭(또는 홈)으로 이동 시 화면은 즉시 전환하고,
  /// 채팅에서 나가는 경우 실제 채팅 입력창을 원형 로고 버튼으로 축소 복귀합니다.
  void _navigateToView(int targetIndex) {
    final leavingChat = _viewIndex == _viewChat && targetIndex != _viewChat;
    if (_viewIndex != targetIndex) {
      setState(() => _viewIndex = targetIndex);
      if (targetIndex == _viewHome) {
        _loadRandomTip();
      }
    }
    if (leavingChat) {
      _triggerMorph(toChat: false);
    }
  }

  void _onLogoTapped() {
    if (_viewIndex != _viewHome) {
      _logoTapCount = 0;
      _navigateToView(_viewHome);
      return;
    }
    setState(() => _logoTapCount++);
    if (_logoTapCount >= 5) {
      _logoTapCount = 0;
      showDialog<void>(
        context: context,
        builder: (_) => const EasterEggQuizDialog(),
      );
    }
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
    if (mounted && widget.authController.isLoggedIn) {
      await _loadUserSpacesAndManaged();
      await _loadUserSettings();
      await _loadUnreadNotifications();
    } else if (mounted) {
      setState(() => _unreadNotificationCount = 0);
    }
  }

  Future<void> _openSpaceQuickSwitcher() async {
    if (!widget.authController.isLoggedIn) {
      await Navigator.of(context).push(
        MaterialPageRoute<void>(
          builder: (_) => NearbySpacesPage(
            apiClient: widget.apiClient,
            authController: widget.authController,
            currentRegion: _region,
            activeSessionId: _activeSessionId,
            locationFetcher: widget.locationFetcher,
            onSpaceApplied: _applyGuestSpace,
          ),
        ),
      );
      return;
    }

    await showModalBottomSheet<void>(
      context: context,
      showDragHandle: true,
      backgroundColor: AppColors.bgCanvas,
      builder: (ctx) => SafeArea(
        child: Padding(
          padding: const EdgeInsets.fromLTRB(16, 4, 16, 18),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              const Text(
                '적용 공간 빠른 전환',
                style: TextStyle(
                  fontSize: 16.5,
                  fontWeight: FontWeight.w800,
                  color: AppColors.textPrimary,
                ),
              ),
              const SizedBox(height: 10),
              if (_mySpaces.isEmpty)
                const Padding(
                  padding: EdgeInsets.symmetric(vertical: 12),
                  child: Text(
                    '등록된 공간이 아직 없어요. 공간 관리에서 집·직장·공유오피스를 추가해 보세요.',
                    style: TextStyle(
                      fontSize: 13,
                      color: AppColors.textSecondary,
                    ),
                  ),
                )
              else
                for (final sp in _mySpaces)
                  ListTile(
                    contentPadding: const EdgeInsets.symmetric(horizontal: 6),
                    leading: Icon(
                      sp.isActive
                          ? Icons.check_circle_rounded
                          : Icons.apartment_rounded,
                      color: sp.isActive
                          ? AppColors.seedGreen
                          : AppColors.textTertiary,
                    ),
                    title: Text(
                      '${sp.label} · ${sp.spaceName}',
                      style: TextStyle(
                        fontSize: 14,
                        fontWeight:
                            sp.isActive ? FontWeight.w800 : FontWeight.w600,
                      ),
                    ),
                    subtitle: Text(
                      '${sp.regionSummary} · 규칙 ${sp.rules.length}개',
                      style: const TextStyle(fontSize: 12),
                    ),
                    onTap: () async {
                      Navigator.of(ctx).pop();
                      setState(() => _switchingSpace = true);
                      try {
                        await widget.apiClient.activateMySpace(sp.id);
                        await _loadUserSpacesAndManaged();
                        await _loadRandomTip();
                      } finally {
                        if (mounted) setState(() => _switchingSpace = false);
                      }
                    },
                  ),
              const SizedBox(height: 8),
              OutlinedButton.icon(
                onPressed: () {
                  Navigator.of(ctx).pop();
                  Navigator.of(context).push(
                    MaterialPageRoute<void>(
                      builder: (_) => MySpacesPage(
                        apiClient: widget.apiClient,
                        authController: widget.authController,
                        currentRegion: _region,
                        activeSessionId: _activeSessionId,
                        guestActiveSpace: _guestActiveSpace,
                        locationFetcher: widget.locationFetcher,
                        onSpacesChanged: _loadUserSpacesAndManaged,
                        onGuestSpaceApplied: _applyGuestSpace,
                      ),
                    ),
                  );
                },
                icon: const Icon(Icons.tune_rounded, size: 17),
                label: const Text('내 공간 관리 · 주변 공간 찾기'),
              ),
            ],
          ),
        ),
      ),
    );
  }

  void _applyGuestSpace(SharedSpace? space) {
    setState(() {
      _guestActiveSpace = space;
      if (space != null &&
          space.province.isNotEmpty &&
          space.district.isNotEmpty) {
        _region = RegionSelection(
          province: space.province,
          district: space.district,
          neighborhood: space.neighborhood ?? '',
        );
      }
    });
    _loadRandomTip();
  }

  @override
  Widget build(BuildContext context) {
    if (_bootstrapping) {
      return const AppLoadingScreen();
    }

    final ok = _health?.isHealthy == true;
    final inChat = _viewIndex == _viewChat;
    final mq = MediaQuery.of(context);
    final safeBottom = mq.padding.bottom;
    final keyboardOpen = mq.viewInsets.bottom > 0;
    final barHeight = safeBottom + 64.0;
    final activeBottom = (inChat && !_morphActive && keyboardOpen)
        ? (mq.viewInsets.bottom > barHeight ? mq.viewInsets.bottom : barHeight)
        : barHeight;
    final showMorphLayer = _morphActive || inChat || !keyboardOpen;

    final isHome = _viewIndex == _viewHome;
    return PopScope(
      canPop: isHome,
      onPopInvokedWithResult: (didPop, _) {
        if (!didPop && !isHome) {
          _navigateToView(_viewHome);
        }
      },
      child: Stack(
        children: [
        Scaffold(
      backgroundColor: AppColors.bgCanvas,
      appBar: AppBar(
        titleSpacing: 14,
        backgroundColor: AppColors.bgCanvas,
        surfaceTintColor: Colors.transparent,
        elevation: 0,
        bottom: const PreferredSize(
          preferredSize: Size.fromHeight(1),
          child: Divider(height: 1, thickness: 1, color: AppColors.borderGray),
        ),
        title: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            GestureDetector(
              onTap: _onLogoTapped,
              child: Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  ClipRRect(
                    borderRadius: BorderRadius.circular(8),
                    child: Image.asset(
                      'assets/images/app_icon.png',
                      width: 28,
                      height: 28,
                      fit: BoxFit.cover,
                      errorBuilder: (_, _, _) => Container(
                        width: 28,
                        height: 28,
                        color: AppColors.seedGreen,
                        child: const Icon(
                          Icons.recycling_rounded,
                          size: 18,
                          color: Colors.white,
                        ),
                      ),
                    ),
                  ),
                  if (isHome) ...[
                    const SizedBox(width: 8),
                    const Text(
                      'Re:Cycle All',
                      style: TextStyle(
                        fontWeight: FontWeight.w800,
                        fontSize: 17.5,
                        color: AppColors.textPrimary,
                        letterSpacing: -0.4,
                      ),
                    ),
                  ],
                ],
              ),
            ),
            if (!isHome) ...[
              const SizedBox(width: 8),
              Tooltip(
                message: '홈으로 돌아가기',
                child: InkWell(
                  onTap: () => _navigateToView(_viewHome),
                  borderRadius: BorderRadius.circular(999),
                  child: Container(
                    padding: const EdgeInsets.symmetric(
                      horizontal: 10,
                      vertical: 5,
                    ),
                    decoration: BoxDecoration(
                      color: AppColors.primarySoft,
                      borderRadius: BorderRadius.circular(999),
                      border: Border.all(color: AppColors.primaryBorder),
                    ),
                    child: const Row(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        Icon(
                          Icons.home_rounded,
                          size: 15,
                          color: AppColors.seedGreen,
                        ),
                        SizedBox(width: 4),
                        Text(
                          '홈',
                          style: TextStyle(
                            fontSize: 12.5,
                            fontWeight: FontWeight.w800,
                            color: AppColors.deepForest,
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
              ),
            ],
          ],
        ),
        actions: [
          Padding(
            padding: const EdgeInsets.only(right: 4),
            child: ActionChip(
              visualDensity: VisualDensity.compact,
              backgroundColor: _activeSpaceName != null
                  ? AppColors.primarySoft
                  : AppColors.bgInput,
              side: BorderSide(
                color: _activeSpaceName != null
                    ? AppColors.primaryBorder
                    : Colors.transparent,
              ),
              shape: RoundedRectangleBorder(
                borderRadius: BorderRadius.circular(20),
              ),
              avatar: Icon(
                _activeSpaceName != null
                    ? Icons.apartment_rounded
                    : Icons.location_on_rounded,
                size: 15,
                color: AppColors.seedGreen,
              ),
              label: ConstrainedBox(
                constraints: const BoxConstraints(maxWidth: 112),
                child: Text(
                  _activeSpaceName ?? _region.displayLabel,
                  overflow: TextOverflow.ellipsis,
                  style: TextStyle(
                    fontSize: 12,
                    fontWeight: FontWeight.w700,
                    color: _activeSpaceName != null
                        ? AppColors.deepForest
                        : AppColors.textPrimary,
                  ),
                ),
              ),
              onPressed: _activeSpaceName != null
                  ? _openSpaceQuickSwitcher
                  : _pickRegion,
            ),
          ),
          IconButton(
            tooltip: '알림',
            visualDensity: VisualDensity.compact,
            onPressed: _openNotificationsPage,
            icon: Stack(
              clipBehavior: Clip.none,
              children: [
                const Icon(
                  Icons.notifications_none_rounded,
                  size: 22,
                  color: AppColors.textPrimary,
                ),
                if (_unreadNotificationCount > 0)
                  Positioned(
                    right: -3,
                    top: -3,
                    child: Container(
                      padding: const EdgeInsets.symmetric(
                        horizontal: 4,
                        vertical: 1,
                      ),
                      constraints: const BoxConstraints(minWidth: 15),
                      decoration: BoxDecoration(
                        color: AppColors.dangerText,
                        borderRadius: BorderRadius.circular(999),
                      ),
                      child: Text(
                        _unreadNotificationCount > 9
                            ? '9+'
                            : '$_unreadNotificationCount',
                        textAlign: TextAlign.center,
                        style: const TextStyle(
                          fontSize: 9.5,
                          fontWeight: FontWeight.w800,
                          color: Colors.white,
                        ),
                      ),
                    ),
                  ),
              ],
            ),
          ),
          Padding(
            padding: const EdgeInsets.only(right: 12),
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
                  child: Container(
                    width: 28,
                    height: 28,
                    decoration: BoxDecoration(
                      color: ok
                          ? AppColors.statusHealthyBg
                          : AppColors.dangerBg,
                      shape: BoxShape.circle,
                    ),
                    child: Icon(
                      ok ? Icons.cloud_done_rounded : Icons.cloud_off_rounded,
                      size: 16,
                      color: ok
                          ? AppColors.statusHealthy
                          : AppColors.statusOffline,
                    ),
                  ),
                ),
              ),
            ),
          ),
        ],
      ),
      body: Stack(
        children: [
          Center(
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 960),
              child: Column(
                children: [
                  if (_sirenActive)
                    Container(
                      margin: const EdgeInsets.fromLTRB(16, 10, 16, 0),
                      padding: const EdgeInsets.symmetric(
                        horizontal: 14,
                        vertical: 10,
                      ),
                      decoration: BoxDecoration(
                        color: AppColors.sirenBg,
                        borderRadius: BorderRadius.circular(12),
                        border: Border.all(color: AppColors.sirenBorder),
                      ),
                      child: Row(
                        children: [
                          const Expanded(
                            child: Text(
                              '긴급 환경보안관 경보 발동 중 (장난입니다. 실제 신고 아님)',
                              style: TextStyle(
                                fontSize: 12.5,
                                fontWeight: FontWeight.w700,
                                color: AppColors.dangerText,
                              ),
                            ),
                          ),
                          TextButton(
                            onPressed: () =>
                                setState(() => _sirenActive = false),
                            style: TextButton.styleFrom(
                              foregroundColor: AppColors.dangerText,
                              visualDensity: VisualDensity.compact,
                            ),
                            child: const Text('해제'),
                          ),
                        ],
                      ),
                    ),
                  Expanded(
                    child: IndexedStack(
                      index: _viewIndex,
                      children: [
                        // 0: 메인 홈 대시보드
                        HomeDashboardPage(
                          apiClient: widget.apiClient,
                          region: _region,
                          activeSpace: _activeUserSpace,
                          guestActiveSpace: _guestActiveSpace,
                          suggestedSpace: _suggestedSpace,
                          currentTip: _currentTip,
                          loadingTip: _loadingTip,
                          switchingSpace: _switchingSpace,
                          onTapSetRegion: _pickRegion,
                          onTapSwitchSpace: _openSpaceQuickSwitcher,
                          onAcceptSuggestedSpace: () async {
                            final sp = _suggestedSpace;
                            if (sp == null) return;
                            setState(() => _suggestedSpace = null);
                            if (widget.authController.isLoggedIn) {
                              await widget.apiClient.addMySpace(
                                label: '자주 가는 곳',
                                spaceId: sp.id,
                                activate: true,
                              );
                              await _loadUserSpacesAndManaged();
                            } else {
                              _applyGuestSpace(sp);
                            }
                          },
                          onDismissSuggestedSpace: () =>
                              setState(() => _suggestedSpace = null),
                          onRefreshTip: () =>
                              _loadRandomTip(resetOnExhausted: true),
                          onStartChat: _enterChatView,
                          onOpenNearbySpaces: () => Navigator.of(context).push(
                            MaterialPageRoute<void>(
                              builder: (_) => NearbySpacesPage(
                                apiClient: widget.apiClient,
                                authController: widget.authController,
                                currentRegion: _region,
                                activeSessionId: _activeSessionId,
                                locationFetcher: widget.locationFetcher,
                                onSpaceApplied: (shared) {
                                  if (widget.authController.isLoggedIn) {
                                    _loadUserSpacesAndManaged();
                                  } else {
                                    _applyGuestSpace(shared);
                                  }
                                },
                              ),
                            ),
                          ),
                          onOpenDetailSearch: () =>
                              _navigateToView(_viewSearch),
                        ),
                        // 1: 상세검색
                        SearchPage(apiClient: widget.apiClient),
                        // 2: 대화기록
                        HistoryTabPage(
                          apiClient: widget.apiClient,
                          currentSessionId: _activeSessionId,
                          onSelectSession: (sid, loaded) {
                            _chatKey.currentState
                                ?.loadExternalSession(sid, loaded);
                            _enterChatView();
                          },
                          onDeletedSession: (sid) {
                            _chatKey.currentState
                                ?.handleExternalDeletedSession(sid);
                          },
                          onStartNewChat: () {
                            _chatKey.currentState?.startNewChat();
                            _enterChatView();
                          },
                        ),
                        // 3: 주변수거함
                        NearbyPlacesView(
                          apiClient: widget.apiClient,
                          region: _region,
                          locationFetcher: widget.locationFetcher,
                          isActive: _viewIndex == 3,
                        ),
                        // 4: 환경설정
                        SettingsPage(
                          apiClient: widget.apiClient,
                          authController: widget.authController,
                          currentRegion: _region,
                          activeSpace: _activeUserSpace,
                          guestActiveSpace: _guestActiveSpace,
                          mySpaceCount: _mySpaces.length,
                          managedSpaceCount: _managedSpaces.length,
                          settings: _settings,
                          activeSessionId: _activeSessionId,
                          unreadNotificationCount: _unreadNotificationCount,
                          locationFetcher: widget.locationFetcher,
                          onTapAccount: _openAuthSheet,
                          onTapRegion: _pickRegion,
                          onSpacesChanged: _loadUserSpacesAndManaged,
                          onGuestSpaceApplied: _applyGuestSpace,
                          onSettingsUpdated: (updated) {
                            setState(() => _settings = updated);
                          },
                          onOpenNotifications: _openNotificationsPage,
                        ),
                        // 5: AI 채팅 (하단 입력창은 외부 모핑 위젯이 직접 담당)
                        AnimatedBuilder(
                          animation: _morphController,
                          builder: (context, child) {
                            if (!_morphActive || !_morphToChat) {
                              return child!;
                            }
                            final raw = _morphController.value;
                            final reveal = ((raw - 0.25) / 0.60).clamp(0.0, 1.0);
                            final curved = Curves.easeOutCubic.transform(reveal);
                            return Opacity(
                              opacity: curved,
                              child: Transform.translate(
                                offset: Offset(0, (1.0 - curved) * 12.0),
                                child: child,
                              ),
                            );
                          },
                          child: ChatSection(
                            key: _chatKey,
                            showComposer: false,
                            apiClient: widget.apiClient,
                            region: _region,
                            photoPicker: widget.photoPicker,
                            activeSpaceName: _activeSpaceName,
                            activeSpaceRuleCount: _activeSpaceRuleCount,
                            defaultLanguage: _settings.defaultLanguage,
                            onTapActiveSpace: _openSpaceQuickSwitcher,
                            onSessionIdChanged: (sid) => _activeSessionId = sid,
                            onRulesUpdated: widget.authController.refreshProfile,
                            onSirenTriggered: () =>
                                setState(() => _sirenActive = true),
                            onMeasuredTurn: (_, _) {},
                          ),
                        ),
                      ],
                    ),
                  ),
                ],
              ),
            ),
          ),

          // FAB 상단 가이드 말풍선 (홈 등 채팅 외 화면에서 일시 표시)
          if (!inChat && !_morphActive && !keyboardOpen && _showFabTooltip)
            Positioned(
              left: 0,
              right: 0,
              bottom: 38,
              child: Center(
                child: GestureDetector(
                  onTap: _enterChatView,
                  child: Container(
                    padding: const EdgeInsets.symmetric(
                      horizontal: 14,
                      vertical: 8,
                    ),
                    decoration: BoxDecoration(
                      color: AppColors.textPrimary,
                      borderRadius: BorderRadius.circular(999),
                      boxShadow: [
                        BoxShadow(
                          color: Colors.black.withValues(alpha: 0.14),
                          blurRadius: 10,
                          offset: const Offset(0, 4),
                        ),
                      ],
                    ),
                    child: const Text(
                      '여기를 눌러 대화 시작하기',
                      style: TextStyle(
                        fontSize: 12,
                        fontWeight: FontWeight.w700,
                        color: Colors.white,
                      ),
                    ),
                  ),
                ),
              ),
            ),
        ],
      ),
      bottomNavigationBar: _CustomBottomBar(
        viewIndex: _viewIndex,
        inChat: inChat,
        onSelectView: _navigateToView,
      ),
    ),
        // 단일 지속 위젯: 원형 로고 버튼(t=0) 자체가 둥근 캡슐 채팅 입력창(ChatComposerBar, t=1)으로 확장·축소됨
        if (showMorphLayer)
          Positioned.fill(
            child: AnimatedBuilder(
              animation: _morphController,
              builder: (context, _) {
                final raw = _morphActive
                    ? _morphController.value
                    : (inChat ? 1.0 : 0.0);
                final t = Curves.easeInOutCubic.transform(raw);
                final colorT = Curves.easeOutQuad.transform(
                  (raw / 0.55).clamp(0.0, 1.0),
                );
                final targetW = (mq.size.width - 24).clamp(240.0, 936.0);
                final isSettledChat = inChat && !_morphActive;
                final isRestingFab = !inChat && !_morphActive;
                final showComposerContent = inChat || _morphActive;
                final liveComposer =
                    _chatKey.currentState?.buildComposerBar(decorated: false) ??
                    const SizedBox.shrink();

                // 채팅 정착 상태(t=1)에서는 동일한 둥근 캡슐 디자인을 유지하면서 여러 줄 입력에 맞춰 자연스럽게 높이 확장
                if (isSettledChat) {
                  return Align(
                    alignment: Alignment.bottomCenter,
                    child: Padding(
                      padding: EdgeInsets.only(bottom: activeBottom + 10.0),
                      child: Container(
                        width: targetW,
                        decoration: BoxDecoration(
                          color: AppColors.bgSubtle,
                          borderRadius: BorderRadius.circular(
                            ChatComposerBar.capsuleRadius,
                          ),
                          border: Border.all(
                            color: AppColors.borderStrong,
                            width: 1.0,
                          ),
                          boxShadow: [
                            BoxShadow(
                              color: Colors.black.withValues(alpha: 0.08),
                              blurRadius: 16,
                              offset: const Offset(0, 4),
                            ),
                          ],
                        ),
                        child: ClipRRect(
                          borderRadius: BorderRadius.circular(
                            ChatComposerBar.capsuleRadius,
                          ),
                          child: Material(
                            type: MaterialType.transparency,
                            child: liveComposer,
                          ),
                        ),
                      ),
                    ),
                  );
                }

                final width = 58.0 + (targetW - 58.0) * t;
                final height =
                    58.0 + (ChatComposerBar.capsuleHeight - 58.0) * t;
                final radius =
                    29.0 - ((29.0 - ChatComposerBar.capsuleRadius) * t);
                final bottomOffset =
                    (safeBottom + 35.0) +
                    ((barHeight + 10.0) - (safeBottom + 35.0)) * t;
                final iconOpacity = (1.0 - (raw / 0.30)).clamp(0.0, 1.0);
                final composerOpacity = ((raw - 0.22) / 0.45).clamp(0.0, 1.0);

                final container = Container(
                  width: width,
                  height: height,
                  decoration: BoxDecoration(
                    color: Color.lerp(
                      AppColors.seedGreen,
                      AppColors.bgSubtle,
                      colorT,
                    ),
                    borderRadius: BorderRadius.circular(radius),
                    border: Border.all(
                      color: Color.lerp(
                        AppColors.bgCanvas,
                        AppColors.borderStrong,
                        t,
                      )!,
                      width: 2.6 - (1.6 * t),
                    ),
                    boxShadow: [
                      BoxShadow(
                        color: Colors.black.withValues(
                          alpha: 0.18 - (0.10 * t),
                        ),
                        blurRadius: 12 + (4 * t),
                        offset: const Offset(0, 4),
                      ),
                    ],
                  ),
                  child: ClipRRect(
                    borderRadius: BorderRadius.circular(radius),
                    child: Material(
                      type: MaterialType.transparency,
                      child: Stack(
                        alignment: Alignment.center,
                        children: [
                          if (showComposerContent && composerOpacity > 0.01)
                            IgnorePointer(
                              child: OverflowBox(
                                minWidth: targetW,
                                maxWidth: targetW,
                                minHeight: 0,
                                maxHeight: double.infinity,
                                alignment: Alignment.center,
                                child: Opacity(
                                  opacity: composerOpacity,
                                  child: liveComposer,
                                ),
                              ),
                            ),
                          if (iconOpacity > 0.01)
                            IgnorePointer(
                              child: Opacity(
                                opacity: iconOpacity,
                                child: Transform.scale(
                                  scale: 1.0 - (t * 0.40),
                                  child: const Icon(
                                    Icons.recycling_rounded,
                                    color: Colors.white,
                                    size: 30,
                                  ),
                                ),
                              ),
                            ),
                        ],
                      ),
                    ),
                  ),
                );

                return Align(
                  alignment: Alignment.bottomCenter,
                  child: Padding(
                    padding: EdgeInsets.only(bottom: bottomOffset),
                    child: isRestingFab
                        ? Tooltip(
                            message: '분리배출 AI 대화 시작',
                            child: Material(
                              type: MaterialType.transparency,
                              child: InkWell(
                                onTap: _enterChatView,
                                customBorder: const CircleBorder(),
                                child: container,
                              ),
                            ),
                          )
                        : IgnorePointer(child: container),
                  ),
                );
              },
            ),
          ),
        ],
      ),
    );
  }
}

class _CustomBottomBar extends StatelessWidget {
  const _CustomBottomBar({
    required this.viewIndex,
    required this.inChat,
    required this.onSelectView,
  });

  final int viewIndex;
  final bool inChat;
  final ValueChanged<int> onSelectView;

  @override
  Widget build(BuildContext context) {
    return BottomAppBar(
      color: AppColors.bgCanvas,
      surfaceTintColor: Colors.transparent,
      elevation: 0,
      height: 64,
      padding: EdgeInsets.zero,
      child: Container(
        decoration: const BoxDecoration(
          border: Border(
            top: BorderSide(color: AppColors.borderGray, width: 1),
          ),
        ),
        child: Row(
          children: [
            _BottomTabItem(
              icon: Icons.search_outlined,
              selectedIcon: Icons.search_rounded,
              label: '상세검색',
              selected: viewIndex == 1,
              onTap: () => onSelectView(1),
            ),
            _BottomTabItem(
              icon: Icons.chat_bubble_outline_rounded,
              selectedIcon: Icons.chat_bubble_rounded,
              label: '대화기록',
              selected: viewIndex == 2,
              onTap: () => onSelectView(2),
            ),
            AnimatedContainer(
              duration: const Duration(milliseconds: 360),
              curve: Curves.easeInOutCubic,
              width: inChat ? 0 : 64,
            ),
            _BottomTabItem(
              icon: Icons.place_outlined,
              selectedIcon: Icons.place_rounded,
              label: '주변수거함',
              selected: viewIndex == 3,
              onTap: () => onSelectView(3),
            ),
            _BottomTabItem(
              icon: Icons.settings_outlined,
              selectedIcon: Icons.settings_rounded,
              label: '환경설정',
              selected: viewIndex == 4,
              onTap: () => onSelectView(4),
            ),
          ],
        ),
      ),
    );
  }
}

class _BottomTabItem extends StatelessWidget {
  const _BottomTabItem({
    required this.icon,
    required this.selectedIcon,
    required this.label,
    required this.selected,
    required this.onTap,
  });

  final IconData icon;
  final IconData selectedIcon;
  final String label;
  final bool selected;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final color = selected ? AppColors.seedGreen : AppColors.textTertiary;
    return Expanded(
      child: InkWell(
        onTap: onTap,
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            Icon(selected ? selectedIcon : icon, size: 22, color: color),
            const SizedBox(height: 3),
            Text(
              label,
              style: TextStyle(
                fontSize: 11,
                fontWeight: selected ? FontWeight.w800 : FontWeight.w600,
                color: color,
              ),
            ),
          ],
        ),
      ),
    );
  }
}
