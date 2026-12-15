import 'package:material_ui/material_ui.dart';

import '../../core/app_theme.dart';
import '../../core/auth_controller.dart';
import '../../core/recycle_api_client.dart';
import 'auth_sheet.dart';

/// 앱 첫 진입 시 로그인(카카오 / 이메일) 또는 게스트 이용을 선택하는 시작 화면.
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
      backgroundColor: AppColors.surfaceMint,
      body: SafeArea(
        child: Center(
          child: SingleChildScrollView(
            padding: const EdgeInsets.symmetric(horizontal: 24, vertical: 20),
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 420),
              child: ListenableBuilder(
                listenable: widget.authController,
                builder: (context, _) {
                  final busy = widget.authController.busy;
                  final waitingKakao = widget.authController.kakaoPendingState != null;

                  return Card(
                    elevation: 1,
                    color: Colors.white,
                    shape: RoundedRectangleBorder(
                      borderRadius: BorderRadius.circular(24),
                      side: const BorderSide(color: AppColors.borderGray),
                    ),
                    child: Padding(
                      padding: const EdgeInsets.fromLTRB(24, 32, 24, 24),
                      child: Column(
                        mainAxisSize: MainAxisSize.min,
                        crossAxisAlignment: CrossAxisAlignment.stretch,
                        children: [
                          Center(
                            child: ClipRRect(
                              borderRadius: BorderRadius.circular(22),
                              child: Image.asset(
                                'assets/images/app_icon.png',
                                width: 88,
                                height: 88,
                                fit: BoxFit.cover,
                                errorBuilder: (_, _, _) => Container(
                                  width: 88,
                                  height: 88,
                                  color: AppColors.seedGreen,
                                  child: const Icon(
                                    Icons.recycling,
                                    size: 46,
                                    color: Colors.white,
                                  ),
                                ),
                              ),
                            ),
                          ),
                          const SizedBox(height: 18),
                          const Text(
                            'Re:Cycle All',
                            textAlign: TextAlign.center,
                            style: TextStyle(
                              fontSize: 24,
                              fontWeight: FontWeight.w800,
                              color: AppColors.deepForest,
                            ),
                          ),
                          const SizedBox(height: 6),
                          const Text(
                            'AI 분리배출 상담 · 우리 동네 배출일정 · 주변 수거함 안내',
                            textAlign: TextAlign.center,
                            style: TextStyle(fontSize: 13, color: Colors.black54),
                          ),
                          const SizedBox(height: 28),
                          if (waitingKakao)
                            Card(
                              color: const Color(0xFFFFFBEB),
                              child: Padding(
                                padding: const EdgeInsets.all(14),
                                child: Column(
                                  children: [
                                    const CircularProgressIndicator(),
                                    const SizedBox(height: 10),
                                    const Text(
                                      '브라우저에서 카카오 로그인을 완료해 주세요...',
                                      textAlign: TextAlign.center,
                                      style: TextStyle(fontWeight: FontWeight.w600),
                                    ),
                                    const SizedBox(height: 8),
                                    TextButton(
                                      onPressed: widget.authController.cancelKakaoLogin,
                                      child: const Text('취소'),
                                    ),
                                  ],
                                ),
                              ),
                            )
                          else
                            FilledButton.icon(
                              onPressed: busy ? null : _startKakaoLogin,
                              style: FilledButton.styleFrom(
                                backgroundColor: const Color(0xFFFEE500),
                                foregroundColor: const Color(0xFF191919),
                                padding: const EdgeInsets.symmetric(vertical: 14),
                                shape: RoundedRectangleBorder(
                                  borderRadius: BorderRadius.circular(14),
                                ),
                              ),
                              icon: const Icon(Icons.chat_bubble, size: 18),
                              label: const Text(
                                '카카오로 시작하기',
                                style: TextStyle(fontSize: 15, fontWeight: FontWeight.w700),
                              ),
                            ),
                          const SizedBox(height: 10),
                          OutlinedButton.icon(
                            onPressed: busy ? null : _openEmailAuthSheet,
                            style: OutlinedButton.styleFrom(
                              padding: const EdgeInsets.symmetric(vertical: 13),
                              shape: RoundedRectangleBorder(
                                borderRadius: BorderRadius.circular(14),
                              ),
                            ),
                            icon: const Icon(Icons.mail_outline, size: 18),
                            label: const Text(
                              '이메일로 로그인 / 회원가입',
                              style: TextStyle(fontSize: 14, fontWeight: FontWeight.w600),
                            ),
                          ),
                          if (_error != null) ...[
                            const SizedBox(height: 10),
                            Text(
                              _error!,
                              textAlign: TextAlign.center,
                              style: TextStyle(fontSize: 12, color: Colors.red.shade700),
                            ),
                          ],
                          const SizedBox(height: 18),
                          const Divider(),
                          const SizedBox(height: 6),
                          TextButton.icon(
                            onPressed: busy ? null : widget.onContinueAsGuest,
                            icon: const Icon(Icons.person_outline, size: 18),
                            label: const Text(
                              '게스트로 사용하기',
                              style: TextStyle(fontSize: 14, fontWeight: FontWeight.w600),
                            ),
                          ),
                          const Text(
                            '로그인하면 내 동네 · 대화 기록 · 커스텀 규칙이 기기 간 동기화됩니다.',
                            textAlign: TextAlign.center,
                            style: TextStyle(fontSize: 11, color: Colors.black45),
                          ),
                        ],
                      ),
                    ),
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
