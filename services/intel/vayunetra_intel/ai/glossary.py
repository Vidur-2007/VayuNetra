"""Fixed en/hi/te glossary and alert templates (B11).

Alerts are composed from engine values (NAQI, band, leading source, advice). The LLM translation of the English
alert must pass `check_translation`: every number kept, "NAQI" kept in Latin script, the glossary term for the
band present. Otherwise the deterministic template below is used, so Telugu alerts work with every LLM off.
"""
from __future__ import annotations

import re

BAND = {
    "good": {"en": "good", "hi": "अच्छा", "te": "మంచి"},
    "satisfactory": {"en": "satisfactory", "hi": "संतोषजनक", "te": "సంతృప్తికరం"},
    "moderate": {"en": "moderate", "hi": "मध्यम", "te": "మధ్యస్థం"},
    "poor": {"en": "poor", "hi": "खराब", "te": "పేలవం"},
    "very_poor": {"en": "very poor", "hi": "बहुत खराब", "te": "చాలా పేలవం"},
    "severe": {"en": "severe", "hi": "गंभीर", "te": "తీవ్రం"},
}

SOURCE = {
    "traffic": {"en": "traffic", "hi": "यातायात", "te": "ట్రాఫిక్"},
    "construction_dust": {"en": "construction dust", "hi": "निर्माण की धूल", "te": "నిర్మాణ ధూళి"},
    "industry": {"en": "industry", "hi": "उद्योग", "te": "పరిశ్రమలు"},
    "waste_burning": {"en": "waste burning", "hi": "कचरा जलाना", "te": "చెత్త కాల్చడం"},
    "biomass_burning": {"en": "burning of wood and leaves", "hi": "लकड़ी और पत्तियाँ जलाना", "te": "కట్టెలు, ఆకుల దహనం"},
    "road_dust": {"en": "road dust", "hi": "सड़क की धूल", "te": "రోడ్డు ధూళి"},
    "natural_dust": {"en": "natural dust", "hi": "प्राकृतिक धूल", "te": "సహజ ధూళి"},
    "regional_transport": {"en": "polluted air from outside the city", "hi": "शहर के बाहर से आई प्रदूषित हवा",
                           "te": "నగరం బయటి నుంచి వచ్చిన కలుషిత గాలి"},
    "household": {"en": "household fuel", "hi": "घरेलू ईंधन", "te": "గృహ ఇంధనం"},
    "other": {"en": "firecrackers or other smoke", "hi": "पटाखे या अन्य धुआँ", "te": "టపాసులు లేదా ఇతర పొగ"},
}

ADVICE = {
    "good": {"en": "Enjoy the outdoors.", "hi": "बाहर का आनंद लें।", "te": "బయట సమయం గడపవచ్చు."},
    "satisfactory": {"en": "Sensitive people should take care.", "hi": "संवेदनशील लोग सावधानी रखें।",
                     "te": "సున్నితమైన వారు జాగ్రత్తగా ఉండండి."},
    "moderate": {"en": "People with lung or heart disease should limit long outdoor activity.",
                 "hi": "फेफड़ों या हृदय रोग वाले लोग लंबी बाहरी गतिविधि सीमित करें।",
                 "te": "ఊపిరితిత్తులు లేదా గుండె జబ్బులు ఉన్నవారు ఎక్కువసేపు బయట ఉండకండి."},
    "poor": {"en": "Limit outdoor activity.", "hi": "बाहर की गतिविधि सीमित करें।",
             "te": "బయటి కార్యకలాపాలను తగ్గించండి."},
    "very_poor": {"en": "Avoid outdoor activity and keep windows closed.",
                  "hi": "बाहर की गतिविधि से बचें और खिड़कियाँ बंद रखें।",
                  "te": "బయటి కార్యకలాపాలను నివారించండి, కిటికీలు మూసి ఉంచండి."},
    "severe": {"en": "Stay indoors and keep windows closed.", "hi": "घर के अंदर रहें और खिड़कियाँ बंद रखें।",
               "te": "ఇంట్లోనే ఉండండి, కిటికీలు మూసి ఉంచండి."},
}

TEMPLATE = {
    "en": "{ward}: air quality {band} (NAQI {value}). Probable source: {source}. {advice}",
    "hi": "{ward}: वायु गुणवत्ता {band} (NAQI {value})। संभावित स्रोत: {source}। {advice}",
    "te": "{ward}: గాలి నాణ్యత {band} (NAQI {value}). సంభావ్య మూలం: {source}. {advice}",
}
TEMPLATE_NO_SOURCE = {
    "en": "{ward}: air quality {band} (NAQI {value}). {advice}",
    "hi": "{ward}: वायु गुणवत्ता {band} (NAQI {value})। {advice}",
    "te": "{ward}: గాలి నాణ్యత {band} (NAQI {value}). {advice}",
}


WARD_NAMES = {"kukatpally": {"hi": "कुकटपल्ली", "te": "కూకట్‌పల్లి"}, "sanathnagar": {"hi": "सनतनगर", "te": "సనత్‌నగర్"},
              "malkajgiri": {"hi": "मलकाजगिरी", "te": "మల్కాజ్‌గిరి"}, "uppal": {"hi": "उप्पल", "te": "ఉప్పల్"}}


def ward_name(ward_id: str, lang: str) -> str:
    """Ward name in the alert's script when known (demo wards), else the readable label."""
    return WARD_NAMES.get(ward_id, {}).get(lang) or ward_label(ward_id)


def ward_label(ward_id: str) -> str:
    """Readable ward label: slugs become title case; A's ids (W059) stay as they are."""
    return ward_id.replace("_", " ").title() if ward_id.islower() else ward_id


def compose(ward_id: str, naqi_value: float, band: str, source: str | None) -> dict[str, str]:
    """Deterministic alert in all three languages."""
    out = {}
    for lang in ("en", "hi", "te"):
        tpl = (TEMPLATE if source in SOURCE else TEMPLATE_NO_SOURCE)[lang]
        out[lang] = tpl.format(ward=ward_name(ward_id, lang), band=BAND[band][lang], value=f"{naqi_value:g}",
                               source=SOURCE.get(source, {}).get(lang, ""), advice=ADVICE[band][lang])
    return out


def glossary_for(band: str, source: str | None) -> dict[str, dict[str, str]]:
    g = {"NAQI": {"hi": "NAQI", "te": "NAQI"}, BAND[band]["en"]: {k: v for k, v in BAND[band].items() if k != "en"}}
    if source in SOURCE:
        g[SOURCE[source]["en"]] = {k: v for k, v in SOURCE[source].items() if k != "en"}
    return g


def _numbers(s: str) -> list[str]:
    return sorted(re.findall(r"\d+(?:\.\d+)?", s or ""))


def check_translation(en: str, translated: str, lang: str, band: str) -> list[str]:
    """Problems with a machine translation; empty list = accepted."""
    problems = []
    if _numbers(en) != _numbers(translated):
        problems.append("numbers changed")
    if "NAQI" in en and "NAQI" not in translated:
        problems.append("NAQI not kept in Latin script")
    if BAND[band][lang] not in translated:
        problems.append(f"band term '{BAND[band][lang]}' missing")
    script = {"hi": r"[ऀ-ॿ]", "te": r"[ఀ-౿]"}[lang]
    if not re.search(script, translated or ""):
        problems.append("not in the target script")
    return problems
