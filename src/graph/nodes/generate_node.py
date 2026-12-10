from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from configs.settings import settings
from src.graph.state import AgentState
from src.schemas.response import Citation, FinalAnswer
from src.utils.llm_factory import get_async_openai_client, load_prompts

FINAL_ANSWER_KEYS = {
    "item",
    "disposal_category",
    "steps",
    "warnings",
    "local_or_facility_note",
    "citations",
    "is_fallback",
}

MAX_CONTEXT_CHARS_PER_DOC = 500

JSON_SCHEMA_INSTRUCTION = (
    "\n\n반드시 아래 7개 키만 포함한 유효한 JSON 객체 하나만 출력하세요. "
    "마크다운 코드블록이나 [item] 같은 대괄호 태그 형식은 사용하지 마세요.\n"
    '스키마 키: ["item", "disposal_category", "steps", "warnings", "local_or_facility_note", "citations", "is_fallback"]'
)


@lru_cache(maxsize=1)
def _load_local_lora_generator(base_model_id: str, adapter_dir: str):
    import torch
    from peft import PeftModel
    from transformers import AutoModelForCausalLM, AutoTokenizer

    path = Path(adapter_dir)
    if not path.exists():
        raise FileNotFoundError(f"LoRA 어댑터 경로가 없습니다: {path}")

    use_cuda = torch.cuda.is_available()
    dtype = torch.float16 if use_cuda else torch.float32

    tokenizer = AutoTokenizer.from_pretrained(str(path))
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token

    base_model = AutoModelForCausalLM.from_pretrained(
        base_model_id,
        dtype=dtype,
        device_map="auto" if use_cuda else None,
    )
    model = PeftModel.from_pretrained(base_model, str(path))
    model.eval()
    return tokenizer, model


def _parse_bracket_sections(raw_text: str) -> dict[str, Any]:
    """[item], [disposal_category], [steps], [warnings], [local_or_facility_note], [citations] 형식 파싱"""
    pattern = re.compile(
        r"\[([a-zA-Z0-9_]+)\]\s*\n?(.*?)(?=\n\[[a-zA-Z0-9_]+\]|\Z)",
        flags=re.DOTALL,
    )
    sections = {m.group(1).strip(): m.group(2).strip() for m in pattern.finditer(raw_text)}
    if not sections:
        raise ValueError(f"모델 응답에서 JSON 또는 태그 섹션을 찾지 못했습니다: {raw_text[:300]}")

    def _split_lines(val: str | None) -> list[str]:
        if not val or val.strip() in {"없음", "None", "null", "-"}:
            return []
        lines = []
        for line in val.splitlines():
            cleaned = re.sub(r"^(\d+[.)]|[-*•])\s*", "", line).strip()
            if cleaned and cleaned != "없음":
                lines.append(cleaned)
        return lines

    note_raw = sections.get("local_or_facility_note")
    note_val = None if not note_raw or note_raw.strip() in {"없음", "None", "null"} else note_raw.strip()

    return {
        "item": sections.get("item", "").strip(),
        "disposal_category": sections.get("disposal_category", "").strip(),
        "steps": _split_lines(sections.get("steps")),
        "warnings": _split_lines(sections.get("warnings")),
        "local_or_facility_note": note_val,
        "citations": [],
        "is_fallback": False,
    }


def _extract_json_dict(raw_text: str) -> dict[str, Any]:
    text = raw_text.strip()
    # ```json ... ``` 코드블록 제거
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.IGNORECASE | re.DOTALL).strip()
    try:
        data = json.loads(text)
        if isinstance(data, dict):
            return data
    except json.JSONDecodeError:
        pass

    match = re.search(r"\{.*\}", text, flags=re.DOTALL)
    if match:
        try:
            data = json.loads(match.group(0))
            if isinstance(data, dict):
                return data
        except json.JSONDecodeError:
            pass

    # JSON 형태가 아니면 [item], [disposal_category] 등 브래킷 섹션 파싱으로 폴백
    return _parse_bracket_sections(raw_text)


def _normalize_to_final_answer(raw_dict: dict[str, Any], user_query: str) -> FinalAnswer:
    cleaned: dict[str, Any] = {k: v for k, v in raw_dict.items() if k in FINAL_ANSWER_KEYS}

    cleaned.setdefault("item", user_query[:30])
    cleaned.setdefault("disposal_category", "확인필요")
    cleaned["steps"] = cleaned.get("steps") if isinstance(cleaned.get("steps"), list) else []
    cleaned["warnings"] = cleaned.get("warnings") if isinstance(cleaned.get("warnings"), list) else []
    cleaned["steps"] = [str(s).strip() for s in cleaned["steps"] if str(s).strip()]
    cleaned["warnings"] = [str(w).strip() for w in cleaned["warnings"] if str(w).strip()]

    note = cleaned.get("local_or_facility_note")
    cleaned["local_or_facility_note"] = str(note).strip() if note is not None else None

    raw_cits = cleaned.get("citations") if isinstance(cleaned.get("citations"), list) else []
    norm_cits: list[dict[str, str]] = []
    for c in raw_cits:
        if isinstance(c, dict) and c.get("doc_id"):
            norm_cits.append(
                {
                    "doc_id": str(c["doc_id"]).strip(),
                    "title": str(c.get("title") or c["doc_id"]).strip(),
                    "source_type": str(c.get("source_type") or "external_guide").strip(),
                }
            )
    cleaned["citations"] = norm_cits
    cleaned["is_fallback"] = bool(cleaned.get("is_fallback", False))

    return FinalAnswer.model_validate(cleaned)


