import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import 'core/app_theme.dart';
import 'core/recycle_api_client.dart';
import 'features/performance/performance_page.dart';

/// 운영자/개발자 전용 Re:Cycle All 성능·모니터링 독립 앱 진입점.
///
/// 실행/빌드 예시:
/// - 웹 실행: `flutter run -d chrome -t lib/admin_main.dart --dart-define=ADMIN_API_KEY=<키>`
/// - 웹 빌드: `flutter build web --release -t lib/admin_main.dart -o build/admin_web --dart-define=API_BASE_URL=<주소> --dart-define=ADMIN_API_KEY=<키>`
/// - APK 빌드: `flutter build apk --release --flavor admin -t lib/admin_main.dart --dart-define=API_BASE_URL=<주소> --dart-define=ADMIN_API_KEY=<키>`
Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  SystemChrome.setSystemUIOverlayStyle(
    const SystemUiOverlayStyle(
      statusBarColor: Colors.transparent,
      statusBarIconBrightness: Brightness.dark,
    ),
  );
  runApp(RecycleAllAdminApp());
}

class RecycleAllAdminApp extends StatelessWidget {
  RecycleAllAdminApp({
    super.key,
    RecycleApiClient? apiClient,
  }) : apiClient = apiClient ?? RecycleApiClient();

  final RecycleApiClient apiClient;

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Re:Cycle All Admin',
      debugShowCheckedModeBanner: false,
      theme: AppTheme.light(),
      home: AdminShellPage(apiClient: apiClient),
    );
  }
}

class AdminShellPage extends StatefulWidget {
  const AdminShellPage({
    super.key,
    required this.apiClient,
  });

  final RecycleApiClient apiClient;

  @override
  State<AdminShellPage> createState() => _AdminShellPageState();
}

class _AdminShellPageState extends State<AdminShellPage> {
  BackendHealth? _health;
  bool _checkingHealth = true;
  int _reloadTick = 0;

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

  Future<void> _openAdminKeyDialog() async {
    final ctrl = TextEditingController(text: widget.apiClient.adminApiKey);
    final updated = await showDialog<String>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text(
          '관리자 키 (X-Admin-Key)',
          style: TextStyle(fontSize: 17, fontWeight: FontWeight.w800),
        ),
        content: TextField(
          controller: ctrl,
          obscureText: true,
          decoration: const InputDecoration(
            isDense: true,
            labelText: 'ADMIN_API_KEY',
            hintText: '서버 .env의 ADMIN_API_KEY 입력',
          ),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(ctx).pop(),
            child: const Text('취소'),
          ),
          FilledButton(
            onPressed: () => Navigator.of(ctx).pop(ctrl.text.trim()),
            child: const Text('적용'),
          ),
        ],
      ),
    );
    ctrl.dispose();
    if (updated == null || !mounted) return;
    setState(() {
      widget.apiClient.adminApiKey = updated;
      _reloadTick++;
    });
  }

  @override
  Widget build(BuildContext context) {
    final ok = _health?.isHealthy == true;
    final hasKey = widget.apiClient.adminApiKey.isNotEmpty;
    return Scaffold(
      backgroundColor: AppColors.bgCanvas,
      appBar: AppBar(
        titleSpacing: 16,
        backgroundColor: AppColors.bgCanvas,
        surfaceTintColor: Colors.transparent,
        elevation: 0,
        bottom: const PreferredSize(
          preferredSize: Size.fromHeight(1),
          child: Divider(height: 1, thickness: 1, color: AppColors.borderGray),
        ),
        title: Row(
          children: [
            const Text(
              '♻ Re:Cycle All',
              style: TextStyle(
                fontWeight: FontWeight.w800,
                fontSize: 18,
                color: AppColors.textPrimary,
                letterSpacing: -0.4,
              ),
            ),
            const SizedBox(width: 8),
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
              decoration: BoxDecoration(
                color: AppColors.primarySoft,
                borderRadius: BorderRadius.circular(8),
                border: Border.all(color: AppColors.primaryBorder),
              ),
              child: const Text(
                'ADMIN',
                style: TextStyle(
                  fontSize: 11,
                  fontWeight: FontWeight.w800,
                  color: AppColors.deepForest,
                  letterSpacing: 0.4,
                ),
              ),
            ),
          ],
        ),
        actions: [
          Tooltip(
            message: hasKey ? '관리자 키 설정됨 (눌러서 변경)' : '관리자 키 미설정 (눌러서 입력)',
            child: IconButton(
              onPressed: _openAdminKeyDialog,
              icon: Icon(
                hasKey ? Icons.vpn_key_rounded : Icons.vpn_key_outlined,
                size: 20,
                color: hasKey ? AppColors.seedGreen : AppColors.textTertiary,
              ),
            ),
          ),
          Padding(
            padding: const EdgeInsets.only(right: 14),
            child: InkWell(
              onTap: _refreshHealth,
              borderRadius: BorderRadius.circular(20),
              child: Container(
                padding:
                    const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                decoration: BoxDecoration(
                  color:
                      ok ? AppColors.statusHealthyBg : AppColors.dangerBg,
                  borderRadius: BorderRadius.circular(20),
                ),
                child: Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Icon(
                      ok ? Icons.cloud_done_rounded : Icons.cloud_off_rounded,
                      size: 15,
                      color: ok
                          ? AppColors.statusHealthy
                          : AppColors.statusOffline,
                    ),
                    const SizedBox(width: 5),
                    Text(
                      _checkingHealth
                          ? 'API 확인중'
                          : ok
                              ? '정상 (Chroma ${_health!.collectionCount})'
                              : 'API 미연결',
                      style: TextStyle(
                        fontSize: 11.5,
                        fontWeight: FontWeight.w700,
                        color: ok
                            ? AppColors.statusHealthy
                            : AppColors.statusOffline,
                      ),
                    ),
                  ],
                ),
              ),
            ),
          ),
        ],
      ),
      body: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 960),
          child: PerformancePage(
            key: ValueKey(_reloadTick),
            apiClient: widget.apiClient,
            clientLatencies: const [],
            clientFallbackCount: 0,
          ),
        ),
      ),
    );
  }
}
