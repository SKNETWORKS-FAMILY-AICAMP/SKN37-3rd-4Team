import 'dart:math';

import 'package:material_ui/material_ui.dart';

class ChatEasterEggResult {
  const ChatEasterEggResult({
    required this.type,
    required this.answer,
  });

  final String type;
  final String answer;
}

const _creditsTriggers = [
  '/팀원',
  '/credits',
  '/크레딧',
  '/제작진',
  '만든 사람',
  '누가 만들었',
];
const _sirenKeywords = [
  '시체',
  '시신',
  '살인',
  '사체',
  '마약',
  '대마초',
  '필로폰',
  '폭탄',
  '권총',
  '총기',
  '대포통장',
  '불법투기',
  '불법 투기',
  '불법소각',
  '불법 소각',
  '몰래 버려',
  '몰래 버리',
  '몰래 버릴',
];
final _fineRe = RegExp(
  r'(?:무단\s*투기|몰래\s*버리|그냥\s*태우|불법\s*매립|과태료|벌금).*(?:얼마|어떻게|돼|되나|내|물|받|기준)|과태료\s*얼마|무단\s*투기\s*벌금|몰래\s*버리면',
);
final _comfortRe = RegExp(
  r'(?:나\s*자신|내\s*자신|내\s*인생|멘탈|우울|슬픔|스트레스|기억|추억|미련|과제|시험|출근|회사|직장|전남친|전여친|전\s*애인|헤어진).*(?:버리|버려|분리배출|분리수거|처분)|(?:마음|감정)\s*어떻게\s*버려',
);

ChatEasterEggResult? detectChatEasterEgg(String question) {
  final text = question.trim();
  if (text.isEmpty) return null;
  final lower = text.toLowerCase();

  if (_creditsTriggers.any((tok) => lower.contains(tok))) {
    return const ChatEasterEggResult(
      type: 'credits',
      answer: '🎬 Re:Cycle All 제작진 (SKN37-3-4팀)',
    );
  }
  if (_fineRe.hasMatch(text)) {
    return const ChatEasterEggResult(
      type: 'fine',
      answer: '💸 가상 과태료 고지서 발급 (폐기물관리법 기준)',
    );
  }
  if (_sirenKeywords.any((kw) => text.contains(kw))) {
    return const ChatEasterEggResult(
      type: 'siren',
      answer: '🚨 삐뽀삐뽀! 긴급 경보 발령 — 환경보안관 출동!',
    );
  }
  if (_comfortRe.hasMatch(text)) {
    return const ChatEasterEggResult(
      type: 'comfort',
      answer: '💚 마음의 짐은 분리배출 대상이 아니에요.',
    );
  }
  return null;
}

class EasterEggChatCard extends StatelessWidget {
  const EasterEggChatCard({super.key, required this.eggType});

  final String eggType;

