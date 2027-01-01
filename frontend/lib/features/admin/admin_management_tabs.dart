import 'package:material_ui/material_ui.dart';

import '../../core/app_theme.dart';
import '../../core/recycle_api_client.dart';
import '../../shared/skeleton_box.dart';

/// 운영자 앱 탭 2: 공유 공간 공식 인증 승인·반려 관리.
class AdminSpaceVerificationsTab extends StatefulWidget {
  const AdminSpaceVerificationsTab({super.key, required this.apiClient});

  final RecycleApiClient apiClient;

  @override
  State<AdminSpaceVerificationsTab> createState() =>
      _AdminSpaceVerificationsTabState();
}

class _AdminSpaceVerificationsTabState
    extends State<AdminSpaceVerificationsTab> {
  AdminVerificationListResult? _result;
  String _statusFilter = 'pending';
  bool _loading = true;
  String? _error;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final res = await widget.apiClient.adminListSpaceVerifications(
        status: _statusFilter == 'all' ? null : _statusFilter,
      );
      if (!mounted) return;
      setState(() {
        _result = res;
        _loading = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _error = '인증 목록 조회 실패: $e';
        _loading = false;
      });
    }
  }

  Future<void> _review(SharedSpace space, {required bool approve}) async {
    String? reason;
    if (!approve) {
      final ctrl = TextEditingController();
      reason = await showDialog<String>(
        context: context,
        builder: (ctx) => AlertDialog(
          title: const Text('인증 반려 사유'),
          content: TextField(
            controller: ctrl,
            decoration: const InputDecoration(hintText: '반려 사유를 입력해 주세요.'),
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.of(ctx).pop(),
              child: const Text('취소'),
            ),
            FilledButton(
              onPressed: () => Navigator.of(ctx).pop(ctrl.text.trim()),
              child: const Text('반려'),
            ),
          ],
        ),
      );
      ctrl.dispose();
      if (reason == null) return;
    }

    try {
      await widget.apiClient.adminReviewSpaceVerification(
        space.id,
        approve: approve,
        rejectionReason: reason,
      );
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text(
            approve
                ? '\'${space.name}\' 공식 인증이 승인되었어요.'
                : '\'${space.name}\' 인증 요청이 반려되었어요.',
          ),
        ),
      );
      await _load();
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('심사 처리 실패: $e')),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    final items = _result?.items ?? const <SharedSpace>[];
    return Column(
      children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 12, 16, 8),
          child: Row(
            children: [
              Wrap(
                spacing: 8,
                children: [
                  ChoiceChip(
                    label: Text('심사 대기 (${_result?.pendingCount ?? 0})'),
                    selected: _statusFilter == 'pending',
                    selectedColor: AppColors.primarySoft,
                    onSelected: (_) {
                      setState(() => _statusFilter = 'pending');
                      _load();
                    },
                  ),
                  ChoiceChip(
                    label: Text('인증 완료 (${_result?.verifiedCount ?? 0})'),
                    selected: _statusFilter == 'verified',
                    selectedColor: AppColors.primarySoft,
                    onSelected: (_) {
                      setState(() => _statusFilter = 'verified');
                      _load();
                    },
                  ),
                  ChoiceChip(
                    label: const Text('전체'),
                    selected: _statusFilter == 'all',
                    selectedColor: AppColors.primarySoft,
                    onSelected: (_) {
                      setState(() => _statusFilter = 'all');
                      _load();
                    },
                  ),
                ],
              ),
              const Spacer(),
              IconButton(
                onPressed: _load,
                icon: const Icon(Icons.refresh_rounded, size: 20),
              ),
            ],
          ),
        ),
        const Divider(height: 1, color: AppColors.borderGray),
        Expanded(
          child: _loading
              ? ListView(
                  padding: const EdgeInsets.all(16),
                  children: const [SkeletonCard(height: 110)],
                )
              : _error != null
                  ? Center(
                      child: Padding(
                        padding: const EdgeInsets.all(20),
                        child: Text(
                          _error!,
                          textAlign: TextAlign.center,
                          style: const TextStyle(color: AppColors.dangerText),
                        ),
                      ),
                    )
                  : items.isEmpty
                      ? const Center(
                          child: Text(
                            '해당 상태의 공간 인증 요청이 없습니다.',
                            style: TextStyle(color: AppColors.textSecondary),
                          ),
                        )
                      : ListView.separated(
                          padding: const EdgeInsets.all(16),
                          itemCount: items.length,
                          separatorBuilder: (_, _) =>
                              const SizedBox(height: 10),
                          itemBuilder: (_, idx) {
                            final s = items[idx];
                            return Container(
                              padding: const EdgeInsets.all(14),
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
                                      Expanded(
                                        child: Text(
                                          s.name,
                                          style: const TextStyle(
                                            fontSize: 15,
                                            fontWeight: FontWeight.w800,
                                          ),
                                        ),
                                      ),
                                      Text(
                                        s.statusLabel,
                                        style: TextStyle(
                                          fontSize: 12,
                                          fontWeight: FontWeight.w700,
                                          color: s.isVerified
                                              ? AppColors.seedGreen
                                              : AppColors.statusWarning,
                                        ),
                                      ),
                                    ],
                                  ),
                                  const SizedBox(height: 4),
                                  Text(
                                    '${s.regionSummary} · ${s.address}',
                                    style: const TextStyle(
                                      fontSize: 12.5,
                                      color: AppColors.textSecondary,
                                    ),
                                  ),
                                  if ((s.evidenceNote ?? '').isNotEmpty) ...[
                                    const SizedBox(height: 8),
                                    Container(
                                      width: double.infinity,
                                      padding: const EdgeInsets.all(10),
                                      decoration: BoxDecoration(
                                        color: AppColors.bgSubtle,
                                        borderRadius: BorderRadius.circular(10),
                                      ),
                                      child: Text(
                                        '증빙 메모: ${s.evidenceNote}',
                                        style: const TextStyle(fontSize: 12.5),
                                      ),
                                    ),
                                  ],
                                  if (s.isPending) ...[
                                    const SizedBox(height: 10),
                                    Row(
                                      children: [
                                        FilledButton(
                                          onPressed: () =>
                                              _review(s, approve: true),
                                          child: const Text('공식 인증 승인'),
                                        ),
                                        const SizedBox(width: 8),
                                        OutlinedButton(
                                          onPressed: () =>
                                              _review(s, approve: false),
                                          style: OutlinedButton.styleFrom(
                                            foregroundColor:
                                                AppColors.dangerText,
                                          ),
                                          child: const Text('반려'),
                                        ),
                                      ],
                                    ),
                                  ],
                                ],
                              ),
                            );
                          },
                        ),
        ),
      ],
    );
  }
}

