import 'package:material_ui/material_ui.dart';

import '../../core/app_theme.dart';
import '../../core/auth_controller.dart';
import '../../core/recycle_api_client.dart';

Future<void> showAuthSheet(
  BuildContext context, {
  required AuthController authController,
  required RegionSelection currentRegion,
  String? currentSessionId,
  ValueChanged<RegionSelection>? onApplyRegion,
  VoidCallback? onLoggedOut,
}) async {
  await showModalBottomSheet<void>(
    context: context,
    isScrollControlled: true,
    showDragHandle: true,
    backgroundColor: AppColors.bgCanvas,
    builder: (ctx) => _AuthSheetContent(
      authController: authController,
      currentRegion: currentRegion,
      currentSessionId: currentSessionId,
      onApplyRegion: onApplyRegion,
      onLoggedOut: onLoggedOut,
    ),
  );
}

class _AuthSheetContent extends StatefulWidget {
  const _AuthSheetContent({
    required this.authController,
    required this.currentRegion,
    this.currentSessionId,
    this.onApplyRegion,
    this.onLoggedOut,
  });

  final AuthController authController;
  final RegionSelection currentRegion;
  final String? currentSessionId;
  final ValueChanged<RegionSelection>? onApplyRegion;
  final VoidCallback? onLoggedOut;

  @override
  State<_AuthSheetContent> createState() => _AuthSheetContentState();
}

class _AuthSheetContentState extends State<_AuthSheetContent> {
  final TextEditingController _emailController = TextEditingController();
  final TextEditingController _passwordController = TextEditingController();
  final TextEditingController _nicknameController = TextEditingController();

  bool _isRegisterMode = false;
  String? _error;

  @override
  void dispose() {
    _emailController.dispose();
    _passwordController.dispose();
    _nicknameController.dispose();
    super.dispose();
  }

  void _syncRegionAfterLogin(AuthUser loggedInUser) {
    if (loggedInUser.hasSavedRegion) {
      widget.onApplyRegion?.call(loggedInUser.toRegionSelection());
    } else if (widget.currentRegion.district.isNotEmpty) {
      widget.authController.syncRegion(widget.currentRegion);
    }
  }

  Future<void> _submitLocalAuth() async {
    final email = _emailController.text.trim();
    final password = _passwordController.text;
    final nickname = _nicknameController.text.trim();
    if (email.isEmpty || password.isEmpty) {
      setState(() => _error = '이메일과 비밀번호를 입력해 주세요.');
      return;
    }

    setState(() => _error = null);
    try {
      final user = _isRegisterMode
          ? await widget.authController.register(
              email: email,
              password: password,
              nickname: nickname,
              guestSessionId: widget.currentSessionId,
            )
          : await widget.authController.login(
              email: email,
              password: password,
              guestSessionId: widget.currentSessionId,
            );
      if (!mounted) return;
      _syncRegionAfterLogin(user);
      Navigator.of(context).pop();
    } catch (e) {
      if (!mounted) return;
      setState(() => _error = e.toString().replaceFirst('Exception: ', ''));
    }
  }

  Future<void> _startKakao() async {
    setState(() => _error = null);
    try {
      final user = await widget.authController.loginWithKakao(
        guestSessionId: widget.currentSessionId,
      );
      if (!mounted || user == null) return;
      _syncRegionAfterLogin(user);
      Navigator.of(context).pop();
    } catch (e) {
      if (!mounted) return;
      setState(() => _error = e.toString().replaceFirst('Exception: ', ''));
    }
  }

