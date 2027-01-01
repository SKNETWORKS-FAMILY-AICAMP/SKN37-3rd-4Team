import 'package:material_ui/material_ui.dart';

import '../../core/app_theme.dart';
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
        : widget.clientLatencies.reduce((a, b) => a + b) /
            widget.clientLatencies.length;

    return RefreshIndicator(
      color: AppColors.seedGreen,
      onRefresh: _load,
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              const Text(
                '성능 & 운영 현황',
                style: TextStyle(
                  fontSize: 19,
                  fontWeight: FontWeight.w800,
                  color: AppColors.textPrimary,
                  letterSpacing: -0.3,
                ),
              ),
              IconButton(
                onPressed: _load,
                icon: const Icon(
                  Icons.refresh_rounded,
                  color: AppColors.textSecondary,
                ),
              ),
            ],
          ),
          const SizedBox(height: 8),
          Container(
            padding: const EdgeInsets.all(16),
            decoration: BoxDecoration(
              color: AppColors.primarySoft,
              borderRadius: BorderRadius.circular(14),
              border: Border.all(color: AppColors.primaryBorder),
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text(
                  '현재 앱 세션 측정',
                  style: TextStyle(
                    fontWeight: FontWeight.w800,
                    fontSize: 13.5,
                    color: AppColors.deepForest,
                  ),
                ),
                const SizedBox(height: 6),
                Text(
                  '응답 건수: ${widget.clientLatencies.length}건 · 평균 시간: ${avgClient != null ? '${avgClient.toStringAsFixed(2)}초' : '-'} · 폴백: ${widget.clientFallbackCount}건',
                  style: const TextStyle(
                    fontSize: 13.5,
                    color: AppColors.textPrimary,
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(height: 14),
          if (_loading)
            const Center(
              child: Padding(
                padding: EdgeInsets.all(24),
                child: CircularProgressIndicator(color: AppColors.seedGreen),
              ),
            )
          else if (_error != null)
            Text(
              _error!,
              style: const TextStyle(color: AppColors.dangerText),
            )
          else if (_metrics != null) ...[
            Wrap(
              spacing: 10,
              runSpacing: 10,
              children: [
                _MetricBox(label: '누적 세션', value: '${_metrics!.totalSessions}'),
                _MetricBox(label: '누적 질의', value: '${_metrics!.totalQueries}'),
                _MetricBox(
                  label: '평균 응답',
                  value: '${(_metrics!.avgElapsedMs / 1000).toStringAsFixed(2)}s',
                ),
                _MetricBox(
                  label: '폴백률',
                  value: '${_metrics!.fallbackRate.toStringAsFixed(1)}%',
                ),
                _MetricBox(
                  label: '도움됨 비율',
                  value: '${_metrics!.helpfulRate.toStringAsFixed(1)}%',
                  accent: true,
                ),
                _MetricBox(
                  label: '예상 API 비용',
                  value:
                      '₩${_metrics!.totalEstCostKrw.toStringAsFixed(1)}',
                  accent: true,
                ),
              ],
            ),
            if (_eval != null) ...[
              const SizedBox(height: 14),
              Container(
                padding: const EdgeInsets.all(16),
                decoration: BoxDecoration(
                  color: Colors.white,
                  borderRadius: BorderRadius.circular(14),
                  border: Border.all(color: AppColors.borderGray),
                ),
                child: Row(
                  children: [
                    Container(
                      width: 38,
                      height: 38,
                      decoration: BoxDecoration(
                        color: AppColors.primarySoft,
                        borderRadius: BorderRadius.circular(10),
                      ),
                      child: const Icon(
                        Icons.verified_rounded,
                        color: AppColors.seedGreen,
                        size: 20,
                      ),
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          const Text(
                            '오프라인 정답셋 평가 결과',
                            style: TextStyle(
                              fontWeight: FontWeight.w700,
                              fontSize: 14,
                              color: AppColors.textPrimary,
                            ),
                          ),
                          const SizedBox(height: 2),
                          Text(
                            '통과 ${_eval!.passed} / ${_eval!.total}건 · 소요 ${_eval!.sampleSeconds.toStringAsFixed(2)}초',
                            style: const TextStyle(
                              fontSize: 12.5,
                              color: AppColors.textSecondary,
                            ),
                          ),
                        ],
                      ),
                    ),
                  ],
                ),
              ),
            ],
            if (_metrics!.sessionLogs.isNotEmpty) ...[
              const SizedBox(height: 18),
              Row(
                children: [
                  const Text(
                    '세션별 상담 로그',
                    style: TextStyle(
                      fontWeight: FontWeight.w800,
                      fontSize: 15,
                      color: AppColors.textPrimary,
                    ),
                  ),
                  const SizedBox(width: 8),
                  Text(
                    '최근 ${_metrics!.sessionLogs.length}개 세션',
                    style: const TextStyle(
                      fontSize: 12,
                      color: AppColors.textTertiary,
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 8),
              for (final session in _metrics!.sessionLogs)
                _SessionLogCard(session: session),
              const SizedBox(height: 4),
              const Text(
                '※ 예상 API 비용은 질의·응답 길이, 검색 근거 수, 채널(사진/텍스트) 기준 추정치입니다 (\$0.15/\$0.60 per 1M tokens · 1,450원/USD 기준).',
                style: TextStyle(
                  fontSize: 11.5,
                  color: AppColors.textTertiary,
                  height: 1.4,
                ),
              ),
            ] else if (_metrics!.recentQueries.isNotEmpty) ...[
              const SizedBox(height: 18),
              const Text(
                '최근 상담 로그',
                style: TextStyle(
                  fontWeight: FontWeight.w800,
                  fontSize: 15,
                  color: AppColors.textPrimary,
                ),
              ),
              const SizedBox(height: 8),
              Container(
                decoration: BoxDecoration(
                  color: Colors.white,
                  borderRadius: BorderRadius.circular(14),
                  border: Border.all(color: AppColors.borderGray),
                ),
                child: Column(
                  children: [
                    for (var i = 0;
                        i < _metrics!.recentQueries.take(10).length;
                        i++) ...[
                      if (i > 0) const Divider(height: 1),
                      ListTile(
                        dense: true,
                        contentPadding: const EdgeInsets.symmetric(
                          horizontal: 14,
                          vertical: 2,
                        ),
                        title: Text(
                          (_metrics!.recentQueries[i]['query'] ?? '').toString(),
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: const TextStyle(
                            fontSize: 13.5,
                            fontWeight: FontWeight.w600,
                            color: AppColors.textPrimary,
                          ),
                        ),
                        subtitle: Text(
                          '${_metrics!.recentQueries[i]['item'] ?? ''} · ${_metrics!.recentQueries[i]['disposal_category'] ?? ''} · ${_metrics!.recentQueries[i]['channel'] ?? 'chat'}',
                          style: const TextStyle(
                            fontSize: 12,
                            color: AppColors.textTertiary,
                          ),
                        ),
                      ),
                    ],
                  ],
                ),
              ),
            ],
          ],
        ],
      ),
    );
  }
}

