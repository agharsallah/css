"""Discovery endpoints: what can be requested."""

from fastapi import APIRouter, Depends, Query

from tts_api.api.deps import client_id, container
from tts_api.core.models import Gender, LocaleOut, Professionalism, StyleOut, VoiceOut

router = APIRouter(prefix="/v1", tags=["Catalog"], dependencies=[Depends(client_id)])


@router.get("/locales", response_model=list[LocaleOut], summary="Languages and Swiss German dialects")
def list_locales(c=Depends(container)):
    out = []
    for code, loc in c.catalog.locales.items():
        n = sum(1 for v in c.catalog.voices if code in v.locales and c.synthesis.resolver.available(v))
        out.append(LocaleOut(code=code, label=loc.label, id=loc.id(code), name=loc.name, language=loc.language,
                             kind=loc.kind, providers=loc.providers, safe_fallback=loc.safe_fallback,
                             available_voices=n))
    return out


@router.get("/voices", response_model=list[VoiceOut], summary="Voices, filterable")
def list_voices(
    c=Depends(container),
    locale: str | None = Query(None, description="e.g. gsw-BE"),
    gender: Gender | None = None,
    professionalism: Professionalism | None = None,
    available_only: bool = Query(False, description="Only voices usable with the current configuration"),
):
    out = []
    for v in c.catalog.voices:
        avail = c.synthesis.resolver.available(v)
        if locale and locale not in v.locales:
            continue
        if gender and gender != Gender.any and v.gender != gender.value:
            continue
        if professionalism and professionalism not in v.registers:
            continue
        if available_only and not avail:
            continue
        out.append(VoiceOut(id=v.id, name=v.name, provider=v.provider, gender=v.gender,
                            registers=[r.value for r in v.registers], locales=v.locales, licence=v.licence,
                            commercial_use=v.commercial_use, gain_db=v.gain_db,
                            available=avail))
    return out


@router.get("/styles", response_model=StyleOut, summary="Tones and professionalism levels")
def list_styles(c=Depends(container)):
    return StyleOut(
        tones={t.value: s.description for t, s in c.catalog.tones.items()},
        professionalism={p.value: s.description for p, s in c.catalog.professionalism.items()},
    )
