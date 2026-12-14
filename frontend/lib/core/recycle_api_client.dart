import 'dart:async';
import 'dart:convert';

import 'package:http/http.dart' as http;

import 'api_config.dart';

class BackendHealth {
  const BackendHealth({
    required this.isHealthy,
    required this.databaseOk,
    required this.chromaOk,
    required this.collectionCount,
    this.errorMessage,
  });

  final bool isHealthy;
  final bool databaseOk;
  final bool chromaOk;
  final int collectionCount;
  final String? errorMessage;
}

class CitationItem {
  const CitationItem({
    required this.docId,
    required this.title,
    required this.sourceType,
  });

  factory CitationItem.fromJson(Map<String, dynamic> json) {
    return CitationItem(
      docId: (json['doc_id'] ?? '').toString(),
      title: (json['title'] ?? '').toString(),
      sourceType: (json['source_type'] ?? '').toString(),
    );
  }

  final String docId;
  final String title;
  final String sourceType;
}

class DisposalAnswer {
  const DisposalAnswer({
    required this.item,
    required this.disposalCategory,
    required this.steps,
    required this.warnings,
    required this.citations,
    required this.isFallback,
    this.localOrFacilityNote,
  });

  factory DisposalAnswer.fromJson(Map<String, dynamic> json) {
    return DisposalAnswer(
      item: (json['item'] ?? '').toString(),
      disposalCategory: (json['disposal_category'] ?? '').toString(),
      steps: ((json['steps'] as List?) ?? const []).map((e) => e.toString()).toList(),
      warnings: ((json['warnings'] as List?) ?? const []).map((e) => e.toString()).toList(),
      localOrFacilityNote: json['local_or_facility_note']?.toString(),
      citations: ((json['citations'] as List?) ?? const [])
          .whereType<Map>()
          .map((e) => CitationItem.fromJson(Map<String, dynamic>.from(e)))
          .toList(),
      isFallback: json['is_fallback'] == true,
    );
  }

  final String item;
  final String disposalCategory;
  final List<String> steps;
  final List<String> warnings;
  final String? localOrFacilityNote;
  final List<CitationItem> citations;
  final bool isFallback;
}

class SseChatEvent {
  const SseChatEvent({
    this.statusLabel,
    this.answer,
    this.errorDetail,
  });

  final String? statusLabel;
  final DisposalAnswer? answer;
  final String? errorDetail;
}

class RecycleApiClient {
  RecycleApiClient({
    http.Client? client,
    String? baseUrl,
  })  : _client = client ?? http.Client(),
        baseUrl = (baseUrl ?? resolveApiBaseUrl()).replaceAll(RegExp(r'/+$'), '');

  final http.Client _client;
  final String baseUrl;

  Future<BackendHealth> checkHealth() async {
    try {
      final healthResp = await _client
          .get(Uri.parse('$baseUrl/health'))
          .timeout(const Duration(seconds: 5));
      if (healthResp.statusCode != 200) {
        return BackendHealth(
          isHealthy: false,
          databaseOk: false,
          chromaOk: false,
          collectionCount: 0,
          errorMessage: 'HTTP ${healthResp.statusCode}',
        );
      }

      final readyResp = await _client
          .get(Uri.parse('$baseUrl/ready'))
          .timeout(const Duration(seconds: 5));
      if (readyResp.statusCode == 200) {
        final data = jsonDecode(utf8.decode(readyResp.bodyBytes)) as Map<String, dynamic>;
        final checks = (data['checks'] as Map?)?.cast<String, dynamic>() ?? const {};
        final dbCheck = (checks['database'] as Map?)?.cast<String, dynamic>() ?? const {};
        final chromaCheck = (checks['chroma'] as Map?)?.cast<String, dynamic>() ?? const {};
        final chromaCount = chromaCheck['doc_count'] ?? data['chroma_count'];
        return BackendHealth(
          isHealthy: data['status'] == 'ready',
          databaseOk: dbCheck['ok'] == true || data['database_ok'] == true,
          chromaOk: chromaCheck['ok'] == true || data['chroma_ok'] == true,
          collectionCount: chromaCount is num ? chromaCount.toInt() : 0,
        );
      }

      return const BackendHealth(
        isHealthy: true,
        databaseOk: false,
        chromaOk: false,
        collectionCount: 0,
        errorMessage: 'Readiness check pending',
      );
    } catch (error) {
      return BackendHealth(
        isHealthy: false,
        databaseOk: false,
        chromaOk: false,
        collectionCount: 0,
        errorMessage: error.toString(),
      );
    }
  }

  Stream<SseChatEvent> streamChat({
    required String query,
    String? region,
    String? sessionId,
    String lang = 'auto',
    List<Map<String, String>> history = const [],
  }) async* {
    final request = http.Request('POST', Uri.parse('$baseUrl/chat/stream'))
      ..headers['Content-Type'] = 'application/json'
      ..headers['Accept'] = 'text/event-stream'
      ..body = jsonEncode({
        'query': query,
        if (region != null && region.trim().isNotEmpty) 'region': region.trim(),
        if (sessionId != null && sessionId.trim().isNotEmpty) 'session_id': sessionId.trim(),
        'lang': lang,
        'history': history,
      });

    final streamed = await _client.send(request).timeout(const Duration(seconds: 60));
    if (streamed.statusCode >= 400) {
      final errBody = await streamed.stream.bytesToString();
      throw Exception('API 요청 실패 (${streamed.statusCode}): $errBody');
    }

    var currentEvent = '';
    final lines = streamed.stream
        .transform(utf8.decoder)
        .transform(const LineSplitter());

    await for (final rawLine in lines) {
      final line = rawLine.trim();
      if (line.isEmpty) {
        currentEvent = '';
        continue;
      }
      if (line.startsWith('event:')) {
        currentEvent = line.substring(6).trim();
      } else if (line.startsWith('data:')) {
        final payloadText = line.substring(5).trim();
        if (payloadText.isEmpty) continue;
        final payload = jsonDecode(payloadText) as Map<String, dynamic>;
        if (currentEvent == 'status') {
          var label = (payload['label'] ?? '').toString().trim();
          if (payload['node'] == 'retrieve_docs' && payload['doc_count'] != null) {
            label = '$label (${payload['doc_count']}건)';
          }
          if (label.isNotEmpty) {
            yield SseChatEvent(statusLabel: label);
          }
        } else if (currentEvent == 'answer') {
          yield SseChatEvent(answer: DisposalAnswer.fromJson(payload));
        } else if (currentEvent == 'error') {
          yield SseChatEvent(
            errorDetail: (payload['detail'] ?? '스트리밍 오류가 발생했습니다.').toString(),
          );
        }
      }
    }
  }
}
