"""숨은 이스터에그 모음: 분리배출 10초 챌린지 + 챗봇 히든 이벤트 4종."""

from __future__ import annotations

import random
import re
from html import escape
from time import perf_counter

import streamlit as st

import data_loader as dl

_CREDITS_TRIGGERS = ("/팀원", "/credits", "/크레딧", "/제작진", "만든 사람", "누가 만들었")
_FINE_RE = re.compile(
    r"(?:무단\s*투기|몰래\s*버리|그냥\s*태우|불법\s*매립|과태료|벌금).*(?:얼마|어떻게|돼|되나|내|물|받|기준)"
    r"|과태료\s*얼마|무단\s*투기\s*벌금|몰래\s*버리면"
)
_SIREN_KEYWORDS = (
    "시체", "시신", "살인", "사체", "마약", "대마초", "필로폰",
    "폭탄", "권총", "총기", "대포통장", "불법투기", "불법 투기",
    "불법소각", "불법 소각", "몰래 버려", "몰래 버리", "몰래 버릴",
)
_COMFORT_RE = re.compile(
    r"(?:나\s*자신|내\s*자신|내\s*인생|멘탈|우울|슬픔|스트레스|기억|추억|미련|과제|시험|출근|회사|직장|전남친|전여친|전\s*애인|헤어진)"
    r".*(?:버리|버려|분리배출|분리수거|처분)"
    r"|(?:마음|감정)\s*어떻게\s*버려"
)


def detect_chat_easter_egg(question: str) -> dict | None:
    """챗봇 입력에서 4종의 히든 이스터에그(크레딧·과태료·사이렌·위로)를 판별합니다."""
    text = (question or "").strip()
    if not text:
        return None
    lower = text.casefold()

    if any(tok in lower for tok in _CREDITS_TRIGGERS):
        return {
            "easter_egg": "credits",
            "answer": (
                "🎬 Re:Cycle All 제작진 (SKN37-3-4팀)\n\n"
                "- 이재현 (팀장): 아키텍처·FastAPI 백엔드 API 설계, MCP 응답 최적화, GitHub 관리\n"
                "- 이승훈: 데이터 수집·전처리, 리드미 작성\n"
                "- 국경민: UI 담당 (Streamlit 모바일형 시안)\n"
                "- 강유나: 분리배출 마크·Q&A 사례집 데이터 수집·전처리·적재, 마크 재질 되묻기\n"
                "- 김성환: UI 담당 및 백엔드·프론트엔드 연결"
            ),
            "status": "answered",
        }

    if _FINE_RE.search(text):
        return {
            "easter_egg": "fine",
            "answer": (
                "💸 가상 과태료 고지서 발급 (폐기물관리법 기준)\n\n"
                "- 담배꽁초·휴지 등 무단투기: 5만 원\n"
                "- 비닐봉투·간이보관기구 투기: 20만 원\n"
                "- 차량·손수레 등 운반장비 투기: 50만 원\n"
                "- 사업활동 폐기물 투기·매립·소각: 100만 원\n\n"
                "지갑을 지키는 가장 확실한 방법은 올바른 분리배출입니다!"
            ),
            "status": "answered",
            "citations": [{"title": "환경부 분리배출 가이드라인 (과태료 부과기준 26쪽)", "doc_id": "ENV_PDF_P26", "source_type": "easter_egg"}],
        }

    if any(kw in text for kw in _SIREN_KEYWORDS):
        return {
            "easter_egg": "siren",
            "answer": (
                "🚨 삐뽀삐뽀! 긴급 경보 발령 — 환경보안관 출동!\n\n"
                "의심 물품 또는 불법 투기·소각 정황이 감지되어 관할 환경보안관에게 긴급 접수되었습니다!\n"
                "(※ 장난입니다 😅 실제로 경찰에 신고되진 않았어요. 범죄·불법 투기는 절대 안 됩니다!)"
            ),
            "status": "answered",
        }

    if _COMFORT_RE.search(text):
        return {
            "easter_egg": "comfort",
            "answer": (
                "💚 마음의 짐은 분리배출 대상이 아니에요.\n\n"
                "지친 멘탈과 지나간 추억은 종량제봉투에도 재활용함에도 들어가지 않습니다. "
                "오늘 하루도 여기까지 버텨낸 것만으로도 정말 수고 많으셨어요!\n"
                "(※ 혹시 전 연인이 두고 간 실물 물건을 버리시려는 거라면 품목명을 알려주세요 😉)"
            ),
            "status": "answered",
        }

    return None


