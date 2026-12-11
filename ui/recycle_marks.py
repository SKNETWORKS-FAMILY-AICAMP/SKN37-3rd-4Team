import streamlit as st


# The 25 labels come from the team's 8502 catalog. Disposal guidance uses that
# catalog and the environment ministry's local recycling guide (pages 6–14).
PLASTIC_CODES = ("PET", "HDPE", "LDPE", "PP", "PS", "OTHER")
CONTAINER = (
    "음료용기, 세정용기",
    "내용물을 비우고 헹굽니다. 상표와 다른 재질의 부속품을 제거한 뒤 배출합니다.",
    "다른 재질이 붙은 혼합 제품은 지자체 안내를 확인하세요.",
)
FILM = (
    "일회용 비닐봉투, 비닐 포장재",
    "내용물과 이물질을 제거하고 봉투에 담아 흩날리지 않게 배출합니다.",
    "이물질을 제거하기 어려운 랩은 지역의 일반폐기물 배출 기준을 확인하세요.",
)
BIO_PLASTIC = (
    "바이오 재질이 표시된 포장재",
    "포장에 표시된 재질과 지자체 안내에 따라 분리배출합니다.",
    "바이오 원료 표시는 생분해 여부를 의미하지 않습니다.",
)
CANS = (
    "음료캔, 통조림캔",
    "내용물을 비우고 물로 헹군 뒤 금속캔으로 배출합니다.",
    "플라스틱 뚜껑 등 다른 재질은 분리하세요.",
)

MARK_GROUPS = {
    "플라스틱": {
        "무색페트": (
            "투명 생수병, 투명 음료 페트병",
            "내용물을 비우고 헹군 뒤 라벨을 제거합니다. 병을 누르고 뚜껑을 닫아 무색페트 전용 수거함에 배출합니다.",
            "유색 페트병이나 일회용 플라스틱 컵과 섞지 마세요.",
        ),
        **{f"플라스틱 {code}": CONTAINER for code in PLASTIC_CODES},
        **{f"바이오 {code}": BIO_PLASTIC for code in PLASTIC_CODES[:-1]},
    },
    "비닐류": {f"비닐류 {code}": FILM for code in PLASTIC_CODES},
    "캔류": {"캔류 철": CANS, "캔류 알루미늄": CANS},
    "종이": {
        "종이": (
            "신문지, 책자, 종이 상자",
            "물기에 젖지 않게 펴서 모으고 테이프나 스프링 등 다른 재질을 제거한 뒤 배출합니다.",
            "감열지나 다른 재질을 입힌 종이는 종이류 수거함에 넣지 마세요.",
        ),
        "종이팩": (
            "우유팩, 주스팩",
            "내용물을 비우고 물로 헹군 뒤 말려 종이팩 수거함에 배출합니다.",
            "빨대, 비닐 등 다른 재질을 제거하세요.",
        ),
        "멸균팩": (
            "멸균우유팩, 두유팩",
            "비우고 헹군 뒤 말려 멸균팩 수거함에 배출합니다. 전용 수거함이 없으면 지역 안내를 확인하세요.",
            "일반 종이류와 섞지 말고 빨대나 뚜껑 등 다른 재질은 제거하세요.",
        ),
    },
    "기타": {
        "유리": (
            "음료병, 기타 유리병",
            "내용물을 비우고 유리병 수거함에 배출합니다. 보증금 대상 빈 병은 반환할 수 있습니다.",
            "깨진 유리, 도자기와 내열유리는 유리병 수거함에 섞지 마세요.",
        ),
        "도포·첩합": (
            "재질이 겹쳐 붙은 복합 포장재",
            "제품에 표시된 배출 안내와 지자체 기준을 확인하세요.",
            "재질을 분리할 수 없으면 종량제봉투 배출 대상인지 확인하세요.",
        ),
    },
}
MARKS = {mark: guide for group in MARK_GROUPS.values() for mark, guide in group.items()}


def select_mark(mark):
    st.session_state.selected_mark = mark


def render_mark_buttons(group, marks):
    marks = list(marks)
    for start in range(0, len(marks), 3):
        batch = marks[start:start + 3]
        for column, mark in zip(st.columns(len(batch)), batch):
            column.button(
                f"♻ {mark.removeprefix(group + ' ')}", key=f"mark_card_{mark}", width="stretch",
                on_click=select_mark, args=(mark,),
            )


def render():
    with st.container(key="recycling_marks"):
        selected = st.session_state.get("selected_mark")
        if selected not in MARKS:
            for index, (group, marks) in enumerate(MARK_GROUPS.items()):
                with st.container(key=f"recycling_group_{index}"):
                    st.subheader(group, anchor=False)
                    render_mark_buttons(group, marks)
            return

        items, method, warnings = MARKS[selected]
        st.title(f"♻ {selected}", anchor=False)
        for heading, body in (("분리배출 방법", method), ("주의사항", warnings), ("대표 품목", items)):
            with st.container(border=True):
                st.subheader(heading, anchor=False)
                st.write(body)
        st.button("다른 마크 확인하기", width="stretch", on_click=select_mark, args=(None,))