/// 운영자 앱 탭 3: 홈 화면 분리수거 팁 관리 (추가 · 수정 · 삭제 · 활성 토글).
class AdminTipsManagementTab extends StatefulWidget {
  const AdminTipsManagementTab({super.key, required this.apiClient});

  final RecycleApiClient apiClient;

  @override
  State<AdminTipsManagementTab> createState() => _AdminTipsManagementTabState();
}

class _AdminTipsManagementTabState extends State<AdminTipsManagementTab> {
  List<RecyclingTip> _tips = const [];
  String _categoryFilter = 'all';
  bool _loading = true;
  String? _error;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final list = await widget.apiClient.adminListTips(
        category: _categoryFilter == 'all' ? null : _categoryFilter,
        includeInactive: true,
      );
      if (!mounted) return;
      setState(() {
        _tips = list;
        _loading = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _error = '팁 목록 조회 실패: $e';
        _loading = false;
      });
    }
  }

  Future<void> _openEditor([RecyclingTip? existing]) async {
    String category = existing?.category ?? 'common';
    bool isActive = existing?.isActive ?? true;
    final titleCtrl = TextEditingController(text: existing?.title ?? '');
    final bodyCtrl = TextEditingController(text: existing?.body ?? '');
    final tagCtrl = TextEditingController(text: existing?.tag ?? '');

    final saved = await showDialog<bool>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setDialogState) => AlertDialog(
          title: Text(
            existing == null ? '새 분리수거 팁 추가' : '분리수거 팁 수정',
            style: const TextStyle(fontSize: 16.5, fontWeight: FontWeight.w800),
          ),
          content: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Wrap(
                  spacing: 6,
                  children: const {
                    'common': '공통',
                    'office': '직장·공유오피스',
                    'home': '집·생활',
                  }.entries.map((e) {
                    return ChoiceChip(
                      label: Text(e.value),
                      selected: category == e.key,
                      selectedColor: AppColors.primarySoft,
                      onSelected: (_) =>
                          setDialogState(() => category = e.key),
                    );
                  }).toList(),
                ),
                const SizedBox(height: 10),
                TextField(
                  controller: titleCtrl,
                  decoration: const InputDecoration(
                    labelText: '팁 제목 *',
                    hintText: '예: 영수증은 종이가 아니라 일반쓰레기예요',
                  ),
                ),
                const SizedBox(height: 8),
                TextField(
                  controller: bodyCtrl,
                  minLines: 3,
                  maxLines: 6,
                  decoration: const InputDecoration(
                    labelText: '팁 본문 *',
                    hintText: '핵심 분리배출 요령을 간결하게 작성해 주세요.',
                  ),
                ),
                const SizedBox(height: 8),
                TextField(
                  controller: tagCtrl,
                  decoration: const InputDecoration(
                    labelText: '태그 (선택)',
                    hintText: '예: 종이류, 탕비실, 플라스틱',
                  ),
                ),
                const SizedBox(height: 6),
                SwitchListTile(
                  contentPadding: EdgeInsets.zero,
                  title: const Text('홈 화면 노출 활성화'),
                  value: isActive,
                  activeThumbColor: AppColors.seedGreen,
                  onChanged: (v) => setDialogState(() => isActive = v),
                ),
              ],
            ),
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.of(ctx).pop(false),
              child: const Text('취소'),
            ),
            FilledButton(
              onPressed: () async {
                if (titleCtrl.text.trim().length < 2 ||
                    bodyCtrl.text.trim().length < 5) {
                  return;
                }
                try {
                  if (existing == null) {
                    await widget.apiClient.adminCreateTip(
                      category: category,
                      title: titleCtrl.text,
                      body: bodyCtrl.text,
                      tag: tagCtrl.text,
                      isActive: isActive,
                    );
                  } else {
                    await widget.apiClient.adminUpdateTip(
                      existing.id,
                      category: category,
                      title: titleCtrl.text,
                      body: bodyCtrl.text,
                      tag: tagCtrl.text,
                      isActive: isActive,
                    );
                  }
                  if (ctx.mounted) Navigator.of(ctx).pop(true);
                } catch (e) {
                  if (ctx.mounted) {
                    ScaffoldMessenger.of(ctx).showSnackBar(
                      SnackBar(content: Text('저장 실패: $e')),
                    );
                  }
                }
              },
              child: const Text('저장'),
            ),
          ],
        ),
      ),
    );
    titleCtrl.dispose();
    bodyCtrl.dispose();
    tagCtrl.dispose();
    if (saved == true) await _load();
  }

  Future<void> _deleteTip(RecyclingTip tip) async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('팁 삭제'),
        content: Text('\'${tip.title}\' 팁을 완전히 삭제할까요?'),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(ctx).pop(false),
            child: const Text('취소'),
          ),
          FilledButton(
            onPressed: () => Navigator.of(ctx).pop(true),
            style: FilledButton.styleFrom(backgroundColor: AppColors.dangerText),
            child: const Text('삭제'),
          ),
        ],
      ),
    );
    if (ok != true) return;
    try {
      await widget.apiClient.adminDeleteTip(tip.id);
      await _load();
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('삭제 실패: $e')),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    return Column(
      children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 12, 16, 8),
          child: Row(
            children: [
              Wrap(
                spacing: 6,
                children: const {
                  'all': '전체',
                  'common': '공통',
                  'office': '직장',
                  'home': '집',
                }.entries.map((e) {
                  return ChoiceChip(
                    label: Text(e.value),
                    selected: _categoryFilter == e.key,
                    selectedColor: AppColors.primarySoft,
                    onSelected: (_) {
                      setState(() => _categoryFilter = e.key);
                      _load();
                    },
                  );
                }).toList(),
              ),
              const Spacer(),
              FilledButton.icon(
                onPressed: () => _openEditor(),
                icon: const Icon(Icons.add_rounded, size: 17),
                label: const Text('팁 추가'),
              ),
            ],
          ),
        ),
        const Divider(height: 1, color: AppColors.borderGray),
        Expanded(
          child: _loading
              ? ListView(
                  padding: const EdgeInsets.all(16),
                  children: const [SkeletonCard(height: 96)],
                )
              : _error != null
                  ? Center(
                      child: Text(
                        _error!,
                        style: const TextStyle(color: AppColors.dangerText),
                      ),
                    )
                  : ListView.separated(
                      padding: const EdgeInsets.all(16),
                      itemCount: _tips.length,
                      separatorBuilder: (_, _) => const SizedBox(height: 10),
                      itemBuilder: (_, idx) {
                        final tip = _tips[idx];
                        return Container(
                          padding: const EdgeInsets.all(14),
                          decoration: BoxDecoration(
                            color: tip.isActive
                                ? AppColors.bgCanvas
                                : AppColors.bgSubtle,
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
                                      color: AppColors.primarySoft,
                                      borderRadius: BorderRadius.circular(8),
                                    ),
                                    child: Text(
                                      tip.categoryLabel,
                                      style: const TextStyle(
                                        fontSize: 11,
                                        fontWeight: FontWeight.w700,
                                        color: AppColors.deepForest,
                                      ),
                                    ),
                                  ),
                                  if ((tip.tag ?? '').isNotEmpty) ...[
                                    const SizedBox(width: 6),
                                    Text(
                                      '#${tip.tag}',
                                      style: const TextStyle(
                                        fontSize: 11.5,
                                        color: AppColors.textTertiary,
                                      ),
                                    ),
                                  ],
                                  const Spacer(),
                                  Text(
                                    tip.isActive ? '노출 중' : '비활성',
                                    style: TextStyle(
                                      fontSize: 11.5,
                                      fontWeight: FontWeight.w700,
                                      color: tip.isActive
                                          ? AppColors.seedGreen
                                          : AppColors.textTertiary,
                                    ),
                                  ),
                                ],
                              ),
                              const SizedBox(height: 8),
                              Text(
                                tip.title,
                                style: const TextStyle(
                                  fontSize: 14.5,
                                  fontWeight: FontWeight.w800,
                                ),
                              ),
                              const SizedBox(height: 4),
                              Text(
                                tip.body,
                                style: const TextStyle(
                                  fontSize: 13,
                                  color: AppColors.textSecondary,
                                ),
                              ),
                              const SizedBox(height: 8),
                              Row(
                                children: [
                                  OutlinedButton(
                                    onPressed: () => _openEditor(tip),
                                    child: const Text('수정'),
                                  ),
                                  const SizedBox(width: 8),
                                  TextButton(
                                    onPressed: () => _deleteTip(tip),
                                    style: TextButton.styleFrom(
                                      foregroundColor: AppColors.dangerText,
                                    ),
                                    child: const Text('삭제'),
                                  ),
                                ],
                              ),
                            ],
                          ),
                        );
                      },
                    ),
        ),
      ],
    );
  }
}