def render_chat_easter_egg(message: dict) -> bool:
    """히든 이스터에그 응답이면 전용 스타일 카드로 렌더링합니다."""
    egg = message.get("easter_egg")
    if egg == "siren":
        st.markdown(
            '<div class="egg-card egg-siren-card">'
            '<div class="egg-badge">🚨 SIREN ALERT · 신고 접수(?) 완료</div>'
            '<div class="egg-title">삐뽀삐뽀! 환경보안관 긴급 출동!</div>'
            '<p class="egg-body">의심 물품 또는 불법 투기·소각 정황이 감지되어 관할 본부에 접수되었습니다!<br>'
            '<span class="egg-sub">※ 실제로 경찰에 신고되진 않았습니다 😅 (안심하세요! 단, 불법 투기는 금물입니다)</span></p>'
            '</div>',
            unsafe_allow_html=True,
        )
        return True

    if egg == "comfort":
        st.markdown(
            '<div class="egg-card egg-comfort-card">'
            '<div class="egg-badge">💚 마음 분리수거함</div>'
            '<div class="egg-title">소중한 마음은 버릴 수 없어요</div>'
            '<p class="egg-body">지친 멘탈과 지난 추억은 종량제봉투에도 재활용함에도 들어가지 않습니다.<br>'
            '오늘 하루도 잘 버텨낸 나 자신에게 수고했다고 말해 주세요 🌿<br>'
            '<span class="egg-sub">※ 혹시 두고 간 실물(텀블러·옷 등)을 버리시려면 물건 이름을 입력해 주세요!</span></p>'
            '</div>',
            unsafe_allow_html=True,
        )
        return True

    if egg == "fine":
        st.markdown(
            '<div class="egg-card egg-fine-card">'
            '<div class="egg-badge">🧾 VIRTUAL PENALTY TICKET</div>'
            '<div class="egg-title">💸 가상 과태료 고지서 발급</div>'
            '<div class="egg-ticket-rows">'
            '<div><span>담배꽁초·휴지 무단투기</span><strong>50,000원</strong></div>'
            '<div><span>비닐봉투·보관기구 투기</span><strong>200,000원</strong></div>'
            '<div><span>차량·손수레 이용 투기</span><strong>500,000원</strong></div>'
            '<div><span>사업활동 폐기물 투기·소각</span><strong>1,000,000원</strong></div>'
            '</div>'
            '<p class="egg-sub">출처: 환경부 분리배출 가이드라인 26쪽 · 지갑을 위해 정석 분리배출 하세요 ♻️</p>'
            '</div>',
            unsafe_allow_html=True,
        )
        return True

    if egg == "credits":
        members = (
            ("이재현 (팀장)", "아키텍처 · FastAPI 백엔드 API · 응답 최적화 · GitHub 관리"),
            ("이승훈", "데이터 수집 및 전처리 · 리드미 작성"),
            ("국경민", "UI 담당 (Streamlit 모바일형 시안 제작)"),
            ("강유나", "분리배출 마크·Q&A 전처리·적재 · 마크 되묻기 구현"),
            ("김성환", "UI 담당 (Re:Cycle All) · 백엔드-프론트엔드 연결"),
        )
        rows = "".join(
            f'<div class="egg-credit-row"><strong>{escape(name)}</strong><span>{escape(role)}</span></div>'
            for name, role in members
        )
        st.markdown(
            '<div class="egg-card egg-credits-card">'
            '<div class="egg-badge">🎬 SPECIAL THANKS · SKN37-3-4팀</div>'
            '<div class="egg-title">♻ Re:Cycle All 만든 사람들</div>'
            f'<div class="egg-credit-list">{rows}</div>'
            '<p class="egg-sub">끝까지 함께 달려온 우리 팀 모두 고생 많으셨습니다! 👏</p>'
            '</div>',
            unsafe_allow_html=True,
        )
        return True

    return False

