import 'package:material_ui/material_ui.dart';

import '../../core/app_theme.dart';
import '../../core/auth_controller.dart';
import '../../core/recycle_api_client.dart';
import '../../shared/skeleton_box.dart';

/// 인앱 알림함 페이지 (문의 답변·공간 인증·규칙 변경·제보 알림).
class NotificationsPage extends StatefulWidget {
  const NotificationsPage({
    super.key,
    required this.apiClient,
    required this.authController,
    this.onTapLogin,
    this.onOpenInquiry,
    this.onOpenMySpaces,
    this.onOpenManagedSpaces,
    this.onUnreadCountChanged,
  });

  final RecycleApiClient apiClient;
  final AuthController authController;
  final VoidCallback? onTapLogin;
  final VoidCallback? onOpenInquiry;
  final VoidCallback? onOpenMySpaces;
  final VoidCallback? onOpenManagedSpaces;
  final ValueChanged<int>? onUnreadCountChanged;

  @override
  State<NotificationsPage> createState() => _NotificationsPageState();
}

class _NotificationsPageState extends State<NotificationsPage> {
  bool _loading = false;
  List<AppNotification> _items = const [];

  @override
  void initState() {
    super.initState();
    widget.authController.addListener(_onAuthChanged);
    if (widget.authController.isLoggedIn) {
      _load();
    }
  }

  @override
  void dispose() {
    widget.authController.removeListener(_onAuthChanged);
    super.dispose();
  }

  void _onAuthChanged() {
    if (!mounted) return;
    if (widget.authController.isLoggedIn) {
      _load();
    } else {
      setState(() => _items = const []);
      widget.onUnreadCountChanged?.call(0);
    }
  }

  int get _unreadCount => _items.where((e) => !e.isRead).length;

  Future<void> _load() async {
    setState(() => _loading = true);
    try {
      final res = await widget.apiClient.fetchMyNotifications();
      if (!mounted) return;
      setState(() {
        _items = res.items;
        _loading = false;
      });
      widget.onUnreadCountChanged?.call(res.unreadCount);
    } catch (_) {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _markAllRead() async {
    if (_unreadCount == 0) return;
    try {
      await widget.apiClient.markAllNotificationsRead();
      if (!mounted) return;
      setState(() {
        _items = _items.map((e) => e.copyWith(isRead: true)).toList();
      });
      widget.onUnreadCountChanged?.call(0);
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('읽음 처리 실패: $e')),
      );
    }
  }

  Future<void> _onTapItem(AppNotification item) async {
    if (!item.isRead) {
      try {
        await widget.apiClient.markNotificationRead(item.id);
        if (mounted) {
          setState(() {
            _items = _items
                .map((e) => e.id == item.id ? e.copyWith(isRead: true) : e)
                .toList();
          });
          widget.onUnreadCountChanged?.call(_unreadCount);
        }
      } catch (_) {}
    }

    if (!mounted) return;
    switch (item.linkType) {
      case 'inquiry':
        widget.onOpenInquiry?.call();
        break;
      case 'my_spaces':
        widget.onOpenMySpaces?.call();
        break;
      case 'managed_spaces':
        widget.onOpenManagedSpaces?.call();
        break;
      default:
        break;
    }
  }