class _SessionLogCard extends StatelessWidget {
  const _SessionLogCard({required this.session});

  final AdminSessionLog session;

  String _shortSessionId(String raw) {
    if (raw.startsWith('no-session-')) return '단건';
    return raw.length > 8 ? '#${raw.substring(0, 8)}' : '#$raw';
  }

  @override
  Widget build(BuildContext context) {
    final regionText =
        (session.region != null && session.region!.trim().isNotEmpty)
            ? '${session.region} · '
            : '';
    return Container(
      margin: const EdgeInsets.only(bottom: 10),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: AppColors.borderGray),
      ),
      child: Theme(
        data: Theme.of(context).copyWith(dividerColor: Colors.transparent),
        child: ExpansionTile(
          tilePadding: const EdgeInsets.symmetric(horizontal: 14, vertical: 4),
          childrenPadding: const EdgeInsets.fromLTRB(14, 0, 14, 12),
          title: Row(
            children: [
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 7, vertical: 2),
                decoration: BoxDecoration(
                  color: AppColors.primarySoft,
                  borderRadius: BorderRadius.circular(6),
                ),
                child: Text(
                  _shortSessionId(session.sessionId),
                  style: const TextStyle(
                    fontSize: 11,
                    fontWeight: FontWeight.w700,
                    color: AppColors.deepForest,
                  ),
                ),
              ),
              const SizedBox(width: 8),
              Expanded(
                child: Text(
                  session.firstQuery,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(
                    fontSize: 13.5,
                    fontWeight: FontWeight.w700,
                    color: AppColors.textPrimary,
                  ),
                ),
              ),
            ],
          ),
          subtitle: Padding(
            padding: const EdgeInsets.only(top: 5),
            child: Wrap(
              spacing: 8,
              runSpacing: 4,
              crossAxisAlignment: WrapCrossAlignment.center,
              children: [
                Text(
                  '$regionText질의 ${session.turnCount}건 · 평균 ${(session.avgElapsedMs / 1000).toStringAsFixed(2)}s',
                  style: const TextStyle(
                    fontSize: 12,
                    color: AppColors.textSecondary,
                  ),
                ),
                Container(
                  padding:
                      const EdgeInsets.symmetric(horizontal: 7, vertical: 2),
                  decoration: BoxDecoration(
                    color: AppColors.bgSubtle,
                    borderRadius: BorderRadius.circular(6),
                    border: Border.all(color: AppColors.borderGray),
                  ),
                  child: Text(
                    '예상 ₩${session.estCostKrw.toStringAsFixed(1)} (\$${session.estCostUsd.toStringAsFixed(4)})',
                    style: const TextStyle(
                      fontSize: 11.5,
                      fontWeight: FontWeight.w700,
                      color: AppColors.deepForest,
                    ),
                  ),
                ),
                if (session.fallbackCount > 0)
                  Container(
                    padding:
                        const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
                    decoration: BoxDecoration(
                      color: AppColors.dangerBg,
                      borderRadius: BorderRadius.circular(6),
                    ),
                    child: Text(
                      '폴백 ${session.fallbackCount}',
                      style: const TextStyle(
                        fontSize: 11,
                        fontWeight: FontWeight.w700,
                        color: AppColors.dangerText,
                      ),
                    ),
                  ),
              ],
            ),
          ),
          children: [
            const Divider(height: 12, color: AppColors.borderGray),
            for (var i = 0; i < session.turns.length; i++) ...[
              if (i > 0) const Divider(height: 14, color: AppColors.borderGray),
              _TurnRow(index: i + 1, turn: session.turns[i]),
            ],
          ],
        ),
      ),
    );
  }
}