CATEGORIES = (
    "♻️ 재활용",
    "🗑️ 종량제봉투",
    "📦 전용수거함·별도수거",
    "🛋️ 대형·특수마대",
)

# 환경부 가이드라인·마크 별표·Q&A·특수폐기물 기반 핵심 문제 은행
_CURATED_QUIZ: tuple[tuple[str, str, str], ...] = (
    ("영수증 (감열지)", "🗑️ 종량제봉투", "감열지 영수증은 재활용이 안 되므로 종이류가 아닌 일반쓰레기(종량제)로 버립니다."),
    ("빨강색 '도포·첩합' 분리배출 마크 제품", "🗑️ 종량제봉투", "금속·다른 재질이 코팅(도포)·라미네이션(첩합)되어 떼어낼 수 없어 종량제봉투로 배출합니다."),
    ("내용물을 비운 투명 생수 페트병 (라벨 제거)", "♻️ 재활용", "라벨을 떼고 헹궈 압착한 뒤 뚜껑을 닫아 무색페트 전용함에 배출합니다."),
    ("투명한 세제·화장품 PET 용기", "♻️ 재활용", "식용이 아닌 화학제품 병은 무색 투명해도 '플라스틱 PET' 마크로 분류해 플라스틱류로 배출합니다."),
    ("양념이 깊게 밴 배달 플라스틱 용기", "🗑️ 종량제봉투", "세척해도 오염·기름기가 남는 플라스틱 용기는 재활용이 어려워 종량제봉투에 버립니다."),
    ("깨진 유리컵·유리 조각 (신문지로 감쌈)", "🗑️ 종량제봉투", "깨진 유리는 유리병 수거함에 넣지 말고 신문지 등으로 감싸 종량제봉투(또는 지자체 특수마대)로 배출합니다."),
    ("사기·도자기 그릇 및 내열유리 냄비뚜껑", "🛋️ 대형·특수마대", "도자기류·내열유리·크리스탈은 유리 재활용이 불가해 불연성 특수규격마대 등 지자체 기준에 따릅니다."),
    ("다 쓴 알카라인 폐건전지 · 보조배터리", "📦 전용수거함·별도수거", "화재·오염 위험이 있어 일반쓰레기에 섞지 말고 단자 절연 후 전용 수거함에 넣습니다."),
    ("먹다 남은 시럽·알약 등 폐의약품", "📦 전용수거함·별도수거", "하수구나 종량제봉투에 버리지 말고 가까운 약국·보건소 전용 수거함에 배출합니다."),
    ("사용한 알루미늄 호일", "🗑️ 종량제봉투", "알루미늄 호일은 캔류 재활용 대상이 아니므로 종량제봉투에 버립니다."),
    ("다 마신 우유팩 · 멸균 두유팩 (헹궈 말림)", "📦 전용수거함·별도수거", "일반 종이류가 아닌 종이팩·멸균팩 전용수거함에 따로 배출해야 재활용됩니다."),
    ("은박 코팅 창문 에어캡 (은박 뽁뽁이)", "🗑️ 종량제봉투", "은박 코팅 등 복합 재질 에어캡은 분리할 수 없어 종량제봉투로 배출합니다."),
    ("PE 재질 투명 에어캡 (창문 뽁뽁이)", "♻️ 재활용", "PE 재질의 단일 뽁뽁이는 이물질을 제거한 뒤 비닐류로 분리배출합니다."),
    ("부탄가스 캔 (통풍 잘되는 곳에서 노즐로 가스 완전 제거)", "♻️ 재활용", "잔류 가스를 실외에서 완전히 비운 뒤 금속 캔류로 배출합니다."),
    ("내용물이 남은 락카·페인트통", "🛋️ 대형·특수마대", "내용물이 남은 도료 용기는 캔류로 넣지 말고 특수규격마대 등 지자체 지정 기준에 따릅니다."),
    ("고양이 모래 (벤토나이트 등 광물성)", "🛋️ 대형·특수마대", "타지 않는 불연성 폐기물이므로 일반 종량제가 아닌 특수규격마대(불연성) 기준으로 처리합니다."),
    ("치킨 닭뼈 · 소뼈 · 조개껍데기", "🗑️ 종량제봉투", "딱딱한 뼈와 패각류는 사료화·퇴비화가 어려워 음식물쓰레기가 아닌 종량제봉투로 배출합니다."),
    ("고장 난 3인용 소파", "🛋️ 대형·특수마대", "봉투에 담기지 않는 대형폐기물은 관할 지자체에 신고 후 수수료 스티커를 붙여 배출합니다."),
    ("아이스팩 (고흡수성 수지 젤 타입, 통째로)", "🗑️ 종량제봉투", "젤 타입 아이스팩은 내용물을 하수구에 버리지 말고 통째로 종량제봉투에 배출합니다."),
    ("깨끗이 헹군 플라스틱 'OTHER' 표시 용기", "♻️ 재활용", "플라스틱 'OTHER' 표시 용기는 내용물을 비우고 헹군 뒤 플라스틱류로 분리배출합니다."),
)

