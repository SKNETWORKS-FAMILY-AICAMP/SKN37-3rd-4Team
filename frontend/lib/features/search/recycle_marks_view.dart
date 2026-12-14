import 'package:material_ui/material_ui.dart';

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
    if (_loading) return const Center(child: CircularProgressIndicator());
    if (_error != null) return Center(child: Text(_error!));

    if (_selected != null) {
      final mark = _selected!;
      return ListView(
        padding: const EdgeInsets.all(14),
        children: [
          Text(
            '♻ ${mark.name}',
            style: const TextStyle(fontSize: 20, fontWeight: FontWeight.w800),
          ),
          const SizedBox(height: 10),
          Card(
            child: Padding(
              padding: const EdgeInsets.all(14),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Text('해당 품목', style: TextStyle(fontWeight: FontWeight.w700)),
                  Text(mark.sampleItems),
                  const SizedBox(height: 10),
                  const Text('배출 방법', style: TextStyle(fontWeight: FontWeight.w700)),
                  Text(mark.method),
                  const SizedBox(height: 10),
                  const Text('유의사항', style: TextStyle(fontWeight: FontWeight.w700)),
                  Text(mark.warnings),
                ],
              ),
            ),
          ),
          const SizedBox(height: 12),
          FilledButton.tonal(
            onPressed: () => setState(() => _selected = null),
            child: const Text('다른 마크 확인하기'),
          ),
        ],
      );
    }

    return ListView(
      padding: const EdgeInsets.all(12),
      children: [
        for (final group in _groups) ...[
          Padding(
            padding: const EdgeInsets.symmetric(vertical: 8),
            child: Text(
              group,
              style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w800),
            ),
          ),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: _marks
                .where((m) => m.group == group)
                .map(
                  (mark) => ActionChip(
                    label: Text(mark.name),
                    onPressed: () => setState(() => _selected = mark),
                  ),
                )
                .toList(),
          ),
        ],
      ],
    );
  }
}
