import 'package:material_ui/material_ui.dart';

import '../../core/recycle_api_client.dart';

class PerformancePage extends StatefulWidget {
  const PerformancePage({
    super.key,
    required this.apiClient,
    required this.clientLatencies,
    required this.clientFallbackCount,
  });

  final RecycleApiClient apiClient;
  final List<double> clientLatencies;
  final int clientFallbackCount;

  @override
  State<PerformancePage> createState() => _PerformancePageState();
}

class _PerformancePageState extends State<PerformancePage> {
  AdminMetrics? _metrics;
  EvaluationSummary? _eval;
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
      final metrics = await widget.apiClient.fetchAdminMetrics();
      EvaluationSummary? evalSummary;
      try {
        evalSummary = await widget.apiClient.fetchEvaluationSummary();
      } catch (_) {}
      if (!mounted) return;
      setState(() {
        _metrics = metrics;
        _eval = evalSummary;
        _loading = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _error = '성능 통계를 불러오지 못했습니다: $e';
        _loading = false;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final avgClient = widget.clientLatencies.isEmpty
        ? null
        : widget.clientLatencies.reduce((a, b) => a + b) / widget.clientLatencies.length;

    return RefreshIndicator(
      onRefresh: _load,
      child: ListView(
        padding: const EdgeInsets.all(14),
        children: [
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              const Text('성능 & 운영 현황',
                  style: TextStyle(fontSize: 18, fontWeight: FontWeight.w800)),
              IconButton(onPressed: _load, icon: const Icon(Icons.refresh)),
            ],
          ),
          Card(
            child: Padding(
              padding: const EdgeInsets.all(12),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Text('현재 앱 세션 측정',
                      style: TextStyle(fontWeight: FontWeight.w700)),
                  const SizedBox(height: 4),
                  Text(
                    '응답 건수: ${widget.clientLatencies.length}건 · 평균 시간: ${avgClient != null ? '${avgClient.toStringAsFixed(2)}초' : '-'} · 폴백: ${widget.clientFallbackCount}건',
                  ),
                ],
              ),
            ),
          ),
          const SizedBox(height: 8),
          if (_loading)
            const Center(child: Padding(padding: EdgeInsets.all(24), child: CircularProgressIndicator()))
          else if (_error != null)
            Text(_error!, style: const TextStyle(color: Colors.red))
          else if (_metrics != null) ...[
            Wrap(
              spacing: 8,
              runSpacing: 8,
              children: [
                _MetricBox(label: '누적 세션', value: '${_metrics!.totalSessions}'),
                _MetricBox(label: '누적 질의', value: '${_metrics!.totalQueries}'),
                _MetricBox(
                  label: '평균 응답',
                  value: '${(_metrics!.avgElapsedMs / 1000).toStringAsFixed(2)}s',
                ),
                _MetricBox(
                  label: '폴백률',
                  value: '${(_metrics!.fallbackRate * 100).toStringAsFixed(1)}%',
                ),
                _MetricBox(
                  label: '도움됨 비율',
                  value: '${(_metrics!.helpfulRate * 100).toStringAsFixed(1)}%',
                ),
              ],
            ),
            if (_eval != null) ...[
              const SizedBox(height: 12),
              Card(
                child: ListTile(
                  title: const Text('오프라인 정답셋 평가 결과'),
                  subtitle: Text(
                    '통과 ${_eval!.passed} / ${_eval!.total}건 · 소요 ${_eval!.sampleSeconds.toStringAsFixed(2)}초',
                  ),
                ),
              ),
            ],
            if (_metrics!.recentQueries.isNotEmpty) ...[
              const SizedBox(height: 12),
              const Text('최근 상담 로그',
                  style: TextStyle(fontWeight: FontWeight.w700)),
              const SizedBox(height: 6),
              for (final q in _metrics!.recentQueries.take(10))
                Card(
                  child: ListTile(
                    dense: true,
                    title: Text((q['query'] ?? '').toString(),
                        maxLines: 1, overflow: TextOverflow.ellipsis),
                    subtitle: Text(
                      '${q['item'] ?? ''} · ${q['disposal_category'] ?? ''} · ${q['channel'] ?? 'chat'}',
                    ),
                  ),
                ),
            ],
          ],
        ],
      ),
    );
  }
}

class _MetricBox extends StatelessWidget {
  const _MetricBox({required this.label, required this.value});

  final String label;
  final String value;

  @override
  Widget build(BuildContext context) {
    return Container(
      width: 112,
      padding: const EdgeInsets.all(10),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: const Color(0xFFD1FAE5)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(label, style: const TextStyle(fontSize: 11, color: Colors.black54)),
          const SizedBox(height: 4),
          Text(value, style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w800)),
        ],
      ),
    );
  }
}
