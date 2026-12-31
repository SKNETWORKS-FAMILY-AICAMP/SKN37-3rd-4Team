import 'package:material_ui/material_ui.dart';

import '../../core/app_theme.dart';
import '../../core/auth_controller.dart';
import '../../core/recycle_api_client.dart';
import 'auth_sheet.dart';

/// 앱 첫 진입 시 로그인(카카오 / 이메일) 또는 게스트 이용을 선택하는 시작 화면.
/// 당근 온보딩 스타일의 여백 중심 화이트 캔버스 + 컴팩트한 세로 비율.
class WelcomeGatePage extends StatefulWidget {
  const WelcomeGatePage({
    super.key,
    required this.authController,
    required this.onContinueAsGuest,
  });

  final AuthController authController;
  final VoidCallback onContinueAsGuest;

  @override
  State<WelcomeGatePage> createState() => _WelcomeGatePageState();
}

class _WelcomeGatePageState extends State<WelcomeGatePage> {
  String? _error;

  Future<void> _startKakaoLogin() async {
    setState(() => _error = null);
    try {
      await widget.authController.loginWithKakao();
    } catch (e) {
      if (!mounted) return;
      setState(() => _error = e.toString().replaceFirst('Exception: ', ''));
    }
  }

  Future<void> _openEmailAuthSheet() async {
    await showAuthSheet(
      context,
      authController: widget.authController,
      currentRegion: const RegionSelection(),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: AppColors.bgCanvas,
      body: SafeArea(
        child: Center(
          child: SingleChildScrollView(
            padding: const EdgeInsets.symmetric(horizontal: 24, vertical: 16),
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 420),
              child: ListenableBuilder(
                listenable: widget.authController,
                builder: (context, _) {
                  final busy = widget.authController.busy;
                  final waitingKakao =
                      widget.authController.kakaoPendingState != null;

                  return Column(
                    mainAxisSize: MainAxisSize.min,
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      Center(
                        child: Container(
                          padding: const EdgeInsets.all(4),
                          decoration: BoxDecoration(
                            color: AppColors.primarySoft,
                            borderRadius: BorderRadius.circular(22),
                            border: Border.all(
                              color: AppColors.primaryBorder,
                              width: 1,
                            ),
                          ),
                          child: ClipRRect(
                            borderRadius: BorderRadius.circular(18),
                            child: Image.asset(
                              'assets/images/app_icon.png',
                              width: 68,
                              height: 68,
                              fit: BoxFit.cover,
                              errorBuilder: (_, _, _) => Container(
                                width: 68,
                                height: 68,
                                color: AppColors.seedGreen,
                                child: const Icon(
                                  Icons.recycling_rounded,
                                  size: 36,
                                  color: Colors.white,
                                ),
                              ),
                            ),
                          ),
                        ),
                      ),
                      const SizedBox(height: 14),
                      const Text(
                        '우리 동네 분리배출,\nRe:Cycle All과 함께',
                        textAlign: TextAlign.center,
                        style: TextStyle(
                          fontSize: 22,
                          height: 1.28,
                          fontWeight: FontWeight.w800,
                          color: AppColors.textPrimary,
                          letterSpacing: -0.5,
                        ),
                      ),
                      const SizedBox(height: 6),
                      const Text(
                        'AI 분리배출 상담 · 우리 동네 배출일정 · 주변 수거함 안내',
                        textAlign: TextAlign.center,
                        style: TextStyle(
                          fontSize: 13,
                          height: 1.4,
                          color: AppColors.textSecondary,
                        ),
                      ),
                      const SizedBox(height: 16),
                      Container(
                        padding: const EdgeInsets.symmetric(
                          horizontal: 14,
                          vertical: 12,
                        ),
                        decoration: BoxDecoration(
                          color: AppColors.bgSubtle,
                          borderRadius: BorderRadius.circular(14),
                          border: Border.all(color: AppColors.borderGray),
                        ),
                        child: const Column(
                          children: [
                            _FeatureHighlightRow(
                              icon: Icons.camera_alt_outlined,
                              title: '사진·질문으로 바로 분리배출 확인',
                            ),
                            SizedBox(height: 8),
                            _FeatureHighlightRow(
                              icon: Icons.calendar_today_outlined,
                              title: '내 동네 오늘의 배출 일정 한눈에 보기',
                            ),
                            SizedBox(height: 8),
                            _FeatureHighlightRow(
                              icon: Icons.place_outlined,
                              title: '주변 의류·폐건전지·폐의약품 수거함 지도',
                            ),
                          ],
                        ),
                      ),
                      const SizedBox(height: 18),
                      if (waitingKakao)
                        Container(
                          padding: const EdgeInsets.all(14),
                          decoration: BoxDecoration(
                            color: AppColors.statusWarningBg,
                            borderRadius: BorderRadius.circular(14),
                            border: Border.all(
                              color: AppColors.statusWarningBorder,
                            ),
                          ),
                          child: Column(
                            children: [
                              const SizedBox(
                                width: 24,
                                height: 24,
                                child: CircularProgressIndicator(
                                  strokeWidth: 2.5,
                                  color: AppColors.seedGreen,
                                ),
                              ),
                              const SizedBox(height: 10),
                              const Text(
                                '브라우저에서 카카오 로그인을 완료해 주세요...',
                                textAlign: TextAlign.center,
                                style: TextStyle(
                                  fontWeight: FontWeight.w700,
                                  color: AppColors.textPrimary,
                                ),
                              ),
                              const SizedBox(height: 4),
                              TextButton(
                                onPressed:
                                    widget.authController.cancelKakaoLogin,
                                child: const Text('취소'),
                              ),
                            ],
                          ),
                        )
                      else
                        FilledButton.icon(
                          onPressed: busy ? null : _startKakaoLogin,
                          style: FilledButton.styleFrom(
                            backgroundColor: AppColors.kakaoYellow,
                            foregroundColor: AppColors.kakaoText,
                            minimumSize: const Size.fromHeight(46),
                            shape: RoundedRectangleBorder(
                              borderRadius: BorderRadius.circular(12),
                            ),
                          ),
                          icon: const Icon(Icons.chat_bubble, size: 18),
                          label: const Text(
                            '카카오로 시작하기',
                            style: TextStyle(
                              fontSize: 15,
                              fontWeight: FontWeight.w700,
                            ),
                          ),
                        ),
                      const SizedBox(height: 8),
                      OutlinedButton.icon(
                        onPressed: busy ? null : _openEmailAuthSheet,
                        style: OutlinedButton.styleFrom(
                          minimumSize: const Size.fromHeight(44),
                          side: const BorderSide(color: AppColors.borderStrong),
                          shape: RoundedRectangleBorder(
                            borderRadius: BorderRadius.circular(12),
                          ),
                        ),
                        icon: const Icon(Icons.mail_outline_rounded, size: 18),
                        label: const Text(
                          '이메일로 로그인 / 회원가입',
                          style: TextStyle(
                            fontSize: 14,
                            fontWeight: FontWeight.w600,
                          ),
                        ),
                      ),
                      if (_error != null) ...[
                        const SizedBox(height: 8),
                        Container(
                          padding: const EdgeInsets.symmetric(
                            horizontal: 12,
                            vertical: 6,
                          ),
                          decoration: BoxDecoration(
                            color: AppColors.dangerBg,
                            borderRadius: BorderRadius.circular(10),
                          ),
                          child: Text(
                            _error!,
                            textAlign: TextAlign.center,
                            style: const TextStyle(
                              fontSize: 12,
                              color: AppColors.dangerText,
                              fontWeight: FontWeight.w500,
                            ),
                          ),
                        ),
                      ],
                      const SizedBox(height: 8),
                      TextButton.icon(
                        onPressed: busy ? null : widget.onContinueAsGuest,
                        style: TextButton.styleFrom(
                          foregroundColor: AppColors.textSecondary,
                          minimumSize: const Size.fromHeight(38),
                          tapTargetSize: MaterialTapTargetSize.shrinkWrap,
                        ),
                        icon: const Icon(Icons.person_outline_rounded, size: 17),
                        label: const Text(
                          '게스트로 사용하기',
                          style: TextStyle(
                            fontSize: 14,
                            fontWeight: FontWeight.w600,
                          ),
                        ),
                      ),
                      const SizedBox(height: 2),
                      const Text(
                        '로그인하면 내 동네 · 대화 기록 · 커스텀 규칙이 기기 간 동기화됩니다.',
                        textAlign: TextAlign.center,
                        style: TextStyle(
                          fontSize: 11,
                          color: AppColors.textTertiary,
                        ),
                      ),
                    ],
                  );
                },
              ),
            ),
          ),
        ),
      ),
    );
  }
}

class _FeatureHighlightRow extends StatelessWidget {
  const _FeatureHighlightRow({
    required this.icon,
    required this.title,
  });

  final IconData icon;
  final String title;

  @override
  Widget build(BuildContext context) {
    return Row(
      children: [
        Container(
          width: 30,
          height: 30,
          decoration: BoxDecoration(
            color: AppColors.primarySoft,
            borderRadius: BorderRadius.circular(8),
          ),
          child: Icon(icon, size: 16, color: AppColors.seedGreen),
        ),
        const SizedBox(width: 10),
        Expanded(
          child: Text(
            title,
            style: const TextStyle(
              fontSize: 13,
              fontWeight: FontWeight.w600,
              color: AppColors.textPrimary,
            ),
          ),
        ),
      ],
    );
  }
}
