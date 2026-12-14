"""다국어 입력 언어 자동 감지, 한국어 검색 질의 정규화 및 응답 번역 서비스."""

from __future__ import annotations

import logging
import re
from typing import Any

from pydantic import BaseModel, Field

from configs.settings import settings
from src.schemas.response import FinalAnswer
from src.utils.llm_factory import build_parse_kwargs, get_async_openai_client, request_openai_client
from src.utils.usage import record_usage

logger = logging.getLogger("recycling-rag-agent.i18n")

SUPPORTED_LANGUAGES: dict[str, str] = {
    "ko": "한국어",
    "en": "English",
    "zh-CN": "中文(简体)",
    "zh-TW": "中文(繁體)",
    "vi": "Tiếng Việt",
    "th": "ภาษาไทย",
    "ja": "日本語",
    "uz": "Oʻzbekcha",
    "ru": "Русский",
}

LANGUAGE_PROMPT_NAMES: dict[str, str] = {
    "ko": "Korean",
    "en": "English",
    "zh-CN": "Simplified Chinese (简体中文)",
    "zh-TW": "Traditional Chinese (繁體中文)",
    "vi": "Vietnamese (Tiếng Việt)",
    "th": "Thai (ภาษาไทย)",
    "ja": "Japanese (日本語)",
    "uz": "Uzbek (Oʻzbek tili)",
    "ru": "Russian (Русский язык)",
}

_LANG_ALIASES: dict[str, str] = {
    "ko": "ko",
    "ko-kr": "ko",
    "kr": "ko",
    "korean": "ko",
    "en": "en",
    "en-us": "en",
    "en-gb": "en",
    "english": "en",
    "zh": "zh-CN",
    "zh-cn": "zh-CN",
    "zh-sg": "zh-CN",
    "zh-hans": "zh-CN",
    "chinese": "zh-CN",
    "zh-tw": "zh-TW",
    "zh-hk": "zh-TW",
    "zh-mo": "zh-TW",
    "zh-hant": "zh-TW",
    "vi": "vi",
    "vi-vn": "vi",
    "vn": "vi",
    "vietnamese": "vi",
    "th": "th",
    "th-th": "th",
    "thai": "th",
    "ja": "ja",
    "ja-jp": "ja",
    "jp": "ja",
    "japanese": "ja",
    "uz": "uz",
    "uz-uz": "uz",
    "uzbek": "uz",
    "ru": "ru",
    "ru-ru": "ru",
    "russian": "ru",
}

_HANGUL_RE = re.compile(r"[\uac00-\ud7af\u1100-\u11ff\u3130-\u318f]")
_KANA_RE = re.compile(r"[\u3040-\u309f\u30a0-\u30ff]")
_THAI_RE = re.compile(r"[\u0e00-\u0e7f]")
_CYRILLIC_RE = re.compile(r"[\u0400-\u04ff]")
_CJK_RE = re.compile(r"[\u4e00-\u9fff]")

_VIETNAMESE_CHARS_RE = re.compile(
    r"[ăâđêôơưĂÂĐÊÔƠƯàáảãạằắẳẵặầấẩẫậèéẻẽẹềếểễệìíỉĩịòóỏõọồốổỗộờớởỡợùúủũụừứửữựỳýỷỹỵ]"
)
_UZBEK_LATIN_RE = re.compile(
    r"(?:o['ʻ’`]|g['ʻ’`]|qanday|qayerda|qayerga|tashlash|chiqindi|axlat|batareya|plastik|shisha|kerak)",
    re.IGNORECASE,
)

# 간체·번체 구분용 고빈도 고유 한자
_TRADITIONAL_ONLY_CHARS = set(
    "麼什這為學體國門開關點個類處膠紙裝瓶罐電池藥棄捨怎麼樣哪裡請丟賣買區市縣鄉鎮村樓棟層號"
    "應該需要準備清理洗淨貼標簽證費用金額時間週星期回收分類垃圾桶塑膠鐵鋁玻璃舊衣家電燈泡"
)
_SIMPLIFIED_ONLY_CHARS = set(
    "么什这为学体国门开关点个类处胶纸装瓶罐电池药弃舍怎么样哪里请丢买卖区市县乡镇村楼栋层号"
    "应该需要准备清理洗净贴标签证费用金额时间周星期回收分类垃圾桶塑胶铁铝玻璃旧衣家电灯泡"
) - _TRADITIONAL_ONLY_CHARS  # 순수 간체 전용 글자만 남김
_PURE_TRADITIONAL_ONLY_CHARS = _TRADITIONAL_ONLY_CHARS - set(
    "什為國門點處紙裝瓶罐藥怎麼樣哪裡請丟賣區市縣鄉村號應該需要準備清理洗貼鐵鋁玻璃舊家電燈"
    "么为学体开开关类胶电药弃舍这楼栋层证费用金额时间周回收分类垃圾桶塑旧"
)
# 더 명확하고 겹치지 않는 순수 번체 vs 순수 간체 집합
_STRICT_TRAD = set("麼這為學體國門開關點個類處膠紙裝藥棄捨怎樣哪裡請丟賣區縣鄉樓棟層號應須準備貼標籤證費額時週類塑膠鐵舊電燈")
_STRICT_SIMP = set("么这为学体国门开关点个类处胶纸装药弃舍怎样哪里请丢卖区县乡楼栋层号应须准备贴标签证费额时周类塑胶铁旧电灯")