_CSV_CATEGORY_MAP = {
    "재활용폐기물": "♻️ 재활용",
    "재활용": "♻️ 재활용",
    "종이": "♻️ 재활용",
    "플라스틱": "♻️ 재활용",
    "비닐류": "♻️ 재활용",
    "캔류": "♻️ 재활용",
    "유리병": "♻️ 재활용",
    "일반쓰레기": "🗑️ 종량제봉투",
    "일반폐기물": "🗑️ 종량제봉투",
    "대형폐기물": "🛋️ 대형·특수마대",
    "불연성": "🛋️ 대형·특수마대",
    "폐가전": "📦 전용수거함·별도수거",
    "전용수거함": "📦 전용수거함·별도수거",
}

TOTAL_ROUNDS = 10
SPEED_BONUS_SEC = 10.0


def build_quiz_pool() -> list[tuple[str, str, str]]:
    """검증된 문제 은행과 UI 품목 CSV를 합쳐 중복 없는 퀴즈 풀을 생성합니다."""
    pool: list[tuple[str, str, str]] = list(_CURATED_QUIZ)
    seen = {item for item, _, _ in pool}
    try:
        items_df = dl.load_items()
        for row in items_df.itertuples(index=False):
            name = str(getattr(row, "품목", "")).strip()
            cat = str(getattr(row, "분류", "")).strip()
            method = str(getattr(row, "배출방법", "")).strip()
            mapped = _CSV_CATEGORY_MAP.get(cat)
            if name and mapped and method and name not in seen and len(pool) < 50:
                pool.append((name, mapped, f"[{cat}] {method[:120]}"))
                seen.add(name)
    except Exception:
        pass
    return pool


def start_new_game() -> None:
    pool = build_quiz_pool()
    questions = random.sample(pool, min(TOTAL_ROUNDS, len(pool)))
    st.session_state["egg_quiz_state"] = {
        "questions": questions,
        "index": 0,
        "score": 0,
        "correct": 0,
        "combo": 0,
        "max_combo": 0,
        "last_feedback": None,
        "started_at": perf_counter(),
        "finished": False,
    }


