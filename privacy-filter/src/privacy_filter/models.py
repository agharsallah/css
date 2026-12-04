"""The module's contract: what goes in and what comes out."""

from typing import Literal

from pydantic import BaseModel, Field

# Every kind of personal data the filter knows. The placeholder in the clean text is [TYPE_n].
EntityType = Literal[
    "NAME",  # person names (customer, relatives, doctor by name)
    "AHV",  # Swiss social security number 756.xxxx.xxxx.xx
    "INSURANCE_NUMBER",  # policy / customer / insurance-card number
    "ID_NUMBER",  # any other long number that identifies someone
    "IBAN",
    "PHONE",
    "EMAIL",
    "ADDRESS",  # street + number, postal code + town of a person
    "BIRTHDATE",
    "HEALTH",  # diagnoses, illnesses, treatments of a person: sensitive data (revDSG Art. 5)
    "OTHER",  # anything else that identifies a person (employer, licence plate, ...)
]

ENTITY_TYPES: tuple[str, ...] = EntityType.__args__  # type: ignore[attr-defined]


class FilterRequest(BaseModel):
    text: str = Field(..., description="Transcript from speech-to-text, in Standard German, French or Italian.")
    lang: str = Field("de", description="de, fr, it or en")


class Entity(BaseModel):
    """One piece of personal data that was removed. The original value is never part of the output."""

    type: EntityType
    placeholder: str  # e.g. "[NAME_1]"
    source: Literal["regex", "llm"]


class FilterResult(BaseModel):
    clean_text: str
    pii_found: bool  # the orchestrator uses this to switch to HANDOVER
    categories: list[EntityType]  # distinct types found, in order of appearance
    entities: list[Entity]
    llm_checked: bool  # False when Apertus was not configured or failed: only the regex layer ran