class _TurnRow extends StatelessWidget {
  const _TurnRow({required this.index, required this.turn});

  final int index;
  final Map<String, dynamic> turn;

  @override
  Widget build(BuildContext context) {
    final elapsedSec =
        (((turn['elapsed_ms'] as num?)?.toDouble() ?? 0.0) / 1000)
            .toStringAsFixed(2);
    final costKrw =
        ((turn['est_cost_krw'] as num?)?.toDouble() ?? 0.0).toStringAsFixed(1);
    final isFallback = turn['is_fallback'] == true;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              '#$index',
              style: const TextStyle(
                fontSize: 12,
                fontWeight: FontWeight.w800,
                color: AppColors.seedGreen,
              ),
            ),
            const SizedBox(width: 6),
            Expanded(
              child: Text(
                (turn['query'] ?? '').toString(),
                style: const TextStyle(
                  fontSize: 13,
                  fontWeight: FontWeight.w600,
                  color: AppColors.textPrimary,
                ),
              ),
            ),
          ],
        ),
        const SizedBox(height: 3),
        Padding(
          padding: const EdgeInsets.only(left: 22),
          child: Text(
            '${turn['item'] ?? '-'} · ${turn['disposal_category'] ?? '-'} · ${turn['channel'] ?? 'chat'} · ${elapsedSec}s · ₩$costKrw${isFallback ? ' · 폴백' : ''}',
            style: TextStyle(
              fontSize: 11.5,
              color: isFallback
                  ? AppColors.dangerText
                  : AppColors.textTertiary,
            ),
          ),
        ),
      ],
    );
  }
}

class _MetricBox extends StatelessWidget {
  const _MetricBox({
    required this.label,
    required this.value,
    this.accent = false,
  });

  final String label;
  final String value;
  final bool accent;

  @override
  Widget build(BuildContext context) {
    return Container(
      width: 112,
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: accent ? AppColors.primarySoft : Colors.white,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(
          color: accent ? AppColors.primaryBorder : AppColors.borderGray,
        ),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            label,
            style: const TextStyle(
              fontSize: 11.5,
              fontWeight: FontWeight.w600,
              color: AppColors.textSecondary,
            ),
          ),
          const SizedBox(height: 6),
          Text(
            value,
            style: TextStyle(
              fontSize: 17,
              fontWeight: FontWeight.w800,
              color: accent ? AppColors.deepForest : AppColors.textPrimary,
            ),
          ),
        ],
      ),
    );
  }
}