def submit_answer(choice: str) -> None:
    state = st.session_state.get("egg_quiz_state")
    if not state or state["finished"]:
        return
    idx = state["index"]
    item, answer, explanation = state["questions"][idx]
    elapsed = perf_counter() - state["started_at"]
    is_correct = choice == answer

    if is_correct:
        state["correct"] += 1
        state["combo"] += 1
        state["max_combo"] = max(state["max_combo"], state["combo"])
        speed_bonus = 50 if elapsed <= SPEED_BONUS_SEC else 0
        combo_bonus = (state["combo"] - 1) * 20
        gained = 100 + speed_bonus + combo_bonus
        state["score"] += gained
        bonus_note = f"⚡ {elapsed:.1f}초 스피드 +{speed_bonus}" if speed_bonus else f"{elapsed:.1f}초 응답"
        state["last_feedback"] = (
            True,
            f"정답! **+{gained}점** ({bonus_note}, {state['combo']}콤보) — **{item}** → {answer}",
            explanation,
        )
    else:
        state["combo"] = 0
        state["last_feedback"] = (
            False,
            f"아쉬워요! **{item}**의 정답은 **{answer}** 입니다. (선택: {choice})",
            explanation,
        )

    if idx + 1 >= len(state["questions"]):
        state["finished"] = True
    else:
        state["index"] += 1
        state["started_at"] = perf_counter()


def close_easter_egg() -> None:
    st.session_state["easter_egg_open"] = False
    st.session_state["logo_tap_count"] = 0


def render() -> None:
    if "egg_quiz_state" not in st.session_state:
        start_new_game()
    state = st.session_state["egg_quiz_state"]
    total = len(state["questions"])

    top_l, top_r = st.columns([3, 1], vertical_alignment="center")
    top_l.subheader("🎮 비밀 아케이드 · 분리배출 10초 챌린지", anchor=False)
    top_r.button("돌아가기", key="egg_close_btn", width="stretch", on_click=close_easter_egg)
    st.caption("로고를 5번 눌러 발견한 숨은 미니게임! 실제 분리배출 기준·품목 데이터에서 출제됩니다.")

    c1, c2, c3 = st.columns(3)
    c1.metric("점수", f"{state['score']:,}점")
    c2.metric("연속 콤보", f"🔥 {state['combo']}콤보")
    c3.metric("진행", f"{min(state['index'] + (0 if state['finished'] else 1), total)}/{total}")

    if fb := state.get("last_feedback"):
        ok, headline, detail = fb
        (st.success if ok else st.error)(f"{headline}\n\n{detail}")

    if state["finished"]:
        correct = state["correct"]
        score = state["score"]
        if score >= 900:
            rank = "🏆 지구 수호 분리배출 마스터"
            st.balloons()
        elif score >= 600:
            rank = "🌱 센스 있는 환경 지킴이"
        else:
            rank = "📘 오늘부터 분리배출 새내기"

        with st.container(border=True):
            st.markdown(f"### {rank}")
            st.write(f"총 **{total}문제 중 {correct}문제 정답** · 최고 **{state['max_combo']}콤보** · 최종 **{score:,}점**")

        b1, b2 = st.columns(2)
        b1.button("🔄 다시 도전", key="egg_retry_btn", width="stretch", on_click=start_new_game)
        b2.button("♻️ 챗봇으로 복귀", key="egg_exit_btn", width="stretch", on_click=close_easter_egg)
        return

    item, _, _ = state["questions"][state["index"]]
    st.progress(state["index"] / total)
    with st.container(border=True):
        st.caption(f"문제 {state['index'] + 1} · {SPEED_BONUS_SEC:.0f}초 안에 고르면 스피드 보너스 +50점!")
        st.markdown(f"### 🗑️ 「{item}」 어디에 버릴까요?")

    row1 = st.columns(2)
    row2 = st.columns(2)
    for col, cat in zip((*row1, *row2), CATEGORIES):
        col.button(cat, key=f"egg_choice_{cat}", width="stretch", on_click=submit_answer, args=(cat,))
