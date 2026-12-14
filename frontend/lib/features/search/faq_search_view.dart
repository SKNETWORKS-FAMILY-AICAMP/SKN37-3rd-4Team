import 'package:material_ui/material_ui.dart';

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
          padding: const EdgeInsets.all(12),
          child: TextField(
            controller: _queryController,
            onSubmitted: _search,
            decoration: InputDecoration(
              isDense: true,
              border: const OutlineInputBorder(),
              hintText: '자주 묻는 질문 검색 (예: 아이스팩)',
              suffixIcon: IconButton(
                onPressed: () => _search(_queryController.text),
                icon: const Icon(Icons.search),
              ),
            ),
          ),
        ),
        Expanded(
          child: _loading
              ? const Center(child: CircularProgressIndicator())
              : _faqs.isEmpty
                  ? const Center(child: Text('검색 결과가 없습니다.'))
                  : ListView.builder(
                      padding: const EdgeInsets.symmetric(horizontal: 12),
                      itemCount: _faqs.length,
                      itemBuilder: (context, idx) {
                        final faq = _faqs[idx];
                        return Card(
                          child: ExpansionTile(
                            title: Text(
                              faq.question,
                              style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w600),
                            ),
                            children: [
                              Padding(
                                padding: const EdgeInsets.fromLTRB(16, 0, 16, 12),
                                child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    Text(faq.answer),
                                    const SizedBox(height: 4),
                                    Text(
                                      '출처: ${faq.source}',
                                      style: const TextStyle(fontSize: 11, color: Colors.black54),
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
