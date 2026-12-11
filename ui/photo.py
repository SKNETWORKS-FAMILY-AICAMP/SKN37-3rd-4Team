import streamlit as st

from backend_adapter import MAX_IMAGE_MB, validate_photo


def clear_attachment():
    st.session_state.attachment_revision = st.session_state.get("attachment_revision", 0) + 1


def render_attachment(container):
    revision = st.session_state.get("attachment_revision", 0)
    with container.popover("+", help="사진 선택 또는 촬영", width="stretch"):
        mode = st.radio("사진 첨부", ["사진 선택", "사진 촬영"], horizontal=True, key=f"photo_mode_{revision}")
        if mode == "사진 선택":
            photo = st.file_uploader(
                f"사진 파일 · 최대 {MAX_IMAGE_MB}MB", type=["jpg", "jpeg", "png", "webp"],
                max_upload_size=MAX_IMAGE_MB, key=f"photo_file_{revision}",
            )
        else:
            photo = st.camera_input("사진 촬영", key=f"photo_capture_{revision}")
        if photo is None:
            return None
        image = photo.getvalue()
        try:
            validate_photo(image)
        except ValueError as error:
            st.warning(str(error))
            return None
        st.image(image, width=180)
        st.button("첨부 제거", key=f"photo_clear_{revision}", on_click=clear_attachment)
        return image
