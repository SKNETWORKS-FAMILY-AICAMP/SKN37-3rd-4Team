import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';
import 'package:qr_flutter/qr_flutter.dart';

import '../../core/app_theme.dart';
import '../../core/location_service.dart';
import '../../core/recycle_api_client.dart';
import '../../shared/skeleton_box.dart';
import 'space_register_page.dart';

/// 설정 > 내 관리 공간 (관리자 전용 서브 페이지).
class MyManagedSpacesPage extends StatefulWidget {
  const MyManagedSpacesPage({
    super.key,
    required this.apiClient,
    required this.currentRegion,
    this.locationFetcher,
    required this.onSpacesUpdated,
  });

  final RecycleApiClient apiClient;
  final RegionSelection currentRegion;
  final GpsLocationFetcher? locationFetcher;
  final VoidCallback onSpacesUpdated;

  @override
  State<MyManagedSpacesPage> createState() => _MyManagedSpacesPageState();
}

class _MyManagedSpacesPageState extends State<MyManagedSpacesPage> {
  List<SharedSpace> _spaces = const [];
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
      final list = await widget.apiClient.fetchMyManagedSpaces();
      if (!mounted) return;
      setState(() {
        _spaces = list;
        _loading = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _error = '관리 공간 목록을 불러오지 못했습니다: $e';
        _loading = false;
      });
    }
  }

  Future<void> _openCreateOrEdit([SharedSpace? space]) async {
    final result = await Navigator.of(context).push<SharedSpace>(
      MaterialPageRoute(
        builder: (_) => SpaceRegisterPage(
          apiClient: widget.apiClient,
          currentRegion: widget.currentRegion,
          existingSpace: space,
          locationFetcher: widget.locationFetcher,
        ),
      ),
    );
    if (result != null && mounted) {
      widget.onSpacesUpdated();
      await _load();
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text(
            space == null
                ? '\'${result.name}\' 공간이 등록되고 QR 토큰이 발급됐어요.'
                : '\'${result.name}\' 규칙이 저장됐어요.',
          ),
        ),
      );
    }
  }

  Future<void> _copyQrToken(SharedSpace space) async {
    await Clipboard.setData(ClipboardData(text: space.qrToken));
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(content: Text('QR 토큰(${space.qrToken})을 클립보드에 복사했어요.')),
    );
  }

  Future<void> _showQrDialog(SharedSpace space) async {
    await showDialog<void>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(
          space.name,
          textAlign: TextAlign.center,
          style: const TextStyle(fontSize: 16.5, fontWeight: FontWeight.w800),
        ),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            const Text(
              '탕비실이나 분리수거장에 부착해 두면\n입주자가 카메라로 스캔해 규칙을 바로 적용할 수 있어요.',
              textAlign: TextAlign.center,
              style: TextStyle(
                fontSize: 12.5,
                height: 1.4,
                color: AppColors.textSecondary,
              ),
            ),
            const SizedBox(height: 14),
            Container(
              padding: const EdgeInsets.all(14),
              decoration: BoxDecoration(
                color: Colors.white,
                borderRadius: BorderRadius.circular(16),
                border: Border.all(color: AppColors.borderGray),
              ),
              child: QrImageView(
                data: space.qrToken,
                version: QrVersions.auto,
                size: 210,
                backgroundColor: Colors.white,
              ),
            ),
            const SizedBox(height: 10),
            SelectableText(
              space.qrToken,
              style: const TextStyle(
                fontSize: 12,
                fontWeight: FontWeight.w700,
                color: AppColors.textTertiary,
              ),
            ),
          ],
        ),
        actionsAlignment: MainAxisAlignment.center,
        actions: [
          OutlinedButton.icon(
            onPressed: () {
              Navigator.of(ctx).pop();
              _copyQrToken(space);
            },
            icon: const Icon(Icons.copy_rounded, size: 16),
            label: const Text('토큰 복사'),
          ),
          FilledButton(
            onPressed: () => Navigator.of(ctx).pop(),
            child: const Text('닫기'),
          ),
        ],
      ),
    );
  }

  Future<void> _openVerificationSheet(SharedSpace space) async {
    final emailCtrl = TextEditingController(text: space.verificationEmail ?? '');
    final codeCtrl = TextEditingController();
    final evidenceCtrl = TextEditingController(text: space.evidenceNote ?? '');
    bool codeSent = false;
    String? devCodeHint;

    await showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      backgroundColor: AppColors.bgCanvas,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setModalState) => SafeArea(
          child: Padding(
            padding: EdgeInsets.fromLTRB(
              18,
              4,
              18,
              MediaQuery.of(ctx).viewInsets.bottom + 18,
            ),
            child: SingleChildScrollView(
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Text(
                    '${space.name} 공식 인증 신청',
                    style: const TextStyle(
                      fontSize: 17,
                      fontWeight: FontWeight.w800,
                      color: AppColors.textPrimary,
                    ),
                  ),
                  const SizedBox(height: 6),
                  const Text(
                    '회사·기관 공식 이메일로 즉시 인증하거나, 관리자 증빙 메모를 제출해 운영자 승인을 받을 수 있어요.',
                    style: TextStyle(
                      fontSize: 12.5,
                      color: AppColors.textSecondary,
                    ),
                  ),
                  const SizedBox(height: 14),
                  const Text(
                    '1) 회사·기관 이메일 즉시 인증',
                    style: TextStyle(
                      fontSize: 13.5,
                      fontWeight: FontWeight.w800,
                      color: AppColors.textPrimary,
                    ),
                  ),
                  const SizedBox(height: 6),
                  Row(
                    children: [
                      Expanded(
                        child: TextField(
                          controller: emailCtrl,
                          keyboardType: TextInputType.emailAddress,
                          decoration: const InputDecoration(
                            isDense: true,
                            hintText: 'manager@company.co.kr',
                          ),
                        ),
                      ),
                      const SizedBox(width: 8),
                      FilledButton.tonal(
                        onPressed: () async {
                          try {
                            final res = await widget.apiClient
                                .requestSpaceEmailVerification(
                              space.id,
                              emailCtrl.text,
                            );
                            setModalState(() {
                              codeSent = true;
                              devCodeHint = res.devCode;
                            });
                          } catch (e) {
                            if (ctx.mounted) {
                              ScaffoldMessenger.of(ctx).showSnackBar(
                                SnackBar(content: Text('인증 요청 실패: $e')),
                              );
                            }
                          }
                        },
                        child: const Text('코드 발송'),
                      ),
                    ],
                  ),
                  if (codeSent) ...[
                    const SizedBox(height: 8),
                    if (devCodeHint != null)
                      Text(
                        '개발용 인증 코드: $devCodeHint',
                        style: const TextStyle(
                          fontSize: 12,
                          fontWeight: FontWeight.w700,
                          color: AppColors.deepForest,
                        ),
                      ),
                    const SizedBox(height: 6),
                    Row(
                      children: [
                        Expanded(
                          child: TextField(
                            controller: codeCtrl,
                            keyboardType: TextInputType.number,
                            decoration: const InputDecoration(
                              isDense: true,
                              hintText: '6자리 인증 코드 입력',
                            ),
                          ),
                        ),
                        const SizedBox(width: 8),
                        FilledButton(
                          onPressed: () async {
                            try {
                              await widget.apiClient
                                  .confirmSpaceEmailVerification(
                                space.id,
                                codeCtrl.text,
                              );
                              if (ctx.mounted) Navigator.of(ctx).pop();
                              widget.onSpacesUpdated();
                              await _load();
                            } catch (e) {
                              if (ctx.mounted) {
                                ScaffoldMessenger.of(ctx).showSnackBar(
                                  SnackBar(content: Text('코드 확인 실패: $e')),
                                );
                              }
                            }
                          },
                          child: const Text('인증 완료'),
                        ),
                      ],
                    ),
                  ],
                  const SizedBox(height: 18),
                  const Divider(height: 1, color: AppColors.borderGray),
                  const SizedBox(height: 14),
                  const Text(
                    '2) 증빙 서류·메모 제출 (운영자 심사)',
                    style: TextStyle(
                      fontSize: 13.5,
                      fontWeight: FontWeight.w800,
                      color: AppColors.textPrimary,
                    ),
                  ),
                  const SizedBox(height: 6),
                  TextField(
                    controller: evidenceCtrl,
                    minLines: 2,
                    maxLines: 4,
                    decoration: const InputDecoration(
                      hintText: '예: 강남2호점 시설관리팀 담당자 (명함·관리자 연락처 등)',
                    ),
                  ),
                  const SizedBox(height: 10),
                  OutlinedButton(
                    onPressed: () async {
                      if (evidenceCtrl.text.trim().length < 2) return;
                      try {
                        await widget.apiClient.submitSpaceEvidenceVerification(
                          space.id,
                          evidenceNote: evidenceCtrl.text,
                        );
                        if (ctx.mounted) Navigator.of(ctx).pop();
                        widget.onSpacesUpdated();
                        await _load();
                      } catch (e) {
                        if (ctx.mounted) {
                          ScaffoldMessenger.of(ctx).showSnackBar(
                            SnackBar(content: Text('증빙 제출 실패: $e')),
                          );
                        }
                      }
                    },
                    child: const Text('운영자 심사 요청하기'),
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
    emailCtrl.dispose();
    codeCtrl.dispose();
    evidenceCtrl.dispose();
  }

  Future<void> _openReportsSheet(SharedSpace space) async {
    List<SpaceReport> reports = const [];
    try {
      reports = await widget.apiClient.fetchSpaceReports(space.id);
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('제보 목록 불러오기 실패: $e')),
      );
      return;
    }
    if (!mounted) return;
    await showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      backgroundColor: AppColors.bgCanvas,
      builder: (ctx) => SafeArea(
        child: Padding(
          padding: const EdgeInsets.fromLTRB(18, 4, 18, 20),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Text(
                '${space.name} 입주자 수정 제보 (${reports.length}건)',
                style: const TextStyle(
                  fontSize: 16.5,
                  fontWeight: FontWeight.w800,
                ),
              ),
              const SizedBox(height: 12),
              if (reports.isEmpty)
                const Padding(
                  padding: EdgeInsets.symmetric(vertical: 20),
                  child: Text(
                    '접수된 수정 제보가 아직 없어요.',
                    textAlign: TextAlign.center,
                    style: TextStyle(color: AppColors.textSecondary),
                  ),
                )
              else
                ConstrainedBox(
                  constraints: const BoxConstraints(maxHeight: 340),
                  child: ListView.separated(
                    shrinkWrap: true,
                    itemCount: reports.length,
                    separatorBuilder: (_, _) => const SizedBox(height: 8),
                    itemBuilder: (_, idx) {
                      final r = reports[idx];
                      return Container(
                        padding: const EdgeInsets.all(12),
                        decoration: BoxDecoration(
                          color: AppColors.bgSubtle,
                          borderRadius: BorderRadius.circular(12),
                          border: Border.all(color: AppColors.borderGray),
                        ),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              r.message,
                              style: const TextStyle(
                                fontSize: 13.5,
                                color: AppColors.textPrimary,
                              ),
                            ),
                            const SizedBox(height: 6),
                            Row(
                              children: [
                                Text(
                                  r.isOpen ? '대기 중' : '처리 완료',
                                  style: TextStyle(
                                    fontSize: 11.5,
                                    fontWeight: FontWeight.w700,
                                    color: r.isOpen
                                        ? AppColors.statusWarning
                                        : AppColors.seedGreen,
                                  ),
                                ),
                                const Spacer(),
                                if (r.isOpen)
                                  TextButton(
                                    onPressed: () async {
                                      await widget.apiClient.resolveSpaceReport(
                                        space.id,
                                        r.id,
                                        status: 'resolved',
                                        managerNote: '규칙에 반영 완료',
                                      );
                                      if (ctx.mounted) Navigator.of(ctx).pop();
                                      await _load();
                                    },
                                    child: const Text('반영 완료 처리'),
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
          ),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: AppColors.bgCanvas,
      appBar: AppBar(
        title: const Text(
          '내 관리 공간',
          style: TextStyle(fontSize: 17, fontWeight: FontWeight.w800),
        ),
        backgroundColor: AppColors.bgCanvas,
        surfaceTintColor: Colors.transparent,
        actions: [
          TextButton.icon(
            onPressed: () => _openCreateOrEdit(),
            icon: const Icon(Icons.add_rounded, size: 18),
            label: const Text(
              '새 공간 등록',
              style: TextStyle(fontWeight: FontWeight.w700),
            ),
          ),
        ],
        bottom: const PreferredSize(
          preferredSize: Size.fromHeight(1),
          child: Divider(height: 1, color: AppColors.borderGray),
        ),
      ),
      body: _loading
          ? ListView(
              padding: const EdgeInsets.all(16),
              children: const [SkeletonCard(height: 128)],
            )
          : _error != null
              ? Center(
                  child: Text(
                    _error!,
                    style: const TextStyle(color: AppColors.dangerText),
                  ),
                )
              : _spaces.isEmpty
                  ? Center(
                      child: Padding(
                        padding: const EdgeInsets.all(24),
                        child: Column(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            const Icon(
                              Icons.apartment_rounded,
                              size: 42,
                              color: AppColors.textDisabled,
                            ),
                            const SizedBox(height: 10),
                            const Text(
                              '등록한 관리 공간이 없어요',
                              style: TextStyle(
                                fontSize: 15.5,
                                fontWeight: FontWeight.w800,
                              ),
                            ),
                            const SizedBox(height: 6),
                            const Text(
                              '공유오피스·회사·아파트의 분리수거 규칙을 등록하면 QR 코드가 자동 발급되고 입주자들에게 실시간 동기화돼요.',
                              textAlign: TextAlign.center,
                              style: TextStyle(
                                fontSize: 13,
                                color: AppColors.textSecondary,
                              ),
                            ),
                            const SizedBox(height: 14),
                            FilledButton.icon(
                              onPressed: () => _openCreateOrEdit(),
                              icon: const Icon(Icons.add_rounded, size: 18),
                              label: const Text('첫 공유 공간 등록하기'),
                            ),
                          ],
                        ),
                      ),
                    )
                  : ListView.separated(
                      padding: const EdgeInsets.fromLTRB(16, 14, 16, 28),
                      itemCount: _spaces.length,
                      separatorBuilder: (_, _) => const SizedBox(height: 12),
                      itemBuilder: (context, idx) {
                        final s = _spaces[idx];
                        return Container(
                          padding: const EdgeInsets.all(15),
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
                                      color: s.isVerified
                                          ? AppColors.primarySoft
                                          : AppColors.bgInput,
                                      borderRadius: BorderRadius.circular(8),
                                    ),
                                    child: Text(
                                      s.isVerified
                                          ? '✓ ${s.statusLabel}'
                                          : s.statusLabel,
                                      style: TextStyle(
                                        fontSize: 11,
                                        fontWeight: FontWeight.w700,
                                        color: s.isVerified
                                            ? AppColors.deepForest
                                            : AppColors.textSecondary,
                                      ),
                                    ),
                                  ),
                                  const SizedBox(width: 6),
                                  Text(
                                    '구독자 ${s.subscriberCount}명 · 규칙 ${s.rules.length}개',
                                    style: const TextStyle(
                                      fontSize: 12,
                                      color: AppColors.textSecondary,
                                    ),
                                  ),
                                ],
                              ),
                              const SizedBox(height: 8),
                              Text(
                                s.name,
                                style: const TextStyle(
                                  fontSize: 15.5,
                                  fontWeight: FontWeight.w800,
                                  color: AppColors.textPrimary,
                                ),
                              ),
                              const SizedBox(height: 4),
                              Text(
                                'QR 토큰: ${s.qrToken}',
                                style: const TextStyle(
                                  fontSize: 12,
                                  color: AppColors.textTertiary,
                                ),
                              ),
                              const SizedBox(height: 10),
                              Wrap(
                                spacing: 8,
                                runSpacing: 6,
                                children: [
                                  FilledButton.tonal(
                                    onPressed: () => _openCreateOrEdit(s),
                                    child: const Text('규칙 편집'),
                                  ),
                                  OutlinedButton.icon(
                                    onPressed: () => _showQrDialog(s),
                                    icon: const Icon(Icons.qr_code_2_rounded, size: 16),
                                    label: const Text('QR 보기'),
                                  ),
                                  OutlinedButton(
                                    onPressed: () => _copyQrToken(s),
                                    child: const Text('토큰 복사'),
                                  ),
                                  if (!s.isVerified)
                                    OutlinedButton(
                                      onPressed: () => _openVerificationSheet(s),
                                      child: const Text('공식 인증'),
                                    ),
                                  OutlinedButton(
                                    onPressed: () => _openReportsSheet(s),
                                    child: Text(
                                      s.openReportCount > 0
                                          ? '제보 ${s.openReportCount}건'
                                          : '수정 제보',
                                    ),
                                  ),
                                ],
                              ),
                            ],
                          ),
                        );
                      },
                    ),
    );
  }
}
