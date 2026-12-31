import 'package:material_ui/material_ui.dart';

import '../../core/app_theme.dart';
import 'chat_controller.dart';

/// 챗봇 답변 카드 위젯 (당근 채팅 버블 스타일).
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
    return Container(
      margin: const EdgeInsets.only(bottom: 12, right: 24),
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: AppColors.bgSubtle,
        borderRadius: const BorderRadius.only(
          topLeft: Radius.circular(4),
          topRight: Radius.circular(18),
          bottomLeft: Radius.circular(18),
          bottomRight: Radius.circular(18),
        ),
        border: Border.all(color: AppColors.borderGray),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          if (ans != null) ...[
            Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  ans.item,
                  style: const TextStyle(
                    fontSize: 16,
                    fontWeight: FontWeight.w800,
                    color: AppColors.textPrimary,
                    height: 1.35,
                    letterSpacing: -0.25,
                  ),
                ),
                if (ans.disposalCategory.trim().isNotEmpty) ...[
                  const SizedBox(height: 6),
                  Container(
                    padding: const EdgeInsets.symmetric(
                      horizontal: 9,
                      vertical: 4,
                    ),
                    decoration: BoxDecoration(
                      color: AppColors.primarySoft,
                      borderRadius: BorderRadius.circular(8),
                    ),
                    child: Text(
                      ans.disposalCategory,
                      style: const TextStyle(
                        fontSize: 12,
                        fontWeight: FontWeight.w700,
                        color: AppColors.deepForest,
                        height: 1.35,
                      ),
                    ),
                  ),
                ],
              ],
            ),
            const SizedBox(height: 12),
            for (var i = 0; i < ans.steps.length; i++)
              Padding(
                padding: const EdgeInsets.only(bottom: 6),
                child: Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Container(
                      width: 20,
                      height: 20,
                      margin: const EdgeInsets.only(top: 1, right: 8),
                      decoration: const BoxDecoration(
                        color: AppColors.seedGreen,
                        shape: BoxShape.circle,
                      ),
                      alignment: Alignment.center,
                      child: Text(
                        '${i + 1}',
                        style: const TextStyle(
                          color: Colors.white,
                          fontSize: 11,
                          fontWeight: FontWeight.w700,
                        ),
                      ),
                    ),
                    Expanded(
                      child: Text(
                        ans.steps[i],
                        style: const TextStyle(
                          fontSize: 14,
                          height: 1.45,
                          color: AppColors.textPrimary,
                        ),
                      ),
                    ),
                  ],
                ),
              ),
            if (ans.warnings.isNotEmpty) ...[
              const SizedBox(height: 6),
              Container(
                width: double.infinity,
                padding: const EdgeInsets.all(10),
                decoration: BoxDecoration(
                  color: AppColors.dangerBg,
                  borderRadius: BorderRadius.circular(10),
                ),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    for (final w in ans.warnings)
                      Padding(
                        padding: const EdgeInsets.only(bottom: 2),
                        child: Text(
                          '• $w',
                          style: const TextStyle(
                            color: AppColors.dangerText,
                            fontSize: 12.5,
                            height: 1.4,
                          ),
                        ),
                      ),
                  ],
                ),
              ),
            ],
            if (ans.localOrFacilityNote != null &&
                ans.localOrFacilityNote!.trim().isNotEmpty) ...[
              const SizedBox(height: 8),
              Container(
                width: double.infinity,
                padding:
                    const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
                decoration: BoxDecoration(
                  color: AppColors.primarySoft,
                  borderRadius: BorderRadius.circular(10),
                ),
                child: Text(
                  ans.localOrFacilityNote!,
                  style: const TextStyle(
                    fontSize: 12.5,
                    color: AppColors.deepForest,
                    fontWeight: FontWeight.w600,
                  ),
                ),
              ),
            ],
            if (ans.citations.isNotEmpty)
              Theme(
                data: Theme.of(context)
                    .copyWith(dividerColor: Colors.transparent),
                child: ExpansionTile(
                  tilePadding: EdgeInsets.zero,
                  dense: true,
                  title: const Text(
                    '출처 및 검색 근거',
                    style: TextStyle(
                      fontSize: 12,
                      fontWeight: FontWeight.w600,
                      color: AppColors.textSecondary,
                    ),
                  ),
                  children: ans.citations
                      .map(
                        (c) => Align(
                          alignment: Alignment.centerLeft,
                          child: Padding(
                            padding: const EdgeInsets.only(bottom: 4),
                            child: Text(
                              '• ${c.title} (${c.docId})',
                              style: const TextStyle(
                                fontSize: 11.5,
                                color: AppColors.textTertiary,
                              ),
                            ),
                          ),
                        ),
                      )
                      .toList(),
                ),
              ),
          ] else
            Text(
              message.text,
              style: const TextStyle(
                fontSize: 14,
                height: 1.45,
                color: AppColors.textPrimary,
              ),
            ),
          const SizedBox(height: 8),
          const Divider(height: 1, color: AppColors.borderGray),
          const SizedBox(height: 6),
          Row(
            children: [
              const Text(
                '답변 평가',
                style: TextStyle(fontSize: 11.5, color: AppColors.textTertiary),
              ),
              const SizedBox(width: 8),
              ChoiceChip(
                label: const Text('도움 됨', style: TextStyle(fontSize: 11.5)),
                selected: message.feedbackRating == 'helpful',
                selectedColor: AppColors.primarySoft,
                backgroundColor: Colors.white,
                side: BorderSide(
                  color: message.feedbackRating == 'helpful'
                      ? AppColors.seedGreen
                      : AppColors.borderGray,
                ),
                onSelected: (_) => onFeedback('helpful'),
                visualDensity: VisualDensity.compact,
              ),
              const SizedBox(width: 6),
              ChoiceChip(
                label: const Text('도움 안 됨', style: TextStyle(fontSize: 11.5)),
                selected: message.feedbackRating == 'unhelpful',
                selectedColor: AppColors.dangerBg,
                backgroundColor: Colors.white,
                side: BorderSide(
                  color: message.feedbackRating == 'unhelpful'
                      ? AppColors.dangerText
                      : AppColors.borderGray,
                ),
                onSelected: (_) => onFeedback('unhelpful'),
                visualDensity: VisualDensity.compact,
              ),
            ],
          ),
        ],
      ),
    );
  }
}
