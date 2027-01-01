import 'dart:async';
import 'dart:math';

import 'package:material_ui/material_ui.dart';

import '../../core/app_theme.dart';

/// 초기 데이터 로딩 시 표시하는 2단계 유머러스 로딩 화면.
///
/// - 1단계: 분리수거 공감형 문구 중 랜덤 표시
/// - 2단계 (3초 초과 시): "조금만요! 생각보다 분리할 게 많네요..."로 자연 전환
class AppLoadingScreen extends StatefulWidget {
  const AppLoadingScreen({
    super.key,
    this.stageTwoDelay = const Duration(seconds: 3),
    this.subLabel,
  });

  final Duration stageTwoDelay;
  final String? subLabel;

  static const List<String> stageOneMessages = [
    '페트병 라벨 떼는 중... (생각보다 잘 안 떼지네요)',
    '종이컵이랑 영수증 몰래 빼두는 중...',
    '이게 일반쓰레기인지 재활용인지 진지하게 고민하는 중...',
    '아이스팩이 물인지 젤인지 흔들어보는 중...',
    '분리수거장 가는 길에 비닐봉지 묶는 중...',
  ];

  static const String stageTwoMessage = '조금만요! 생각보다 분리할 게 많네요...';

  @override
  State<AppLoadingScreen> createState() => _AppLoadingScreenState();
}

class _AppLoadingScreenState extends State<AppLoadingScreen>
    with SingleTickerProviderStateMixin {
  late final AnimationController _pulseController;
  late final String _stageOneText;
  Timer? _stageTwoTimer;
  bool _isStageTwo = false;

  @override
  void initState() {
    super.initState();
    _stageOneText = AppLoadingScreen.stageOneMessages[
        Random().nextInt(AppLoadingScreen.stageOneMessages.length)];
    _pulseController = AnimationController(
      vsync: this,
      duration: const Duration(milliseconds: 1200),
    )..repeat(reverse: true);
    _stageTwoTimer = Timer(widget.stageTwoDelay, () {
      if (!mounted) return;
      setState(() => _isStageTwo = true);
    });
  }

  @override
  void dispose() {
    _stageTwoTimer?.cancel();
    _pulseController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final activeText =
        _isStageTwo ? AppLoadingScreen.stageTwoMessage : _stageOneText;

    return Scaffold(
      backgroundColor: AppColors.bgCanvas,
      body: SafeArea(
        child: Center(
          child: Padding(
            padding: const EdgeInsets.symmetric(horizontal: 28),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                AnimatedBuilder(
                  animation: _pulseController,
                  builder: (context, child) {
                    final scale = 0.94 + (_pulseController.value * 0.08);
                    return Transform.scale(scale: scale, child: child);
                  },
                  child: Container(
                    width: 78,
                    height: 78,
                    decoration: BoxDecoration(
                      color: AppColors.primarySoft,
                      shape: BoxShape.circle,
                      border: Border.all(
                        color: AppColors.primaryBorder,
                        width: 1.5,
                      ),
                      boxShadow: [
                        BoxShadow(
                          color: AppColors.seedGreen.withValues(alpha: 0.14),
                          blurRadius: 18,
                          offset: const Offset(0, 6),
                        ),
                      ],
                    ),
                    child: const Center(
                      child: Icon(
                        Icons.recycling_rounded,
                        size: 40,
                        color: AppColors.seedGreen,
                      ),
                    ),
                  ),
                ),
                const SizedBox(height: 18),
                const Text(
                  'Re:Cycle All',
                  style: TextStyle(
                    fontSize: 22,
                    fontWeight: FontWeight.w800,
                    color: AppColors.textPrimary,
                    letterSpacing: -0.5,
                  ),
                ),
                const SizedBox(height: 12),
                SizedBox(
                  height: 46,
                  child: AnimatedSwitcher(
                    duration: const Duration(milliseconds: 280),
                    child: Text(
                      activeText,
                      key: ValueKey<String>(activeText),
                      textAlign: TextAlign.center,
                      style: TextStyle(
                        fontSize: 14,
                        height: 1.45,
                        fontWeight:
                            _isStageTwo ? FontWeight.w700 : FontWeight.w600,
                        color: _isStageTwo
                            ? AppColors.deepForest
                            : AppColors.textSecondary,
                      ),
                    ),
                  ),
                ),
                const SizedBox(height: 16),
                SizedBox(
                  width: 180,
                  child: ClipRRect(
                    borderRadius: BorderRadius.circular(999),
                    child: const LinearProgressIndicator(
                      minHeight: 5,
                      backgroundColor: AppColors.bgInput,
                      color: AppColors.seedGreen,
                    ),
                  ),
                ),
                if (widget.subLabel != null &&
                    widget.subLabel!.trim().isNotEmpty) ...[
                  const SizedBox(height: 12),
                  Text(
                    widget.subLabel!,
                    style: const TextStyle(
                      fontSize: 12,
                      color: AppColors.textTertiary,
                    ),
                  ),
                ],
              ],
            ),
          ),
        ),
      ),
    );
  }
}
