import 'package:material_ui/material_ui.dart';

import '../../core/location_service.dart';
import '../../core/recycle_api_client.dart';
import 'faq_search_view.dart';
import 'item_catalog_view.dart';
import 'nearby_places_view.dart';
import 'recycle_marks_view.dart';

enum SearchSubTab { items, marks, faqs, nearby }

class SearchPage extends StatefulWidget {
  const SearchPage({
    super.key,
    required this.apiClient,
    required this.region,
    this.locationFetcher,
  });

  final RecycleApiClient apiClient;
  final RegionSelection region;
  final GpsLocationFetcher? locationFetcher;

  @override
  State<SearchPage> createState() => _SearchPageState();
}

class _SearchPageState extends State<SearchPage> {
  SearchSubTab _subTab = SearchSubTab.items;

  @override
  Widget build(BuildContext context) {
    return Column(
      children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(12, 8, 12, 6),
          child: SingleChildScrollView(
            scrollDirection: Axis.horizontal,
            child: SegmentedButton<SearchSubTab>(
              segments: const [
                ButtonSegment(value: SearchSubTab.items, label: Text('품목 검색')),
                ButtonSegment(value: SearchSubTab.marks, label: Text('재활용 품목')),
                ButtonSegment(value: SearchSubTab.faqs, label: Text('Q&A')),
                ButtonSegment(value: SearchSubTab.nearby, label: Text('수거 장소')),
              ],
              selected: {_subTab},
              onSelectionChanged: (sel) => setState(() => _subTab = sel.first),
            ),
          ),
        ),
        Expanded(
          child: switch (_subTab) {
            SearchSubTab.items => ItemCatalogView(apiClient: widget.apiClient),
            SearchSubTab.marks => RecycleMarksView(apiClient: widget.apiClient),
            SearchSubTab.faqs => FaqSearchView(apiClient: widget.apiClient),
            SearchSubTab.nearby => NearbyPlacesView(
                apiClient: widget.apiClient,
                region: widget.region,
                locationFetcher: widget.locationFetcher,
              ),
          },
        ),
      ],
    );
  }
}
