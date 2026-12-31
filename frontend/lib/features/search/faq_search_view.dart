import 'package:material_ui/material_ui.dart';

import '../../core/app_theme.dart';
import '../../core/recycle_api_client.dart';

/// 자주 묻는 질문(FAQ) 검색 화면.
class FaqSearchView extends StatefulWidget {
  const FaqSearchView({super.key, required this.apiClient});

  final RecycleApiClient apiClient;

  @override
  State<FaqSearchView> createState() => _FaqSearchViewState();
}

class _FaqSearchViewState extends State<FaqSearchView> {
  final TextEditingController _queryController = TextEditingController();
  List<FaqItem> _faqs = [];
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    _search('');
  }

  @override
  void dispose() {
    _queryController.dispose();
    super.dispose();
  }

  Future<void> _search(String q) async {
    setState(() => _loading = true);
    try {
      final res = await widget.apiClient.fetchFaqs(query: q);
      if (!mounted) return;
      setState(() {
        _faqs = res;
        _loading = false;
      });
    } catch (_) {
      if (!mounted) return;
      setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Column(
      children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 14, 16, 10),
          child: TextField(
            controller: _queryController,
            onSubmitted: _search,
            decoration: InputDecoration(
              isDense: true,
              hintText: '자주 묻는 질문 검색 (예: 아이스팩)',
              prefixIcon: const Icon(
                Icons.search_rounded,
                size: 20,
                color: AppColors.textTertiary,
              ),
              suffixIcon: IconButton(
                onPressed: () => _search(_queryController.text),
                icon: const Icon(
                  Icons.arrow_forward_rounded,
                  size: 18,
                  color: AppColors.seedGreen,
                ),
              ),
            ),
          ),
        ),
        Expanded(
          child: _loading
              ? const Center(
                  child: CircularProgressIndicator(color: AppColors.seedGreen),
                )
              : _faqs.isEmpty
                  ? const Center(
                      child: Text(
                        '검색 결과가 없습니다.',
                        style: TextStyle(color: AppColors.textTertiary),
                      ),
                    )
                  : ListView.separated(
                      padding: const EdgeInsets.fromLTRB(16, 2, 16, 20),
                      itemCount: _faqs.length,
                      separatorBuilder: (_, _) => const Divider(height: 1),
                      itemBuilder: (context, idx) {
                        final faq = _faqs[idx];
                        return Theme(
                          data: Theme.of(context)
                              .copyWith(dividerColor: Colors.transparent),
                          child: ExpansionTile(
                            tilePadding: const EdgeInsets.symmetric(
                              horizontal: 4,
                              vertical: 2,
                            ),
                            childrenPadding: const EdgeInsets.fromLTRB(
                              4,
                              0,
                              4,
                              14,
                            ),
                            leading: Container(
                              width: 26,
                              height: 26,
                              decoration: BoxDecoration(
                                color: AppColors.primarySoft,
                                borderRadius: BorderRadius.circular(8),
                              ),
                              alignment: Alignment.center,
                              child: const Text(
                                'Q',
                                style: TextStyle(
                                  fontSize: 13,
                                  fontWeight: FontWeight.w800,
                                  color: AppColors.seedGreen,
                                ),
                              ),
                            ),
                            title: Text(
                              faq.question,
                              style: const TextStyle(
                                fontSize: 14.5,
                                fontWeight: FontWeight.w600,
                                color: AppColors.textPrimary,
                              ),
                            ),
                            children: [
                              Container(
                                width: double.infinity,
                                padding: const EdgeInsets.all(14),
                                decoration: BoxDecoration(
                                  color: AppColors.bgSubtle,
                                  borderRadius: BorderRadius.circular(12),
                                ),
                                child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    Text(
                                      faq.answer,
                                      style: const TextStyle(
                                        fontSize: 14,
                                        height: 1.5,
                                        color: AppColors.textPrimary,
                                      ),
                                    ),
                                    const SizedBox(height: 8),
                                    Text(
                                      '출처: ${faq.source}',
                                      style: const TextStyle(
                                        fontSize: 11.5,
                                        color: AppColors.textTertiary,
                                      ),
                                    ),
                                  ],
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
