from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator


class AuthRegisterRequest(BaseModel):
    email: str = Field(..., min_length=4, max_length=256)
    password: str = Field(..., min_length=6, max_length=128)
    nickname: str = Field(default="", max_length=128)

    @model_validator(mode="after")
    def validate_email_format(self) -> AuthRegisterRequest:
        cleaned = self.email.strip().lower()
        if "@" not in cleaned or "." not in cleaned.split("@", 1)[-1]:
            raise ValueError("올바른 이메일 형식을 입력해 주세요.")
        self.email = cleaned
        self.nickname = self.nickname.strip()
        return self


class AuthLoginRequest(BaseModel):
    email: str = Field(..., min_length=4, max_length=256)
    password: str = Field(..., min_length=1, max_length=128)

    @model_validator(mode="after")
    def normalize_email(self) -> AuthLoginRequest:
        self.email = self.email.strip().lower()
        return self


class UserPreferencesUpdateRequest(BaseModel):
    nickname: str | None = Field(default=None, max_length=128)
    province: str | None = Field(default=None, max_length=64)
    district: str | None = Field(default=None, max_length=64)
    neighborhood: str | None = Field(default=None, max_length=64)
    custom_space_name: str | None = Field(default=None, max_length=256)
    custom_rules: list[str] | None = Field(default=None)


class ClaimSessionsRequest(BaseModel):
    session_ids: list[str] = Field(default_factory=list)


class UserProfileResponse(BaseModel):
    id: int
    provider: Literal["local", "kakao"] = "local"
    kakao_linked: bool = False
    has_password: bool = False
    email: str | None = None
    nickname: str = ""
    avatar_url: str | None = None
    province: str | None = None
    district: str | None = None
    neighborhood: str | None = None
    custom_space_name: str | None = None
    custom_rules: list[str] = Field(default_factory=list)
    created_at: str = ""


class AuthTokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    user: UserProfileResponse


class KakaoStartResponse(BaseModel):
    state: str
    authorize_url: str
    redirect_uri: str


class KakaoStatusResponse(BaseModel):
    state: str
    status: Literal["pending", "completed", "error", "expired"]
    access_token: str | None = None
    token_type: Literal["bearer"] = "bearer"
    user: UserProfileResponse | None = None
    error_message: str | None = None
