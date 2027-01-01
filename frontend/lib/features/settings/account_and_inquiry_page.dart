import 'package:material_ui/material_ui.dart';

import '../../core/app_theme.dart';
import '../../core/auth_controller.dart';
import '../../core/recycle_api_client.dart';
import '../../shared/skeleton_box.dart';

/// 설정 > 고객문의 (회원 전용 문의 접수 및 내 문의 답변 확인).
class CustomerInquiryPage extends StatefulWidget {
  const CustomerInquiryPage({
    super.key,
    required this.apiClient,
    required this.authController,
    this.onTapLogin,
  });

  final RecycleApiClient apiClient;
  final AuthController authController;
  final VoidCallback? onTapLogin;

  @override
  State<CustomerInquiryPage> createState() => _CustomerInquiryPageState();
}

class _CustomerInquiryPageState extends State<CustomerInquiryPage> {
  final TextEditingController _titleCtrl = TextEditingController();
  final TextEditingController _contentCtrl = TextEditingController();

  String _category = 'bug';
  bool _submitting = false;
  bool _loadingHistory = false;
  List<CustomerInquiry> _myInquiries = const [];

  static const _categories = <String, String>{
    'bug': '버그 신고',
    'feature': '기능 제안',
    'space': '공간·규칙 문의',
    'account': '계정 문의',
    'other': '기타 문의',
  };

  @override
  void initState() {
    super.initState();
    widget.authController.addListener(_onAuthChanged);
    if (widget.authController.isLoggedIn) {
      _loadMyInquiries();
    }
  }

  @override
  void dispose() {
    widget.authController.removeListener(_onAuthChanged);
    _titleCtrl.dispose();
    _contentCtrl.dispose();
    super.dispose();
  }

  void _onAuthChanged() {
    if (!mounted) return;
    if (widget.authController.isLoggedIn) {
      _loadMyInquiries();
    } else {
      setState(() => _myInquiries = const []);
    }
  }

  Future<void> _loadMyInquiries() async {
    setState(() => _loadingHistory = true);
    try {
      final res = await widget.apiClient.fetchMyInquiries();
      if (!mounted) return;
      setState(() {
        _myInquiries = res.items;
        _loadingHistory = false;
      });
    } catch (_) {
      if (mounted) setState(() => _loadingHistory = false);
    }
  }

