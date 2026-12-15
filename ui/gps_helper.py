"""Streamlit v2 컴포넌트 기반 브라우저 GPS 좌표 조회 버튼."""

from __future__ import annotations

import sys
from typing import Any

import streamlit as st

_GPS_HTML = """
<div class="gps-wrap">
  <button type="button" class="gps-btn">📡 현재 위치</button>
  <span class="gps-msg"></span>
</div>
"""

_GPS_CSS = """
.gps-wrap {
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-family: inherit;
}
.gps-btn {
  width: 100%;
  padding: 0.42rem 0.75rem;
  border-radius: 0.5rem;
  border: 1px solid rgba(47, 107, 87, 0.35);
  background: #ffffff;
  color: #1f2937;
  font-size: 0.88rem;
  font-weight: 600;
  cursor: pointer;
  transition: background-color 0.15s ease;
}
.gps-btn:hover {
  background: #f0fdf4;
}
.gps-btn:disabled {
  opacity: 0.65;
  cursor: wait;
}
.gps-msg {
  font-size: 0.78rem;
  color: #dc2626;
}
"""

_GPS_JS = """
export default function(component) {
  const { data, setTriggerValue, parentElement } = component;
  const btn = parentElement.querySelector('.gps-btn');
  const msg = parentElement.querySelector('.gps-msg');
  if (!btn) return;
  if (data && data.label) {
    btn.textContent = data.label;
  }
  btn.onclick = () => {
    if (!navigator.geolocation) {
      if (msg) msg.textContent = '이 브라우저는 위치(GPS) 기능을 지원하지 않습니다.';
      setTriggerValue('gps', { error: '이 브라우저는 위치(GPS) 기능을 지원하지 않습니다.', ts: Date.now() });
      return;
    }
    btn.disabled = true;
    const orig = btn.textContent;
    btn.textContent = '현재 위치 확인 중...';
    if (msg) msg.textContent = '';
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        btn.disabled = false;
        btn.textContent = orig;
        setTriggerValue('gps', {
          lat: pos.coords.latitude,
          lng: pos.coords.longitude,
          ts: Date.now()
        });
      },
      (err) => {
        btn.disabled = false;
        btn.textContent = orig;
        const text = (err && err.message) ? err.message : '위치 권한이 거부되었거나 응답이 없습니다.';
        if (msg) msg.textContent = text;
        setTriggerValue('gps', { error: text, ts: Date.now() });
      },
      { enableHighAccuracy: true, timeout: 10000, maximumAge: 0 }
    );
  };
}
"""

_GPS_COMPONENT: Any = None


def _get_gps_component() -> Any:
    global _GPS_COMPONENT
    if _GPS_COMPONENT is None:
        _GPS_COMPONENT = st.components.v2.component(
            "recycle_all_gps_button",
            html=_GPS_HTML,
            css=_GPS_CSS,
            js=_GPS_JS,
        )
    return _GPS_COMPONENT


def render_gps_button(
    *,
    key: str,
    label: str = "📡 현재 위치(GPS)로 찾기",
) -> tuple[float | None, float | None, str | None]:
    """클릭 시 새 GPS 좌표 또는 오류 메시지를 1회 반환합니다."""
    if "pytest" in sys.modules:
        if st.button(label, key=f"{key}_fallback_btn", width="stretch"):
            override = st.session_state.pop(f"{key}_mock_coords", None)
            if isinstance(override, dict):
                return (
                    override.get("lat"),
                    override.get("lng"),
                    override.get("error"),
                )
        return None, None, None

    comp = _get_gps_component()
    result = comp(key=key, data={"label": label}, on_gps_change=lambda: None)
    payload = getattr(result, "gps", None)
    if not isinstance(payload, dict):
        return None, None, None
    ts = payload.get("ts")
    handled_key = f"_gps_handled_{key}"
    if ts is not None and st.session_state.get(handled_key) == ts:
        return None, None, None
    if ts is not None:
        st.session_state[handled_key] = ts
    if payload.get("error"):
        return None, None, str(payload["error"])
    if payload.get("lat") is not None and payload.get("lng") is not None:
        return float(payload["lat"]), float(payload["lng"]), None
    return None, None, None
