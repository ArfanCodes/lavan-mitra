"""Request models. Every field is validated and size-limited on the server."""
from __future__ import annotations

import re
from typing import Literal, Optional

from typing import Annotated

from pydantic import AfterValidator, BaseModel, Field, field_validator

def _known_district(v: str) -> str:
    from app.engine import load_data
    if v not in load_data()["districts"]:
        raise ValueError("Unknown district")
    return v


DistrictId = Annotated[str, Field(min_length=2, max_length=30, pattern=r"^[a-z0-9]+$"), AfterValidator(_known_district)]
CropId = Literal["rice", "csr_rice", "wheat", "barley", "jowar", "mustard", "cotton", "quinoa", "salicornia"]
Season = Literal["kharif", "rabi"]
Lang = Literal["te", "ta", "bn", "gu", "hi", "en", "mr", "kn", "ml", "pa", "od"]
PHONE_RE = re.compile(r"^(?:\+?91)?([6-9]\d{9})$")


def clean_text(value: str) -> str:
    value = value.replace("\x00", "").strip()
    return re.sub(r"[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f]", "", value)


class Weights(BaseModel):
    grows: int = Field(30, ge=0, le=100)
    pays: int = Field(50, ge=0, le=100)
    feeds: int = Field(20, ge=0, le=100)


class LandRequest(BaseModel):
    district_id: DistrictId
    current_crop: CropId = "rice"
    season: Season = "kharif"
    soil_ec: Optional[float] = Field(None, ge=0, le=80)
    soil_test_type: Literal["ece", "ec12"] = "ece"
    salt_signs: Optional[Literal["yes", "no", "unsure"]] = None
    brackish: bool = False
    water_source: Optional[Literal["canal", "borewell", "rainfed"]] = None
    water_ec: Optional[float] = Field(None, ge=0, le=60)


class StrategyRequest(LandRequest):
    strategy: Literal["single", "multi"] = "single"
    rotation: bool = False


class DeskRequest(LandRequest):
    weights: Weights = Weights()
    salt_change: float = Field(0, ge=-10, le=20)
    rain_change_pct: float = Field(0, ge=-80, le=100)
    price_change_pct: float = Field(0, ge=-60, le=100)
    cost_change_pct: float = Field(0, ge=-50, le=100)


class SensitivityRequest(DeskRequest):
    crop_id: CropId


class MixRequest(DeskRequest):
    crop_a: CropId
    crop_b: CropId
    share_a: float = Field(0.6, ge=0, le=1)


class PlanRequest(DeskRequest):
    years: int = Field(3, ge=1, le=3)


class QuestionRequest(BaseModel):
    district_id: DistrictId
    phone: str = Field(..., min_length=10, max_length=16)
    language: Lang = "te"
    question: str = Field(..., min_length=3, max_length=1000)
    from_voice: bool = False
    consent: bool
    context_crop: Optional[CropId] = None
    context_season: Optional[Season] = None

    @field_validator("phone")
    @classmethod
    def phone_ok(cls, v: str) -> str:
        v = re.sub(r"[\s-]", "", v)
        m = PHONE_RE.match(v)
        if not m:
            raise ValueError("Enter a 10-digit Indian mobile number.")
        return m.group(1)

    @field_validator("question")
    @classmethod
    def text_ok(cls, v: str) -> str:
        return clean_text(v)

    @field_validator("consent")
    @classmethod
    def consent_given(cls, v: bool) -> bool:
        if not v:
            raise ValueError("Consent is needed so an officer can call you back.")
        return v


class LookupRequest(BaseModel):
    ref_code: str = Field(..., min_length=6, max_length=12)
    phone_last4: str = Field(..., pattern=r"^\d{4}$")

    @field_validator("ref_code")
    @classmethod
    def ref_ok(cls, v: str) -> str:
        v = v.strip().upper()
        if not re.fullmatch(r"S[ST]-[A-Z2-9]{6}", v):
            raise ValueError("Reference looks like SS-ABC234.")
        return v


class FeedbackRequest(BaseModel):
    district_id: DistrictId
    crop_id: CropId
    season: Season
    year: int = Field(..., ge=2020, le=2030)
    yield_q_acre: Optional[float] = Field(None, ge=0, le=500)
    problems: list[Literal["salt", "water_shortage", "flooding", "disease", "pests", "low_price", "no_buyer", "seed"]] = Field(default_factory=list, max_length=8)
    note: Optional[str] = Field(None, max_length=500)
    ref_code: Optional[str] = Field(None, max_length=12)

    @field_validator("note")
    @classmethod
    def note_ok(cls, v):
        return clean_text(v) if v else v


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=40)
    password: str = Field(..., min_length=1, max_length=128)


class PasswordChange(BaseModel):
    current_password: str = Field(..., max_length=128)
    new_password: str = Field(..., min_length=10, max_length=128)


