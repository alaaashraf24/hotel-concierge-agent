"""
schemas.py
----------
Pydantic v2 booking record with all required validation constraints.
"""

from datetime import date
from typing import Literal

from pydantic import BaseModel, field_validator, model_validator


VALID_ROOM_TYPES = {"Single", "Double", "Suite", "Penthouse"}


class BookingRecord(BaseModel):
    """
    Validated booking record.
    All constraints from the assessment spec are enforced here.
    If validation fails, the error message is fed back into the agent loop
    for autonomous self-correction.
    """

    guest_name: str
    room_type: str
    check_in_date: str   # kept as str; validated below
    check_out_date: str  # kept as str; validated below

    # ── guest_name ────────────────────────────
    @field_validator("guest_name")
    @classmethod
    def validate_guest_name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("guest_name cannot be empty.")
        parts = v.split()
        if len(parts) < 2:
            raise ValueError(
                f"guest_name must contain both a first and last name (got '{v}')."
            )
        return " ".join(p.capitalize() for p in parts)

    # ── room_type ─────────────────────────────
    @field_validator("room_type")
    @classmethod
    def validate_room_type(cls, v: str) -> str:
        normalised = v.strip().title()
        if normalised not in VALID_ROOM_TYPES:
            raise ValueError(
                f"room_type must be exactly one of {sorted(VALID_ROOM_TYPES)}. Got '{v}'."
            )
        return normalised

    # ── date format helpers ───────────────────
    @staticmethod
    def _parse_date(value: str, field: str) -> date:
        if isinstance(value, date):
            return value
        try:
            return date.fromisoformat(value.strip())
        except ValueError:
            raise ValueError(
                f"{field} must be in ISO format YYYY-MM-DD. Got '{value}'."
            )

    @field_validator("check_in_date")
    @classmethod
    def validate_check_in(cls, v: str) -> str:
        parsed = BookingRecord._parse_date(v, "check_in_date")
        if parsed < date.today():
            raise ValueError(
                f"check_in_date must be today or a future date. Got '{v}' which is in the past."
            )
        return parsed.isoformat()

    @field_validator("check_out_date")
    @classmethod
    def validate_check_out(cls, v: str) -> str:
        parsed = BookingRecord._parse_date(v, "check_out_date")
        return parsed.isoformat()

    # ── cross-field: checkout after checkin ───
    @model_validator(mode="after")
    def checkout_after_checkin(self) -> "BookingRecord":
        ci = date.fromisoformat(self.check_in_date)
        co = date.fromisoformat(self.check_out_date)
        if co <= ci:
            raise ValueError(
                f"check_out_date ({self.check_out_date}) must be chronologically "
                f"after check_in_date ({self.check_in_date})."
            )
        return self