def _clip_content(content: str, max_chars: int = MAX_CONTEXT_CHARS_PER_DOC) -> str:
    text = (content or "").strip()
    if len(text) <= max_chars:
        return text
    return text[:max_chars].rstrip() + "..."


async def generate_answer_node(state: AgentState) -> dict:
    prompts = load_prompts()
    chunks = state.get("retrieved_chunks", [])
    mcp_results = [r for r in state.get("mcp_results", []) if r.get("found") is not False]

    context_blocks = [
        (
            f"- doc_id: {c.doc_id} | title: {c.title} | source_type: {c.source_type} | region: {c.region}\n"
            f"  내용: {_clip_content(c.content)}"
        )
        for c in chunks
    ]
    mcp_block = json.dumps(mcp_results, ensure_ascii=False) if mcp_results else "없음"

    user_prompt = (
        f"[사용자 질문]\n{state['user_query']}\n\n"
        f"[검색된 근거 문서]\n" + ("\n".join(context_blocks) if context_blocks else "없음") + "\n\n"
        f"[MCP 조회 결과]\n{mcp_block}"
    )

    use_local_lora = bool(getattr(settings, "use_local_lora", False))

    if use_local_lora:
        import torch

        base_model_id = getattr(settings, "local_base_model", "Qwen/Qwen2.5-3B-Instruct")
        adapter_dir = getattr(settings, "local_lora_adapter_path", "models/disposal-qwen-lora-adapter")
        tokenizer, model = _load_local_lora_generator(base_model_id, adapter_dir)

        system_prompt = prompts["generate_prompt"] + JSON_SCHEMA_INSTRUCTION
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]
        prompt_text = tokenizer.apply_chat_template(
            messages,
            tokenize=False,
            add_generation_prompt=True,
        )
        inputs = tokenizer(prompt_text, return_tensors="pt").to(model.device)

        with torch.inference_mode():
            outputs = model.generate(
                **inputs,
                max_new_tokens=256,
                do_sample=False,
                pad_token_id=tokenizer.pad_token_id,
                eos_token_id=tokenizer.eos_token_id,
            )

        generated_ids = outputs[0][inputs["input_ids"].shape[1]:]
        raw_response = tokenizer.decode(generated_ids, skip_special_tokens=True)

        parsed_dict = _extract_json_dict(raw_response)
        answer = _normalize_to_final_answer(parsed_dict, state["user_query"])
    else:
        client = get_async_openai_client()
        model_name = (
            getattr(settings, "finetuned_generator_model", None)
            or getattr(settings, "base_llm_model", "gpt-4o-mini")
        )
        completion = await client.beta.chat.completions.parse(
            model=model_name,
            messages=[
                {"role": "system", "content": prompts["generate_prompt"]},
                {"role": "user", "content": user_prompt},
            ],
            response_format=FinalAnswer,
        )
        answer = completion.choices[0].message.parsed

    # 검색된 실제 문서 ID 화이트리스트 검증 (환각 doc_id 차단)
    valid_map = {c.doc_id: c for c in chunks}
    verified_citations: list[Citation] = []
    seen_doc_ids: set[str] = set()

    for cit in answer.citations:
        if cit.doc_id in valid_map and cit.doc_id not in seen_doc_ids:
            src = valid_map[cit.doc_id]
            verified_citations.append(
                Citation(
                    doc_id=src.doc_id,
                    title=src.title,
                    source_type=src.source_type,
                )
            )
            seen_doc_ids.add(src.doc_id)

    if not verified_citations and chunks:
        top = chunks[0]
        verified_citations.append(
            Citation(doc_id=top.doc_id, title=top.title, source_type=top.source_type)
        )

    answer.citations = verified_citations
    answer.is_fallback = False
    return {"final_answer": answer}


async def fallback_answer_node(state: AgentState) -> dict:
    parsed = state.get("parsed_query")
    item_name = parsed.item if parsed and getattr(parsed, "item", None) else "문의하신 대상"
    raw_reason = (
        state["evidence_check"].reason
        if state.get("evidence_check") and state["evidence_check"].reason
        else "등록된 지침에서 직접적인 배출 기준을 확인하지 못했습니다."
    )
    reason = re.sub(r"^\s*OOD\s*[:\-–—]?\s*", "", raw_reason, flags=re.IGNORECASE).strip()
    if not reason:
        reason = "국내 생활·재활용 폐기물 분리배출 범위 밖의 질의로 판단됩니다."

    answer = FinalAnswer(
        item=item_name,
        disposal_category="확인불가 (공식 지침 미등록)",
        steps=[],
        warnings=[
            reason,
            "확인되지 않은 품목이나 특수 폐기물은 임의로 재활용함에 넣지 말고 관할 지자체 또는 시설 관리 주체에 문의해 주세요.",
        ],
        local_or_facility_note=None,
        citations=[],
        is_fallback=True,
    )
    return {"final_answer": answer}