class ReplyRequest(BaseModel):
    reply: str = Field(..., min_length=2, max_length=1500)

    @field_validator("reply")
    @classmethod
    def ok(cls, v):
        return clean_text(v)


class AdvisoryRequest(BaseModel):
    district_id: DistrictId
    title: str = Field(..., min_length=3, max_length=120)
    body: str = Field(..., min_length=3, max_length=1000)
    days_valid: int = Field(30, ge=1, le=180)

    @field_validator("title", "body")
    @classmethod
    def ok(cls, v):
        return clean_text(v)


class VisitRequest(BaseModel):
    village: str = Field(..., min_length=2, max_length=80)
    crop_advised: CropId
    farmers_count: int = Field(1, ge=1, le=500)
    notes: Optional[str] = Field(None, max_length=500)
    visit_date: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")

    @field_validator("village", "notes")
    @classmethod
    def ok(cls, v):
        return clean_text(v) if v else v


class VerifyFeedback(BaseModel):
    status: Literal["verified", "rejected"]


class NewUser(BaseModel):
    username: str = Field(..., pattern=r"^[a-zA-Z0-9_.-]{3,40}$")
    display_name: str = Field(..., min_length=2, max_length=80)
    role: Literal["officer", "planner", "nutrition", "admin"]
    district_id: Optional[DistrictId] = None


class ActiveRequest(BaseModel):
    active: bool


class TTSRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=600)
    language: Lang

    @field_validator("text")
    @classmethod
    def ok(cls, v):
        return clean_text(v)


class TranslateRequest(BaseModel):
    texts: list[str] = Field(..., min_length=1, max_length=20)
    language: Lang

    @field_validator("texts")
    @classmethod
    def ok(cls, v):
        out = []
        for t in v:
            t = clean_text(t)
            if not t or len(t) > 500:
                raise ValueError("Each text must be 1 to 500 characters.")
            out.append(t)
        return out


class UnderstandRequest(BaseModel):
    transcript: str = Field(..., min_length=1, max_length=1000)
    language: Lang = "en"
    asked: Optional[Literal["district", "crop", "season", "salt", "soil", "village", "phone", "consent", "offer_soil",
                            "confirm_phone", "question", "intent"]] = None

    @field_validator("transcript")
    @classmethod
    def ok(cls, v):
        return clean_text(v)


class SoilRequest(BaseModel):
    district_id: DistrictId
    phone: str = Field(..., min_length=10, max_length=16)
    language: Lang = "en"
    village: Optional[str] = Field(None, max_length=80)
    crop: Optional[CropId] = None
    season: Optional[Season] = None
    salt_signs: Optional[Literal["yes", "no", "unsure", "card"]] = None
    consent: bool

    @field_validator("phone")
    @classmethod
    def phone_ok(cls, v: str) -> str:
        v = re.sub(r"[\s-]", "", v)
        m = PHONE_RE.match(v)
        if not m:
            raise ValueError("Enter a 10-digit Indian mobile number.")
        return m.group(1)

    @field_validator("village")
    @classmethod
    def village_ok(cls, v):
        return clean_text(v) if v else v


class SoilStage(BaseModel):
    status: Literal["requested", "visit_scheduled", "sample_collected", "closed"]
    visit_date: Optional[str] = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}$")


class SoilResults(BaseModel):
    values: dict
    source: Literal["typed", "voice", "card"] = "typed"
    note: Optional[str] = Field(None, max_length=1500)

    @field_validator("note")
    @classmethod
    def note_ok(cls, v):
        return clean_text(v) if v else v


class SpokenValues(BaseModel):
    transcript: str = Field(..., min_length=1, max_length=1500)

    @field_validator("transcript")
    @classmethod
    def ok(cls, v):
        return clean_text(v)


class FormFillRequest(BaseModel):
    form: Literal["ask", "report"]
    transcript: str = Field(..., min_length=1, max_length=1500)
    language: Lang = "en"
    asked: Optional[Literal["district", "crop", "season", "year", "yield_q_acre", "problems", "question", "phone", "confirm",
                            "consent"]] = None

    @field_validator("transcript")
    @classmethod
    def ok(cls, v):
        return clean_text(v)


class StressRequest(DeskRequest):
    preset: Literal["cyclone", "price_crash", "weak_monsoon"]


class SupportProfile(BaseModel):
    land: Optional[Literal["own", "tenant", "none"]] = None
    acres: Optional[float] = Field(None, ge=0, le=1000)
    income_tax: Optional[bool] = None
    govt_job: Optional[bool] = None
    group: Optional[Literal["sc", "st", "woman", "none"]] = None
    brackish: bool = False
    soil_tested: bool = False


class SupportRequest(BaseModel):
    district_id: Optional[DistrictId] = None
    profile: SupportProfile = SupportProfile()