/// 운영자 앱 탭 4: 고객문의 조회 · 상태 변경 · 개발자 답변 등록.
class AdminInquiriesTab extends StatefulWidget {
  const AdminInquiriesTab({super.key, required this.apiClient});

  final RecycleApiClient apiClient;

  @override
  State<AdminInquiriesTab> createState() => _AdminInquiriesTabState();
}

class _AdminInquiriesTabState extends State<AdminInquiriesTab> {
  InquiryListResult? _result;
  String _statusFilter = 'all';
  bool _loading = true;
  String? _error;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final res = await widget.apiClient.adminListInquiries(
        status: _statusFilter == 'all' ? null : _statusFilter,
      );
      if (!mounted) return;
      setState(() {
        _result = res;
        _loading = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _error = '고객문의 조회 실패: $e';
        _loading = false;
      });
    }
  }

  Future<void> _openReplyDialog(CustomerInquiry inquiry) async {
    String status = inquiry.status == 'open' ? 'resolved' : inquiry.status;
    final replyCtrl = TextEditingController(text: inquiry.adminReply ?? '');
    final updated = await showDialog<bool>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setDialogState) => AlertDialog(
          title: Text(
            '문의 #${inquiry.id} 답변 등록',
            style: const TextStyle(fontSize: 16.5, fontWeight: FontWeight.w800),
          ),
          content: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Text(
                  inquiry.title,
                  style: const TextStyle(fontWeight: FontWeight.w800),
                ),
                const SizedBox(height: 6),
                Text(
                  inquiry.content,
                  style: const TextStyle(
                    fontSize: 13,
                    color: AppColors.textSecondary,
                  ),
                ),
                const SizedBox(height: 12),
                Wrap(
                  spacing: 6,
                  children: const {
                    'open': '접수됨',
                    'in_progress': '확인 중',
                    'resolved': '답변 완료',
                  }.entries.map((e) {
                    return ChoiceChip(
                      label: Text(e.value),
                      selected: status == e.key,
                      selectedColor: AppColors.primarySoft,
                      onSelected: (_) => setDialogState(() => status = e.key),
                    );
                  }).toList(),
                ),
                const SizedBox(height: 10),
                TextField(
                  controller: replyCtrl,
                  minLines: 3,
                  maxLines: 6,
                  decoration: const InputDecoration(
                    labelText: '개발팀 답변 내용',
                    hintText: '사용자에게 표시될 답변을 작성해 주세요.',
                  ),
                ),
              ],
            ),
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.of(ctx).pop(false),
              child: const Text('취소'),
            ),
            FilledButton(
              onPressed: () async {
                try {
                  await widget.apiClient.adminUpdateInquiry(
                    inquiry.id,
                    status: status,
                    adminReply: replyCtrl.text,
                  );
                  if (ctx.mounted) Navigator.of(ctx).pop(true);
                } catch (e) {
                  if (ctx.mounted) {
                    ScaffoldMessenger.of(ctx).showSnackBar(
                      SnackBar(content: Text('답변 저장 실패: $e')),
                    );
                  }
                }
              },
              child: const Text('저장'),
            ),
          ],
        ),
      ),
    );
    replyCtrl.dispose();
    if (updated == true) await _load();
  }

  @override
  Widget build(BuildContext context) {
    final items = _result?.items ?? const <CustomerInquiry>[];
    return Column(
      children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 12, 16, 8),
          child: Row(
            children: [
              Wrap(
                spacing: 6,
                children: [
                  ChoiceChip(
                    label: Text('전체 (${_result?.total ?? 0})'),
                    selected: _statusFilter == 'all',
                    selectedColor: AppColors.primarySoft,
                    onSelected: (_) {
                      setState(() => _statusFilter = 'all');
                      _load();
                    },
                  ),
                  ChoiceChip(
                    label: Text('접수 (${_result?.openCount ?? 0})'),
                    selected: _statusFilter == 'open',
                    selectedColor: AppColors.primarySoft,
                    onSelected: (_) {
                      setState(() => _statusFilter = 'open');
                      _load();
                    },
                  ),
                  ChoiceChip(
                    label: Text('완료 (${_result?.resolvedCount ?? 0})'),
                    selected: _statusFilter == 'resolved',
                    selectedColor: AppColors.primarySoft,
                    onSelected: (_) {
                      setState(() => _statusFilter = 'resolved');
                      _load();
                    },
                  ),
                ],
              ),
              const Spacer(),
              IconButton(
                onPressed: _load,
                icon: const Icon(Icons.refresh_rounded, size: 20),
              ),
            ],
          ),
        ),
        const Divider(height: 1, color: AppColors.borderGray),
        Expanded(
          child: _loading
              ? ListView(
                  padding: const EdgeInsets.all(16),
                  children: const [SkeletonCard(height: 100)],
                )
              : _error != null
                  ? Center(
                      child: Text(
                        _error!,
                        style: const TextStyle(color: AppColors.dangerText),
                      ),
                    )
                  : items.isEmpty
                      ? const Center(
                          child: Text(
                            '접수된 고객문의가 없습니다.',
                            style: TextStyle(color: AppColors.textSecondary),
                          ),
                        )
                      : ListView.separated(
                          padding: const EdgeInsets.all(16),
                          itemCount: items.length,
                          separatorBuilder: (_, _) =>
                              const SizedBox(height: 10),
                          itemBuilder: (_, idx) {
                            final q = items[idx];
                            return Container(
                              padding: const EdgeInsets.all(14),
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
                                          color: q.status == 'resolved'
                                              ? AppColors.primarySoft
                                              : AppColors.statusWarningBg,
                                          borderRadius:
                                              BorderRadius.circular(8),
                                        ),
                                        child: Text(
                                          q.statusLabel,
                                          style: TextStyle(
                                            fontSize: 11,
                                            fontWeight: FontWeight.w700,
                                            color: q.status == 'resolved'
                                                ? AppColors.deepForest
                                                : AppColors.statusWarning,
                                          ),
                                        ),
                                      ),
                                      const SizedBox(width: 6),
                                      Text(
                                        q.categoryLabel,
                                        style: const TextStyle(
                                          fontSize: 11.5,
                                          color: AppColors.textTertiary,
                                        ),
                                      ),
                                      const Spacer(),
                                      if ((q.contactEmail ?? '').isNotEmpty)
                                        Text(
                                          q.contactEmail!,
                                          style: const TextStyle(
                                            fontSize: 11.5,
                                            color: AppColors.textTertiary,
                                          ),
                                        ),
                                    ],
                                  ),
                                  const SizedBox(height: 8),
                                  Text(
                                    q.title,
                                    style: const TextStyle(
                                      fontSize: 14.5,
                                      fontWeight: FontWeight.w800,
                                    ),
                                  ),
                                  const SizedBox(height: 4),
                                  Text(
                                    q.content,
                                    style: const TextStyle(
                                      fontSize: 13,
                                      color: AppColors.textSecondary,
                                    ),
                                  ),
                                  if ((q.adminReply ?? '').isNotEmpty) ...[
                                    const SizedBox(height: 8),
                                    Container(
                                      width: double.infinity,
                                      padding: const EdgeInsets.all(10),
                                      decoration: BoxDecoration(
                                        color: AppColors.primarySoft,
                                        borderRadius: BorderRadius.circular(10),
                                      ),
                                      child: Text(
                                        '답변: ${q.adminReply}',
                                        style: const TextStyle(fontSize: 12.5),
                                      ),
                                    ),
                                  ],
                                  const SizedBox(height: 8),
                                  FilledButton.tonal(
                                    onPressed: () => _openReplyDialog(q),
                                    child: Text(
                                      (q.adminReply ?? '').isEmpty
                                          ? '답변 작성'
                                          : '답변·상태 수정',
                                    ),
                                  ),
                                ],
                              ),
                            );
                          },
                        ),
        ),
      ],
    );
  }
}