_GLOSSARY_INSTRUCTION = (
    "한국 생활폐기물 제도 고유명사는 외국인이 실제 한국에서 배출할 때 알아볼 수 있도록 "
    "번역어 뒤에 한국어 원문을 괄호로 병기하세요. "
    "예: 종량제봉투 -> Volume-based garbage bag (종량제봉투), "
    "음식물쓰레기 -> Food waste (음식물쓰레기), "
    "대형폐기물 -> Bulky waste (대형폐기물), "
    "주민센터 -> Community Service Center (주민센터), "
    "의류수거함 -> Clothing collection bin (의류수거함), "
    "폐의약품 -> Expired medicine (폐의약품). "
    "지역명·전화번호·금액·날짜·URL·문서번호는 왜곡하거나 지어내지 마세요."
)


class _NormalizedKoreanQuery(BaseModel):
    korean_query: str = Field(..., description="한국어 검색 및 라우팅용 표준 분리배출 질문")


class _TranslatedFinalAnswer(BaseModel):
    item: str
    disposal_category: str
    steps: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    local_or_facility_note: str | None = None


class _TranslatedText(BaseModel):
    text: str


class _TranslatedTextList(BaseModel):
    items: list[str] = Field(default_factory=list)


def normalize_lang_code(lang: str | None) -> str:
    cleaned = (lang or "").strip()
    if not cleaned or cleaned.lower() == "auto":
        return "auto"
    lowered = cleaned.lower().replace("_", "-")
    if lowered in _LANG_ALIASES:
        return _LANG_ALIASES[lowered]
    base = lowered.split("-")[0]
    if base in _LANG_ALIASES and base != "zh":
        return _LANG_ALIASES[base]
    return cleaned


def detect_language(text: str | None) -> str:
    """문자 집합과 어휘 단서로 입력 텍스트의 언어 코드를 빠르게 판별합니다."""
    raw = (text or "").strip()
    if not raw:
        return "ko"

    # 한국어가 포함되면 기존 한국어 파이프라인 우선 (0ms)
    if _HANGUL_RE.search(raw):
        return "ko"
    if _KANA_RE.search(raw):
        return "ja"
    if _THAI_RE.search(raw):
        return "th"
    if _CYRILLIC_RE.search(raw):
        return "ru"
    if _CJK_RE.search(raw):
        trad_hits = sum(1 for ch in raw if ch in _STRICT_TRAD)
        simp_hits = sum(1 for ch in raw if ch in _STRICT_SIMP)
        return "zh-TW" if trad_hits > simp_hits else "zh-CN"
    if _VIETNAMESE_CHARS_RE.search(raw):
        return "vi"
    if _UZBEK_LATIN_RE.search(raw):
        return "uz"
    return "en"


def resolve_target_language(requested_lang: str | None, query_text: str | None = "") -> str:
    norm = normalize_lang_code(requested_lang)
    if norm != "auto":
        return norm
    return detect_language(query_text)


def _language_label_for_prompt(lang_code: str) -> str:
    return LANGUAGE_PROMPT_NAMES.get(lang_code, lang_code)


async def _run_structured_parse(
    *,
    system_prompt: str,
    user_prompt: str,
    schema_cls: type[BaseModel],
    client=None,
) -> Any:
    model_name = getattr(settings, "finetuned_parser_model", settings.base_llm_model)
    kwargs = build_parse_kwargs(model_name, temperature=0.0)

    if client is not None:
        completion = await client.beta.chat.completions.parse(
            model=model_name,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            response_format=schema_cls,
            **kwargs,
        )
        if getattr(completion, "usage", None):
            record_usage(completion.usage)
        return completion.choices[0].message.parsed

    async with request_openai_client() as owned_client:
        completion = await owned_client.beta.chat.completions.parse(
            model=model_name,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            response_format=schema_cls,
            **kwargs,
        )
        if getattr(completion, "usage", None):
            record_usage(completion.usage)
        return completion.choices[0].message.parsed


def _has_openai_key() -> bool:
    key = (getattr(settings, "openai_api_key", "") or "").strip()
    return bool(key) and not key.startswith("sk-your")