  @override
  Widget build(BuildContext context) {
    if (eggType == 'siren') {
      return Card(
        color: const Color(0xFFFFF1F2),
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(14),
          side: const BorderSide(color: Color(0xFFEF4444), width: 1.5),
        ),
        child: const Padding(
          padding: EdgeInsets.all(14),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text('🚨 SIREN ALERT · 신고 접수(?) 완료',
                  style: TextStyle(fontSize: 11, fontWeight: FontWeight.w700, color: Color(0xFFB91C1C))),
              SizedBox(height: 4),
              Text('삐뽀삐뽀! 환경보안관 긴급 출동!',
                  style: TextStyle(fontSize: 15, fontWeight: FontWeight.w800, color: Color(0xFF991B1B))),
              SizedBox(height: 6),
              Text(
                '의심 물품 또는 불법 투기·소각 정황이 감지되어 관할 본부에 접수되었습니다!\n'
                '※ 실제로 경찰에 신고되진 않았습니다 😅 (안심하세요! 단, 불법 투기는 금물입니다)',
                style: TextStyle(fontSize: 13),
              ),
            ],
          ),
        ),
      );
    }
    if (eggType == 'comfort') {
      return Card(
        color: const Color(0xFFECFDF5),
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(14),
          side: const BorderSide(color: Color(0xFF10B981), width: 1.5),
        ),
        child: const Padding(
          padding: EdgeInsets.all(14),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text('💚 마음 분리수거함',
                  style: TextStyle(fontSize: 11, fontWeight: FontWeight.w700, color: Color(0xFF047857))),
              SizedBox(height: 4),
              Text('소중한 마음은 버릴 수 없어요',
                  style: TextStyle(fontSize: 15, fontWeight: FontWeight.w800, color: Color(0xFF065F46))),
              SizedBox(height: 6),
              Text(
                '지친 멘탈과 지난 추억은 종량제봉투에도 재활용함에도 들어가지 않습니다.\n'
                '오늘 하루도 잘 버텨낸 나 자신에게 수고했다고 말해 주세요 🌿',
                style: TextStyle(fontSize: 13),
              ),
            ],
          ),
        ),
      );
    }
    if (eggType == 'fine') {
      return Card(
        color: const Color(0xFFFFFBEB),
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(14),
          side: const BorderSide(color: Color(0xFFF59E0B), width: 1.5),
        ),
        child: const Padding(
          padding: EdgeInsets.all(14),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text('🧾 VIRTUAL PENALTY TICKET',
                  style: TextStyle(fontSize: 11, fontWeight: FontWeight.w700, color: Color(0xFFB45309))),
              SizedBox(height: 4),
              Text('💸 가상 과태료 고지서 발급',
                  style: TextStyle(fontSize: 15, fontWeight: FontWeight.w800)),
              SizedBox(height: 8),
              Text('• 담배꽁초·휴지 무단투기: 50,000원'),
              Text('• 비닐봉투·보관기구 투기: 200,000원'),
              Text('• 차량·손수레 이용 투기: 500,000원'),
              Text('• 사업활동 폐기물 투기·소각: 1,000,000원'),
              SizedBox(height: 6),
              Text('출처: 환경부 분리배출 가이드라인 26쪽 · 지갑을 위해 정석 분리배출 하세요 ♻️',
                  style: TextStyle(fontSize: 11, color: Colors.black54)),
            ],
          ),
        ),
      );
    }
    return Card(
      color: const Color(0xFFF0FDF4),
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(14),
        side: const BorderSide(color: Color(0xFF2F6B57), width: 1.5),
      ),
      child: const Padding(
        padding: EdgeInsets.all(14),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text('🎬 SPECIAL THANKS · SKN37-3-4팀',
                style: TextStyle(fontSize: 11, fontWeight: FontWeight.w700, color: Color(0xFF2F6B57))),
            SizedBox(height: 4),
            Text('♻ Re:Cycle All 만든 사람들',
                style: TextStyle(fontSize: 15, fontWeight: FontWeight.w800)),
            SizedBox(height: 8),
            Text('• 이재현 (팀장): 아키텍처 · FastAPI 백엔드 API · 응답 최적화 · GitHub 관리'),
            Text('• 이승훈: 데이터 수집 및 전처리 · 리드미 작성'),
            Text('• 국경민: UI 담당 (Streamlit 모바일형 시안 제작)'),
            Text('• 강유나: 분리배출 마크·Q&A 전처리·적재 · 마크 되묻기 구현'),
            Text('• 김성환: UI 담당 (Re:Cycle All) · 백엔드-프론트엔드 연결'),
          ],
        ),
      ),
    );
  }
}

class EasterEggQuizDialog extends StatefulWidget {
  const EasterEggQuizDialog({super.key});

  @override
  State<EasterEggQuizDialog> createState() => _EasterEggQuizDialogState();
}

class _EasterEggQuizDialogState extends State<EasterEggQuizDialog> {
  static const _categories = [
    '♻️ 재활용',
    '🗑️ 종량제봉투',
    '📦 전용수거함·별도수거',
    '🛋️ 대형·특수마대',
  ];

