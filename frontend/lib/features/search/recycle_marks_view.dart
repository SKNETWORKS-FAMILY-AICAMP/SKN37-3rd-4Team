import 'package:material_ui/material_ui.dart';

import '../../core/app_theme.dart';
import '../../core/recycle_api_client.dart';

/// 재활용 분리배출 마크 도감 화면.
class RecycleMarksView extends StatefulWidget {
  const RecycleMarksView({super.key, required this.apiClient});

  final RecycleApiClient apiClient;

  @override
  State<RecycleMarksView> createState() => _RecycleMarksViewState();
}

class _RecycleMarksViewState extends State<RecycleMarksView> {
  List<String> _groups = [];
  List<RecycleMark> _marks = [];
  RecycleMark? _selected;
  bool _loading = true;
  String? _error;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final res = await widget.apiClient.fetchRecycleMarks();
      if (!mounted) return;
      setState(() {
        _groups = res.groups;
        _marks = res.marks;
        _loading = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _error = '재활용 마크를 불러오지 못했습니다: $e';
        _loading = false;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    if (_loading) {
      return const Center(
        child: CircularProgressIndicator(color: AppColors.seedGreen),
      );
    }
    if (_error != null) {
      return Center(
        child: Text(
          _error!,
          style: const TextStyle(color: AppColors.dangerText),
        ),
      );
    }

    if (_selected != null) {
      final mark = _selected!;
      return ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Row(
            children: [
              Container(
                width: 40,
                height: 40,
                decoration: BoxDecoration(
                  color: AppColors.primarySoft,
                  borderRadius: BorderRadius.circular(12),
                ),
                child: const Icon(
                  Icons.recycling_rounded,
                  color: AppColors.seedGreen,
                  size: 22,
                ),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      mark.group,
                      style: const TextStyle(
                        fontSize: 12,
                        fontWeight: FontWeight.w600,
                        color: AppColors.seedGreen,
                      ),
                    ),
                    Text(
                      '♻ ${mark.name}',
                      style: const TextStyle(
                        fontSize: 20,
                        fontWeight: FontWeight.w800,
                        color: AppColors.textPrimary,
                      ),
                    ),
                  ],
                ),
              ),
            ],
          ),
          const SizedBox(height: 16),
          _MarkDetailBlock(
            title: '해당 품목',
            content: mark.sampleItems,
            bgColor: AppColors.bgSubtle,
          ),
          const SizedBox(height: 10),
          _MarkDetailBlock(
            title: '배출 방법',
            content: mark.method,
            bgColor: AppColors.primarySoft,
            titleColor: AppColors.deepForest,
          ),
          const SizedBox(height: 10),
          _MarkDetailBlock(
            title: '유의사항',
            content: mark.warnings,
            bgColor: AppColors.dangerBg,
            titleColor: AppColors.dangerText,
          ),
          const SizedBox(height: 18),
          OutlinedButton.icon(
            onPressed: () => setState(() => _selected = null),
            icon: const Icon(Icons.arrow_back_rounded, size: 18),
            label: const Text('다른 마크 확인하기'),
          ),
        ],
      );
    }

    return ListView(
      padding: const EdgeInsets.fromLTRB(16, 12, 16, 20),
      children: [
        for (final group in _groups) ...[
          Padding(
            padding: const EdgeInsets.only(top: 12, bottom: 10),
            child: Text(
              group,
              style: const TextStyle(
                fontSize: 15.5,
                fontWeight: FontWeight.w800,
                color: AppColors.textPrimary,
                letterSpacing: -0.2,
              ),
            ),
          ),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: _marks
                .where((m) => m.group == group)
                .map(
                  (mark) => ActionChip(
                    backgroundColor: Colors.white,
                    side: const BorderSide(color: AppColors.borderGray),
                    shape: RoundedRectangleBorder(
                      borderRadius: BorderRadius.circular(12),
                    ),
                    avatar: const Icon(
                      Icons.recycling_rounded,
                      size: 16,
                      color: AppColors.seedGreen,
                    ),
                    label: Text(
                      mark.name,
                      style: const TextStyle(
                        fontSize: 13,
                        fontWeight: FontWeight.w600,
                        color: AppColors.textPrimary,
                      ),
                    ),
                    onPressed: () => setState(() => _selected = mark),
                  ),
                )
                .toList(),
          ),
          const SizedBox(height: 6),
        ],
      ],
    );
  }
}

class _MarkDetailBlock extends StatelessWidget {
  const _MarkDetailBlock({
    required this.title,
    required this.content,
    required this.bgColor,
    this.titleColor = AppColors.textPrimary,
  });

  final String title;
  final String content;
  final Color bgColor;
  final Color titleColor;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: bgColor,
        borderRadius: BorderRadius.circular(14),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            title,
            style: TextStyle(
              fontSize: 13,
              fontWeight: FontWeight.w800,
              color: titleColor,
            ),
          ),
          const SizedBox(height: 6),
          Text(
            content,
            style: const TextStyle(
              fontSize: 14,
              height: 1.5,
              color: AppColors.textPrimary,
            ),
          ),
        ],
      ),
    );
  }
}