async def prepare_korean_query(
    query: str,
    *,
    client=None,
) -> str:
    """비한국어 질의를 기존 한국어 검색·가격·수거함·RAG 파이프라인용 한국어 질의로 정규화합니다."""
    clean = (query or "").strip()
    if not clean or detect_language(clean) == "ko":
        return clean
    if client is None and not _has_openai_key():
        return clean

    system_prompt = (
        "당신은 한국 분리배출 질의 정규화 번역기입니다. "
        "외국어로 입력된 분리배출·폐기물 가격·배출 요일·수거함 위치 질문을 한국어 질문 1문장으로 번역하세요.\n"
        "- 한국의 시·도/시·군·구/동 지역명(예: Gangnam-gu -> 강남구, Seongbuk-gu -> 성북구, Busan -> 부산), "
        "품목명(예: plastic bottle -> 페트병, battery -> 폐건전지, expired medicine -> 폐의약품, old clothes -> 헌옷), "
        "질문 의도(배출 방법 / 가격·수수료 / 배출 요일 / 수거함 위치)를 빠짐없이 한국어로 살리세요.\n"
        "- 답변을 지어내지 말고 한국어 질문 텍스트만 반환하세요."
    )
    try:
        parsed = await _run_structured_parse(
            system_prompt=system_prompt,
            user_prompt=clean,
            schema_cls=_NormalizedKoreanQuery,
            client=client,
        )
        ko_text = (parsed.korean_query or "").strip() if parsed else ""
        return ko_text or clean
    except Exception as exc:
        logger.warning("질의 한국어 번역 건너뜀 (원문 유지): %s", exc)
        return clean


async def translate_final_answer(
    answer: FinalAnswer,
    target_lang: str,
    *,
    client=None,
) -> FinalAnswer:
    """한국어 FinalAnswer의 설명 필드를 목표 언어로 번역합니다. (citations/is_fallback 보존)"""
    norm_lang = normalize_lang_code(target_lang)
    if norm_lang in {"ko", "auto"}:
        return answer
    if client is None and not _has_openai_key():
        return answer

    lang_name = _language_label_for_prompt(norm_lang)
    system_prompt = (
        f"You are a precise translator for a Korean waste sorting & recycling assistant. "
        f"Translate all fields of the JSON payload into {lang_name}.\n"
        f"- {_GLOSSARY_INSTRUCTION}\n"
        f"- Preserve list structure (`steps`, `warnings`), accuracy, numbers, prices, schedules, and phone numbers.\n"
        f"- Keep `local_or_facility_note` as null if it is null in the input."
    )
    payload = {
        "item": answer.item,
        "disposal_category": answer.disposal_category,
        "steps": answer.steps,
        "warnings": answer.warnings,
        "local_or_facility_note": answer.local_or_facility_note,
    }
    try:
        import json

        parsed = await _run_structured_parse(
            system_prompt=system_prompt,
            user_prompt=json.dumps(payload, ensure_ascii=False),
            schema_cls=_TranslatedFinalAnswer,
            client=client,
        )
        if parsed is None:
            return answer
        return FinalAnswer(
            item=parsed.item or answer.item,
            disposal_category=parsed.disposal_category or answer.disposal_category,
            steps=parsed.steps or answer.steps,
            warnings=parsed.warnings if parsed.warnings is not None else answer.warnings,
            local_or_facility_note=parsed.local_or_facility_note
            if answer.local_or_facility_note is not None
            else None,
            citations=answer.citations,
            is_fallback=answer.is_fallback,
        )
    except Exception as exc:
        logger.warning("FinalAnswer 번역 실패 (한국어 원문 유지, lang=%s): %s", norm_lang, exc)
        return answer


async def translate_markdown_text(
    text: str,
    target_lang: str,
    *,
    client=None,
) -> str:
    """마크다운 형식의 한국어 안내문(일정·수수료·수거장소·확인질문 등)을 목표 언어로 번역합니다."""
    raw = (text or "").strip()
    norm_lang = normalize_lang_code(target_lang)
    if not raw or norm_lang in {"ko", "auto"}:
        return text
    if client is None and not _has_openai_key():
        return text

    lang_name = _language_label_for_prompt(norm_lang)
    system_prompt = (
        f"Translate the following Korean waste-disposal markdown response into {lang_name}.\n"
        f"- {_GLOSSARY_INSTRUCTION}\n"
        f"- Keep Markdown formatting (**bold**, bullets `- `, links `[text](url)`), numbers, prices, and phone numbers intact."
    )
    try:
        parsed = await _run_structured_parse(
            system_prompt=system_prompt,
            user_prompt=raw,
            schema_cls=_TranslatedText,
            client=client,
        )
        return (parsed.text or "").strip() if parsed else text
    except Exception as exc:
        logger.warning("마크다운 응답 번역 실패 (원문 유지, lang=%s): %s", norm_lang, exc)
        return text


async def translate_text_list(
    items: list[str],
    target_lang: str,
    *,
    client=None,
) -> list[str]:
    norm_lang = normalize_lang_code(target_lang)
    if not items or norm_lang in {"ko", "auto"}:
        return items
    if client is None and not _has_openai_key():
        return items

    import json

    lang_name = _language_label_for_prompt(norm_lang)
    system_prompt = (
        f"Translate each Korean guidance string in the JSON list into {lang_name}. "
        f"{_GLOSSARY_INSTRUCTION} Return the exact same number of items."
    )
    try:
        parsed = await _run_structured_parse(
            system_prompt=system_prompt,
            user_prompt=json.dumps(items, ensure_ascii=False),
            schema_cls=_TranslatedTextList,
            client=client,
        )
        if parsed and len(parsed.items) == len(items):
            return parsed.items
        return items
    except Exception as exc:
        logger.warning("문자열 목록 번역 실패 (원문 유지, lang=%s): %s", norm_lang, exc)
        return items