  static const _bank = [
    ('영수증 (감열지)', '🗑️ 종량제봉투', '감열지 영수증은 재활용이 안 되므로 종량제봉투에 버립니다.'),
    ('내용물을 비운 투명 생수 페트병 (라벨 제거)', '♻️ 재활용', '라벨을 떼고 헹궈 압착한 뒤 무색페트 전용함에 배출합니다.'),
    ('양념이 깊게 밴 배달 플라스틱 용기', '🗑️ 종량제봉투', '오염이 제거되지 않는 플라스틱 용기는 종량제봉투에 버립니다.'),
    ('다 쓴 폐건전지 · 보조배터리', '📦 전용수거함·별도수거', '단자 절연 후 주민센터·아파트 전용수거함에 넣습니다.'),
    ('먹다 남은 폐의약품', '📦 전용수거함·별도수거', '하수구·일반쓰레기가 아닌 약국·보건소 전용수거함에 버립니다.'),
    ('사용한 알루미늄 호일', '🗑️ 종량제봉투', '알루미늄 호일은 캔류 재활용 대상이 아니므로 종량제봉투에 버립니다.'),
    ('다 마신 우유팩 · 멸균팩 (헹궈 말림)', '📦 전용수거함·별도수거', '일반 종이류가 아닌 종이팩 전용수거함으로 분리 배출합니다.'),
    ('고장 난 3인용 소파', '🛋️ 대형·특수마대', '대형폐기물은 관할 지자체 신고 후 수수료 스티커를 붙여 배출합니다.'),
    ('치킨 닭뼈 · 소뼈 · 조개껍데기', '🗑️ 종량제봉투', '딱딱한 뼈와 패각류는 음식물쓰레기가 아닌 종량제봉투에 배출합니다.'),
    ('고양이 모래 (광물성 벤토나이트)', '🛋️ 대형·특수마대', '타지 않는 불연성 폐기물이므로 특수규격마대 기준으로 처리합니다.'),
  ];

  late final List<(String, String, String)> _questions;
  int _index = 0;
  int _score = 0;
  int _correct = 0;
  int _combo = 0;
  String? _feedback;

  @override
  void initState() {
    super.initState();
    _questions = List.of(_bank)..shuffle(Random());
  }

  void _answer(String choice) {
    final (_, ans, exp) = _questions[_index];
    final ok = choice == ans;
    setState(() {
      if (ok) {
        _correct++;
        _combo++;
        _score += 100 + (_combo * 20);
        _feedback = '✅ 정답! $exp';
      } else {
        _combo = 0;
        _feedback = '❌ 오답! 정답은 "$ans" — $exp';
      }
      if (_index + 1 < _questions.length) {
        _index++;
      } else {
        _index = _questions.length;
      }
    });
  }

  @override
  Widget build(BuildContext context) {
    final finished = _index >= _questions.length;
    return AlertDialog(
      title: const Text('🎮 히든 분리배출 챌린지'),
      content: SizedBox(
        width: 360,
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text('점수: $_score · 정답: $_correct/${_questions.length} · 콤보: $_combo',
                style: const TextStyle(fontSize: 12, color: Colors.black54)),
            const SizedBox(height: 10),
            if (_feedback != null) ...[
              Container(
                padding: const EdgeInsets.all(10),
                decoration: BoxDecoration(
                  color: const Color(0xFFF0FDF4),
                  borderRadius: BorderRadius.circular(8),
                ),
                child: Text(_feedback!, style: const TextStyle(fontSize: 12)),
              ),
              const SizedBox(height: 10),
            ],
            if (!finished) ...[
              Text('Q${_index + 1}. ${_questions[_index].$1}',
                  style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w700)),
              const SizedBox(height: 10),
              for (final cat in _categories)
                Padding(
                  padding: const EdgeInsets.only(bottom: 6),
                  child: OutlinedButton(
                    onPressed: () => _answer(cat),
                    child: Text(cat),
                  ),
                ),
            ] else
              const Padding(
                padding: EdgeInsets.symmetric(vertical: 12),
                child: Text('🎉 10문제 모두 완료했습니다! 분리배출 마스터 등극!',
                    style: TextStyle(fontWeight: FontWeight.w700)),
              ),
          ],
        ),
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.of(context).pop(),
          child: const Text('닫기'),
        ),
      ],
    );
  }
}
