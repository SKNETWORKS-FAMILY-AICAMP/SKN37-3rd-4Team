import 'package:material_ui/material_ui.dart';

import '../../core/app_theme.dart';
import 'chat_controller.dart';

/// 챗봇 답변 카드 위젯.
class AssistantResponseCard extends StatelessWidget {
  const AssistantResponseCard({
    super.key,
    required this.message,
    required this.onFeedback,
  });

  final UiChatMessage message;
  final void Function(String rating) onFeedback;

  @override
  Widget build(BuildContext context) {
    final ans = message.answer;
    return Card(
      margin: const EdgeInsets.only(bottom: 10, right: 20),
      color: AppColors.softSlateBg,
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            if (ans != null) ...[
              Text(
                '${ans.item} · ${ans.disposalCategory}',
                style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w700),
              ),
              const SizedBox(height: 6),
              for (var i = 0; i < ans.steps.length; i++)
                Padding(
                  padding: const EdgeInsets.only(bottom: 4),
                  child: Text('${i + 1}. ${ans.steps[i]}'),
                ),
              if (ans.warnings.isNotEmpty) ...[
                const SizedBox(height: 4),
                for (final w in ans.warnings)
                  Text('• $w', style: const TextStyle(color: AppColors.dangerText)),
              ],
              if (ans.localOrFacilityNote != null &&
                  ans.localOrFacilityNote!.trim().isNotEmpty) ...[
                const SizedBox(height: 6),
                Text(
                  ans.localOrFacilityNote!,
                  style: const TextStyle(fontSize: 12, color: AppColors.seedGreen),
                ),
              ],
              if (ans.citations.isNotEmpty)
                ExpansionTile(
                  tilePadding: EdgeInsets.zero,
                  dense: true,
                  title: const Text('출처 및 검색 근거', style: TextStyle(fontSize: 12)),
                  children: ans.citations
                      .map(
                        (c) => Align(
                          alignment: Alignment.centerLeft,
                          child: Padding(
                            padding: const EdgeInsets.only(bottom: 4),
                            child: Text(
                              '• ${c.title} (${c.docId})',
                              style: const TextStyle(fontSize: 11),
                            ),
                          ),
                        ),
                      )
                      .toList(),
                ),
            ] else
              Text(message.text),
            const SizedBox(height: 6),
            Row(
              children: [
                const Text('답변 평가: ', style: TextStyle(fontSize: 11, color: Colors.black54)),
                ChoiceChip(
                  label: const Text('도움 됨', style: TextStyle(fontSize: 11)),
                  selected: message.feedbackRating == 'helpful',
                  onSelected: (_) => onFeedback('helpful'),
                  visualDensity: VisualDensity.compact,
                ),
                const SizedBox(width: 6),
                ChoiceChip(
                  label: const Text('도움 안 됨', style: TextStyle(fontSize: 11)),
                  selected: message.feedbackRating == 'unhelpful',
                  onSelected: (_) => onFeedback('unhelpful'),
                  visualDensity: VisualDensity.compact,
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }
}