  Future<void> _deleteItem(AppNotification item) async {
    try {
      await widget.apiClient.deleteNotification(item.id);
      if (!mounted) return;
      setState(() {
        _items = _items.where((e) => e.id != item.id).toList();
      });
      widget.onUnreadCountChanged?.call(_unreadCount);
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('알림 삭제 실패: $e')),
      );
    }
  }

  IconData _iconFor(String notifType) {
    switch (notifType) {
      case 'inquiry_reply':
        return Icons.support_agent_rounded;
      case 'space_verified':
        return Icons.verified_rounded;
      case 'space_rejected':
        return Icons.info_outline_rounded;
      case 'space_rule_updated':
        return Icons.apartment_rounded;
      case 'space_report':
        return Icons.flag_outlined;
      default:
        return Icons.notifications_rounded;
    }
  }

  String _formatDate(String raw) {
    final dt = DateTime.tryParse(raw)?.toLocal();
    if (dt == null) return '';
    final diff = DateTime.now().difference(dt);
    if (diff.inMinutes < 1) return '방금 전';
    if (diff.inHours < 1) return '${diff.inMinutes}분 전';
    if (diff.inDays < 1) return '${diff.inHours}시간 전';
    if (diff.inDays < 7) return '${diff.inDays}일 전';
    final mm = dt.month.toString().padLeft(2, '0');
    final dd = dt.day.toString().padLeft(2, '0');
    return '${dt.year}.$mm.$dd';
  }

  @override
  Widget build(BuildContext context) {
    final isLoggedIn = widget.authController.isLoggedIn;

    return Scaffold(
      backgroundColor: AppColors.bgCanvas,
      appBar: AppBar(
        title: const Text(
          '알림',
          style: TextStyle(fontSize: 17, fontWeight: FontWeight.w800),
        ),
        backgroundColor: AppColors.bgCanvas,
        surfaceTintColor: Colors.transparent,
        actions: [
          if (isLoggedIn && _unreadCount > 0)
            TextButton(
              onPressed: _markAllRead,
              child: const Text(
                '모두 읽음',
                style: TextStyle(
                  fontSize: 13,
                  fontWeight: FontWeight.w700,
                  color: AppColors.seedGreen,
                ),
              ),
            ),
          if (isLoggedIn)
            IconButton(
              onPressed: _load,
              icon: const Icon(Icons.refresh_rounded, size: 20),
            ),
        ],
        bottom: const PreferredSize(
          preferredSize: Size.fromHeight(1),
          child: Divider(height: 1, color: AppColors.borderGray),
        ),
      ),
      body: !isLoggedIn
          ? Center(
              child: Padding(
                padding: const EdgeInsets.all(24),
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Container(
                      width: 56,
                      height: 56,
                      decoration: BoxDecoration(
                        color: AppColors.primarySoft,
                        borderRadius: BorderRadius.circular(18),
                      ),
                      child: const Icon(
                        Icons.notifications_none_rounded,
                        size: 28,
                        color: AppColors.seedGreen,
                      ),
                    ),
                    const SizedBox(height: 14),
                    const Text(
                      '로그인 후 알림을 받아보세요',
                      style: TextStyle(
                        fontSize: 16,
                        fontWeight: FontWeight.w800,
                        color: AppColors.textPrimary,
                      ),
                    ),
                    const SizedBox(height: 6),
                    const Text(
                      '고객문의 답변, 구독 공간 규칙 변경, 공식 인증 결과를\n앱 안에서 바로 확인할 수 있어요.',
                      textAlign: TextAlign.center,
                      style: TextStyle(
                        fontSize: 13,
                        height: 1.45,
                        color: AppColors.textSecondary,
                      ),
                    ),
                    if (widget.onTapLogin != null) ...[
                      const SizedBox(height: 18),
                      FilledButton(
                        onPressed: widget.onTapLogin,
                        child: const Text(
                          '로그인 / 회원가입하기',
                          style: TextStyle(fontWeight: FontWeight.w800),
                        ),
                      ),
                    ],
                  ],
                ),
              ),
            )
          : _loading
              ? ListView(
                  padding: const EdgeInsets.all(16),
                  children: const [
                    SkeletonCard(height: 82),
                    SizedBox(height: 10),
                    SkeletonCard(height: 82),
                  ],
                )
              : _items.isEmpty
                  ? const Center(
                      child: Column(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          Icon(
                            Icons.notifications_off_outlined,
                            size: 36,
                            color: AppColors.textTertiary,
                          ),
                          SizedBox(height: 10),
                          Text(
                            '아직 도착한 알림이 없어요.',
                            style: TextStyle(
                              fontSize: 14,
                              fontWeight: FontWeight.w700,
                              color: AppColors.textSecondary,
                            ),
                          ),
                          SizedBox(height: 4),
                          Text(
                            '문의 답변이나 공간 규칙이 업데이트되면 여기에 표시돼요.',
                            style: TextStyle(
                              fontSize: 12.5,
                              color: AppColors.textTertiary,
                            ),
                          ),
                        ],
                      ),
                    )
                  : ListView.separated(
                      padding: const EdgeInsets.fromLTRB(16, 14, 16, 32),
                      itemCount: _items.length,
                      separatorBuilder: (_, _) => const SizedBox(height: 10),
                      itemBuilder: (context, idx) {
                        final item = _items[idx];
                        return InkWell(
                          onTap: () => _onTapItem(item),
                          borderRadius: BorderRadius.circular(14),
                          child: Container(
                            padding: const EdgeInsets.all(14),
                            decoration: BoxDecoration(
                              color: item.isRead
                                  ? AppColors.bgCanvas
                                  : AppColors.primarySoft,
                              borderRadius: BorderRadius.circular(14),
                              border: Border.all(
                                color: item.isRead
                                    ? AppColors.borderGray
                                    : AppColors.primaryBorder,
                              ),
                            ),
                            child: Row(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Container(
                                  width: 36,
                                  height: 36,
                                  decoration: BoxDecoration(
                                    color: item.isRead
                                        ? AppColors.bgSubtle
                                        : AppColors.bgCanvas,
                                    borderRadius: BorderRadius.circular(10),
                                  ),
                                  child: Icon(
                                    _iconFor(item.notifType),
                                    size: 19,
                                    color: AppColors.seedGreen,
                                  ),
                                ),
                                const SizedBox(width: 12),
                                Expanded(
                                  child: Column(
                                    crossAxisAlignment:
                                        CrossAxisAlignment.start,
                                    children: [
                                      Row(
                                        children: [
                                          if (!item.isRead) ...[
                                            Container(
                                              width: 7,
                                              height: 7,
                                              margin: const EdgeInsets.only(
                                                right: 6,
                                              ),
                                              decoration: const BoxDecoration(
                                                color: AppColors.seedGreen,
                                                shape: BoxShape.circle,
                                              ),
                                            ),
                                          ],
                                          Text(
                                            item.typeLabel,
                                            style: const TextStyle(
                                              fontSize: 11.5,
                                              fontWeight: FontWeight.w700,
                                              color: AppColors.seedGreen,
                                            ),
                                          ),
                                          const SizedBox(width: 6),
                                          Text(
                                            _formatDate(item.createdAt),
                                            style: const TextStyle(
                                              fontSize: 11,
                                              color: AppColors.textTertiary,
                                            ),
                                          ),
                                        ],
                                      ),
                                      const SizedBox(height: 4),
                                      Text(
                                        item.title,
                                        style: const TextStyle(
                                          fontSize: 14,
                                          fontWeight: FontWeight.w800,
                                          color: AppColors.textPrimary,
                                        ),
                                      ),
                                      const SizedBox(height: 3),
                                      Text(
                                        item.body,
                                        style: const TextStyle(
                                          fontSize: 12.8,
                                          height: 1.4,
                                          color: AppColors.textSecondary,
                                        ),
                                      ),
                                    ],
                                  ),
                                ),
                                IconButton(
                                  onPressed: () => _deleteItem(item),
                                  visualDensity: VisualDensity.compact,
                                  icon: const Icon(
                                    Icons.close_rounded,
                                    size: 16,
                                    color: AppColors.textTertiary,
                                  ),
                                ),
                              ],
                            ),
                          ),
                        );
                      },
                    ),
    );
  }
}