  Future<void> _submit() async {
    if (!widget.authController.isLoggedIn) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('로그인 후 고객문의를 이용할 수 있어요.')),
      );
      return;
    }
    final title = _titleCtrl.text.trim();
    final content = _contentCtrl.text.trim();
    if (title.length < 2 || content.length < 5) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('제목(2자 이상)과 문의 내용(5자 이상)을 입력해 주세요.')),
      );
      return;
    }
    setState(() => _submitting = true);
    try {
      await widget.apiClient.submitInquiry(
        category: _category,
        title: title,
        content: content,
        appVersion: '1.1.0',
      );
      if (!mounted) return;
      _titleCtrl.clear();
      _contentCtrl.clear();
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('문의가 개발팀에 정상 접수되었어요! 답변 시 알림으로 안내해 드려요.')),
      );
      await _loadMyInquiries();
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('문의 접수 실패: $e')),
      );
    } finally {
      if (mounted) setState(() => _submitting = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: widget.authController,
      builder: (context, _) {
        final isLoggedIn = widget.authController.isLoggedIn;
        return Scaffold(
          backgroundColor: AppColors.bgCanvas,
          appBar: AppBar(
            title: const Text(
              '고객문의 · 개발자 피드백',
              style: TextStyle(fontSize: 17, fontWeight: FontWeight.w800),
            ),
            backgroundColor: AppColors.bgCanvas,
            surfaceTintColor: Colors.transparent,
            bottom: const PreferredSize(
              preferredSize: Size.fromHeight(1),
              child: Divider(height: 1, color: AppColors.borderGray),
            ),
          ),
          body: !isLoggedIn
              ? Center(
                  child: Padding(
                    padding: const EdgeInsets.all(24),
                    child: Container(
                      padding: const EdgeInsets.all(22),
                      decoration: BoxDecoration(
                        color: AppColors.bgSubtle,
                        borderRadius: BorderRadius.circular(18),
                        border: Border.all(color: AppColors.borderGray),
                      ),
                      child: Column(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          Container(
                            width: 54,
                            height: 54,
                            decoration: BoxDecoration(
                              color: AppColors.primarySoft,
                              borderRadius: BorderRadius.circular(16),
                            ),
                            child: const Icon(
                              Icons.lock_outline_rounded,
                              size: 28,
                              color: AppColors.seedGreen,
                            ),
                          ),
                          const SizedBox(height: 14),
                          const Text(
                            '로그인 후 고객문의를 이용할 수 있어요',
                            textAlign: TextAlign.center,
                            style: TextStyle(
                              fontSize: 16,
                              fontWeight: FontWeight.w800,
                              color: AppColors.textPrimary,
                            ),
                          ),
                          const SizedBox(height: 8),
                          const Text(
                            '답변이 등록되면 앱 알림과 내 문의 내역에서 바로 확인하실 수 있도록 회원 전용으로 운영하고 있어요.',
                            textAlign: TextAlign.center,
                            style: TextStyle(
                              fontSize: 13,
                              height: 1.45,
                              color: AppColors.textSecondary,
                            ),
                          ),
                          if (widget.onTapLogin != null) ...[
                            const SizedBox(height: 18),
                            SizedBox(
                              width: double.infinity,
                              child: FilledButton(
                                onPressed: widget.onTapLogin,
                                style: FilledButton.styleFrom(
                                  padding: const EdgeInsets.symmetric(
                                    vertical: 13,
                                  ),
                                ),
                                child: const Text(
                                  '로그인 / 회원가입하기',
                                  style: TextStyle(fontWeight: FontWeight.w800),
                                ),
                              ),
                            ),
                          ],
                        ],
                      ),
                    ),
                  ),
                )
              : ListView(
                  padding: const EdgeInsets.fromLTRB(16, 16, 16, 32),
                  children: [
                    Container(
                      padding: const EdgeInsets.all(15),
                      decoration: BoxDecoration(
                        color: AppColors.bgSubtle,
                        borderRadius: BorderRadius.circular(14),
                        border: Border.all(color: AppColors.borderGray),
                      ),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.stretch,
                        children: [
                          const Text(
                            '문의 유형',
                            style: TextStyle(
                              fontSize: 12.5,
                              fontWeight: FontWeight.w700,
                              color: AppColors.textSecondary,
                            ),
                          ),
                          const SizedBox(height: 8),
                          Wrap(
                            spacing: 8,
                            runSpacing: 6,
                            children: _categories.entries.map((e) {
                              return ChoiceChip(
                                label: Text(e.value),
                                selected: _category == e.key,
                                selectedColor: AppColors.primarySoft,
                                onSelected: (_) =>
                                    setState(() => _category = e.key),
                              );
                            }).toList(),
                          ),
                          const SizedBox(height: 12),
                          TextField(
                            controller: _titleCtrl,
                            decoration: const InputDecoration(
                              labelText: '제목 *',
                              hintText: '예: 강남구 배출 일정이 업데이트되지 않아요',
                            ),
                          ),
                          const SizedBox(height: 10),
                          TextField(
                            controller: _contentCtrl,
                            minLines: 4,
                            maxLines: 8,
                            decoration: const InputDecoration(
                              labelText: '문의 내용 *',
                              hintText: '불편한 점이나 개선 아이디어를 자세히 적어 주세요.',
                            ),
                          ),
                          const SizedBox(height: 14),
                          FilledButton(
                            onPressed: _submitting ? null : _submit,
                            style: FilledButton.styleFrom(
                              padding: const EdgeInsets.symmetric(vertical: 13),
                            ),
                            child: Text(
                              _submitting ? '전송 중...' : '문의 보내기',
                              style: const TextStyle(
                                fontWeight: FontWeight.w800,
                              ),
                            ),
                          ),
                        ],
                      ),
                    ),
                    const SizedBox(height: 22),
                    Row(
                      children: [
                        const Text(
                          '내가 보낸 문의 내역',
                          style: TextStyle(
                            fontSize: 14.5,
                            fontWeight: FontWeight.w800,
                            color: AppColors.textPrimary,
                          ),
                        ),
                        const Spacer(),
                        IconButton(
                          onPressed: _loadMyInquiries,
                          icon: const Icon(Icons.refresh_rounded, size: 18),
                        ),
                      ],
                    ),
                    const SizedBox(height: 6),
                    if (_loadingHistory)
                      const SkeletonCard(height: 90)
                    else if (_myInquiries.isEmpty)
                      const Padding(
                        padding: EdgeInsets.symmetric(vertical: 14),
                        child: Text(
                          '접수한 문의 내역이 아직 없어요.',
                          style: TextStyle(
                            fontSize: 13,
                            color: AppColors.textTertiary,
                          ),
                        ),
                      )
                    else
                      for (final item in _myInquiries) ...[
                        Container(
                          padding: const EdgeInsets.all(14),
                          margin: const EdgeInsets.only(bottom: 10),
                          decoration: BoxDecoration(
                            color: AppColors.bgCanvas,
                            borderRadius: BorderRadius.circular(14),
                            border: Border.all(color: AppColors.borderGray),
                          ),
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Row(
                                children: [
                                  Container(
                                    padding: const EdgeInsets.symmetric(
                                      horizontal: 8,
                                      vertical: 3,
                                    ),
                                    decoration: BoxDecoration(
                                      color: item.status == 'resolved'
                                          ? AppColors.primarySoft
                                          : AppColors.bgInput,
                                      borderRadius: BorderRadius.circular(8),
                                    ),
                                    child: Text(
                                      item.statusLabel,
                                      style: TextStyle(
                                        fontSize: 11,
                                        fontWeight: FontWeight.w700,
                                        color: item.status == 'resolved'
                                            ? AppColors.deepForest
                                            : AppColors.textSecondary,
                                      ),
                                    ),
                                  ),
                                  const SizedBox(width: 6),
                                  Text(
                                    item.categoryLabel,
                                    style: const TextStyle(
                                      fontSize: 11.5,
                                      color: AppColors.textTertiary,
                                    ),
                                  ),
                                ],
                              ),
                              const SizedBox(height: 6),
                              Text(
                                item.title,
                                style: const TextStyle(
                                  fontSize: 14.5,
                                  fontWeight: FontWeight.w800,
                                  color: AppColors.textPrimary,
                                ),
                              ),
                              const SizedBox(height: 4),
                              Text(
                                item.content,
                                style: const TextStyle(
                                  fontSize: 13,
                                  height: 1.4,
                                  color: AppColors.textSecondary,
                                ),
                              ),
                              if (item.adminReply != null &&
                                  item.adminReply!.trim().isNotEmpty) ...[
                                const SizedBox(height: 10),
                                Container(
                                  width: double.infinity,
                                  padding: const EdgeInsets.all(11),
                                  decoration: BoxDecoration(
                                    color: AppColors.primarySoft,
                                    borderRadius: BorderRadius.circular(10),
                                  ),
                                  child: Column(
                                    crossAxisAlignment:
                                        CrossAxisAlignment.start,
                                    children: [
                                      const Text(
                                        '개발팀 답변',
                                        style: TextStyle(
                                          fontSize: 11.5,
                                          fontWeight: FontWeight.w800,
                                          color: AppColors.deepForest,
                                        ),
                                      ),
                                      const SizedBox(height: 4),
                                      Text(
                                        item.adminReply!,
                                        style: const TextStyle(
                                          fontSize: 13,
                                          height: 1.4,
                                          color: AppColors.textPrimary,
                                        ),
                                      ),
                                    ],
                                  ),
                                ),
                              ],
                            ],
                          ),
                        ),
                      ],
                  ],
                ),
        );
      },
    );
  }
}