  Future<void> _linkKakao() async {
    setState(() => _error = null);
    try {
      final linked = await widget.authController.linkKakaoAccount();
      if (!mounted || linked == null) return;
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text('카카오 계정이 연동되었습니다! 이제 카카오로도 로그인할 수 있습니다.'),
        ),
      );
    } catch (e) {
      if (!mounted) return;
      setState(() => _error = e.toString().replaceFirst('Exception: ', ''));
    }
  }

  Future<void> _unlinkKakao() async {
    setState(() => _error = null);
    try {
      await widget.authController.unlinkKakaoAccount();
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('카카오 계정 연동이 해제되었습니다.')),
      );
    } catch (e) {
      if (!mounted) return;
      setState(() => _error = e.toString().replaceFirst('Exception: ', ''));
    }
  }

  Future<void> _openNicknameDialog(AuthUser user) async {
    final ctrl = TextEditingController(text: user.nickname);
    String? dialogError;
    final saved = await showDialog<bool>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setDlgState) => AlertDialog(
          title: const Text(
            '닉네임 변경',
            style: TextStyle(fontSize: 17, fontWeight: FontWeight.w800),
          ),
          content: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              TextField(
                controller: ctrl,
                autofocus: true,
                maxLength: 20,
                decoration: const InputDecoration(
                  labelText: '새 닉네임 (2~20자)',
                  hintText: '예: 분리수거마스터',
                ),
              ),
              if (dialogError != null) ...[
                const SizedBox(height: 6),
                Text(
                  dialogError!,
                  style: const TextStyle(
                    fontSize: 12,
                    color: AppColors.dangerText,
                  ),
                ),
              ],
            ],
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.of(ctx).pop(false),
              child: const Text('취소'),
            ),
            FilledButton(
              onPressed: () async {
                final next = ctrl.text.trim();
                if (next.length < 2 || next.length > 20) {
                  setDlgState(() => dialogError = '닉네임은 2~20자 사이로 입력해 주세요.');
                  return;
                }
                try {
                  await widget.authController.updateNickname(next);
                  if (ctx.mounted) Navigator.of(ctx).pop(true);
                } catch (e) {
                  setDlgState(
                    () => dialogError = e.toString().replaceFirst('Exception: ', ''),
                  );
                }
              },
              child: const Text('변경'),
            ),
          ],
        ),
      ),
    );
    ctrl.dispose();
    if (saved == true && mounted) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('닉네임이 변경되었습니다.')),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: widget.authController,
      builder: (context, _) {
        final user = widget.authController.user;
        final busy = widget.authController.busy;
        final waitingKakao = widget.authController.kakaoPendingState != null;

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
              children: user != null
                  ? _buildLoggedInView(user, busy, waitingKakao)
                  : _buildGuestAuthView(busy, waitingKakao),
            ),
          ),
        );
      },
    );
  }

  List<Widget> _buildLoggedInView(AuthUser user, bool busy, bool waitingKakao) {
    final regionLabel = user.hasSavedRegion
        ? '${user.province} ${user.district} ${user.neighborhood ?? ''}'.trim()
        : '미설정';
    final rulesCount = user.customRules.length;

    return [
      Text(
        user.kakaoLinked ? '카카오 연동 계정' : '내 계정',
        style: const TextStyle(
          fontSize: 19,
          fontWeight: FontWeight.w800,
          color: AppColors.textPrimary,
          letterSpacing: -0.3,
        ),
      ),
      const SizedBox(height: 14),
      Container(
        padding: const EdgeInsets.all(16),
        decoration: BoxDecoration(
          color: AppColors.bgSubtle,
          borderRadius: BorderRadius.circular(14),
          border: Border.all(color: AppColors.borderGray),
        ),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Container(
                  width: 42,
                  height: 42,
                  decoration: BoxDecoration(
                    color: AppColors.primarySoft,
                    borderRadius: BorderRadius.circular(14),
                  ),
                  child: const Icon(
                    Icons.person_rounded,
                    color: AppColors.seedGreen,
                    size: 24,
                  ),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        user.nickname.isNotEmpty
                            ? user.nickname
                            : '사용자 #${user.id}',
                        style: const TextStyle(
                          fontSize: 16,
                          fontWeight: FontWeight.w800,
                          color: AppColors.textPrimary,
                        ),
                      ),
                      if (user.email != null && user.email!.isNotEmpty)
                        Text(
                          user.email!,
                          style: const TextStyle(
                            fontSize: 12.5,
                            color: AppColors.textTertiary,
                          ),
                        ),
                    ],
                  ),
                ),
                TextButton.icon(
                  onPressed: busy ? null : () => _openNicknameDialog(user),
                  style: TextButton.styleFrom(
                    visualDensity: VisualDensity.compact,
                    foregroundColor: AppColors.seedGreen,
                  ),
                  icon: const Icon(Icons.edit_outlined, size: 15),
                  label: const Text(
                    '닉네임 변경',
                    style: TextStyle(fontSize: 12, fontWeight: FontWeight.w700),
                  ),
                ),
              ],
            ),
            const Padding(
              padding: EdgeInsets.symmetric(vertical: 12),
              child: Divider(height: 1),
            ),
            Text(
              '저장된 동네: $regionLabel',
              style: const TextStyle(
                fontSize: 13.5,
                color: AppColors.textPrimary,
              ),
            ),
            const SizedBox(height: 6),
            Text(
              '공간 커스텀 규칙: ${user.customSpaceName ?? '미설정'} ($rulesCount개)',
              style: const TextStyle(
                fontSize: 13.5,
                color: AppColors.textPrimary,
              ),
            ),
            const SizedBox(height: 6),
            Text(
              user.kakaoLinked
                  ? '카카오 로그인: 연동됨'
                  : '카카오 로그인: 미연동 (연동 시 카카오로도 로그인 가능)',
              style: TextStyle(
                fontSize: 13,
                color: user.kakaoLinked
                    ? AppColors.seedGreen
                    : AppColors.textSecondary,
                fontWeight: FontWeight.w600,
              ),
            ),
          ],
        ),
      ),
      const SizedBox(height: 14),
      if (waitingKakao)
        Container(
          padding: const EdgeInsets.all(16),
          decoration: BoxDecoration(
            color: AppColors.statusWarningBg,
            borderRadius: BorderRadius.circular(14),
            border: Border.all(color: AppColors.statusWarningBorder),
          ),
          child: Column(
            children: [
              const CircularProgressIndicator(color: AppColors.seedGreen),
              const SizedBox(height: 10),
              const Text(
                '브라우저에서 카카오 계정 연동을 완료해 주세요...',
                style: TextStyle(fontWeight: FontWeight.w600),
              ),
              const SizedBox(height: 8),
              TextButton(
                onPressed: widget.authController.cancelKakaoLogin,
                child: const Text('취소'),
              ),
            ],
          ),
        )
      else if (!user.kakaoLinked)
        FilledButton.icon(
          onPressed: busy ? null : _linkKakao,
          style: FilledButton.styleFrom(
            backgroundColor: AppColors.kakaoYellow,
            foregroundColor: AppColors.kakaoText,
            minimumSize: const Size.fromHeight(48),
          ),
          icon: const Icon(Icons.link, size: 18),
          label: const Text(
            '카카오 계정 연동하기',
            style: TextStyle(fontWeight: FontWeight.w700),
          ),
        )
      else if (user.hasPassword)
        OutlinedButton.icon(
          onPressed: busy ? null : _unlinkKakao,
          icon: const Icon(Icons.link_off, size: 18),
          label: const Text('카카오 연동 해제'),
        ),
      if (_error != null) ...[
        const SizedBox(height: 10),
        Text(
          _error!,
          style: const TextStyle(fontSize: 12.5, color: AppColors.dangerText),
        ),
      ],
      const SizedBox(height: 10),
      if (widget.currentRegion.district.isNotEmpty)
        OutlinedButton.icon(
          onPressed: busy
              ? null
              : () async {
                  await widget.authController.syncRegion(widget.currentRegion);
                  if (!mounted) return;
                  ScaffoldMessenger.of(context).showSnackBar(
                    const SnackBar(content: Text('현재 선택된 동네를 계정에 저장했습니다.')),
                  );
                },
          icon: const Icon(Icons.sync_rounded, size: 18),
          label: const Text('현재 동네 설정을 내 계정에 저장'),
        ),
      const SizedBox(height: 10),
      FilledButton.tonal(
        onPressed: () async {
          await widget.authController.logout();
          if (!mounted) return;
          Navigator.of(context).pop();
          widget.onLoggedOut?.call();
        },
        style: FilledButton.styleFrom(
          backgroundColor: AppColors.bgInput,
          foregroundColor: AppColors.textSecondary,
        ),
        child: const Text('로그아웃'),
      ),
    ];
  }

  List<Widget> _buildGuestAuthView(bool busy, bool waitingKakao) {
    return [
      Text(
        _isRegisterMode ? '이메일 회원가입' : '로그인 · 계정 연동',
        style: const TextStyle(
          fontSize: 19,
          fontWeight: FontWeight.w800,
          color: AppColors.textPrimary,
          letterSpacing: -0.3,
        ),
      ),
      const SizedBox(height: 6),
      const Text(
        '로그인하면 내 동네 · 대화 기록 · 아파트 커스텀 규칙이 웹과 휴대폰에서 동기화됩니다.',
        style: TextStyle(fontSize: 13, color: AppColors.textSecondary),
      ),
      const SizedBox(height: 16),
      if (waitingKakao) ...[
        Container(
          padding: const EdgeInsets.all(16),
          decoration: BoxDecoration(
            color: AppColors.statusWarningBg,
            borderRadius: BorderRadius.circular(14),
            border: Border.all(color: AppColors.statusWarningBorder),
          ),
          child: Column(
            children: [
              const CircularProgressIndicator(color: AppColors.seedGreen),
              const SizedBox(height: 10),
              const Text(
                '브라우저에서 카카오 로그인을 완료해 주세요...',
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
      ] else
        FilledButton.icon(
          onPressed: busy ? null : _startKakao,
          style: FilledButton.styleFrom(
            backgroundColor: AppColors.kakaoYellow,
            foregroundColor: AppColors.kakaoText,
            minimumSize: const Size.fromHeight(50),
          ),
          icon: const Icon(Icons.chat_bubble, size: 18),
          label: const Text(
            '카카오 로그인',
            style: TextStyle(fontWeight: FontWeight.w700),
          ),
        ),
      const SizedBox(height: 16),
      const Row(
        children: [
          Expanded(child: Divider()),
          Padding(
            padding: EdgeInsets.symmetric(horizontal: 10),
            child: Text(
              '또는 이메일로 계속하기',
              style: TextStyle(fontSize: 12, color: AppColors.textTertiary),
            ),
          ),
          Expanded(child: Divider()),
        ],
      ),
      const SizedBox(height: 14),
      if (_isRegisterMode) ...[
        TextField(
          controller: _nicknameController,
          enabled: !busy,
          decoration: const InputDecoration(
            isDense: true,
            labelText: '닉네임 (선택)',
          ),
        ),
        const SizedBox(height: 10),
      ],
      TextField(
        controller: _emailController,
        enabled: !busy,
        keyboardType: TextInputType.emailAddress,
        decoration: const InputDecoration(
          isDense: true,
          labelText: '이메일',
        ),
      ),
      const SizedBox(height: 10),
      TextField(
        controller: _passwordController,
        enabled: !busy,
        obscureText: true,
        onSubmitted: (_) => _submitLocalAuth(),
        decoration: InputDecoration(
          isDense: true,
          labelText: _isRegisterMode ? '비밀번호 (6자 이상)' : '비밀번호',
        ),
      ),
      if (_error != null) ...[
        const SizedBox(height: 10),
        Text(
          _error!,
          style: const TextStyle(fontSize: 12.5, color: AppColors.dangerText),
        ),
      ],
      const SizedBox(height: 14),
      FilledButton(
        onPressed: busy ? null : _submitLocalAuth,
        child: Text(_isRegisterMode ? '회원가입 완료' : '이메일로 로그인'),
      ),
      const SizedBox(height: 8),
      TextButton(
        onPressed: busy
            ? null
            : () => setState(() {
                  _isRegisterMode = !_isRegisterMode;
                  _error = null;
                }),
        child: Text(
          _isRegisterMode ? '이미 계정이 있나요? 로그인하기' : '계정이 없나요? 이메일로 회원가입',
        ),
      ),
      const Center(
        child: Text(
          '게스트 모드로도 로그인 없이 바로 이용할 수 있습니다.',
          style: TextStyle(fontSize: 11.5, color: AppColors.textTertiary),
        ),
      ),
    ];
  }
}
