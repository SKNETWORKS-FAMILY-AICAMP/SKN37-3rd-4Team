import 'package:material_ui/material_ui.dart';

import '../../core/app_theme.dart';
import '../../core/recycle_api_client.dart';
import 'faq_search_view.dart';
import 'item_catalog_view.dart';
import 'recycle_marks_view.dart';

enum SearchSubTab { items, marks, faqs }

class SearchPage extends StatefulWidget {
  const SearchPage({
    super.key,
    required this.apiClient,
  });

  final RecycleApiClient apiClient;

  @override
  State<SearchPage> createState() => _SearchPageState();
}

class _SearchPageState extends State<SearchPage> {
  SearchSubTab _subTab = SearchSubTab.items;

  static const _tabs = [
    (SearchSubTab.items, '품목 검색'),
    (SearchSubTab.marks, '재활용 품목'),
    (SearchSubTab.faqs, 'Q&A'),
  ];

  @override
  Widget build(BuildContext context) {
    return Column(
      children: [
        Container(
          width: double.infinity,
          color: AppColors.bgCanvas,
          padding: const EdgeInsets.fromLTRB(16, 12, 16, 10),
          child: SingleChildScrollView(
            scrollDirection: Axis.horizontal,
            child: Row(
              children: _tabs.map((entry) {
                final (tab, label) = entry;
                final selected = _subTab == tab;
                return Padding(
                  padding: const EdgeInsets.only(right: 8),
                  child: InkWell(
                    borderRadius: BorderRadius.circular(20),
                    onTap: () => setState(() => _subTab = tab),
                    child: AnimatedContainer(
                      duration: const Duration(milliseconds: 160),
                      padding: const EdgeInsets.symmetric(
                        horizontal: 14,
                        vertical: 8,
                      ),
                      decoration: BoxDecoration(
                        color:
                            selected ? AppColors.textPrimary : AppColors.bgInput,
                        borderRadius: BorderRadius.circular(20),
                      ),
                      child: Text(
                        label,
                        style: TextStyle(
                          fontSize: 13.5,
                          fontWeight:
                              selected ? FontWeight.w700 : FontWeight.w600,
                          color: selected
                              ? Colors.white
                              : AppColors.textSecondary,
                        ),
                      ),
                    ),
                  ),
                );
              }).toList(),
            ),
          ),
        ),
        const Divider(height: 1, thickness: 1, color: AppColors.borderGray),
        Expanded(
          child: switch (_subTab) {
            SearchSubTab.items => ItemCatalogView(apiClient: widget.apiClient),
            SearchSubTab.marks => RecycleMarksView(apiClient: widget.apiClient),
            SearchSubTab.faqs => FaqSearchView(apiClient: widget.apiClient),
          },
        ),
      ],
    );
  }
}
