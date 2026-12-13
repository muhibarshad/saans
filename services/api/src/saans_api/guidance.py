"""Deterministic health guidance per US AQI category and group (English + Urdu).

Based on US EPA AQI guidance for particle pollution (AirNow "Activity Guide").
The text is fixed: the AI agent may only quote it, never invent advice.
Urdu text should be reviewed by a native speaker before launch.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Literal

from saans_ml.aqi import Category

Language = Literal["en", "ur"]


class Group(StrEnum):
    GENERAL = "general"
    SENSITIVE = "children_elderly"
    RESPIRATORY = "asthma_heart"
    OUTDOOR_WORKERS = "outdoor_workers"
    SCHOOLS = "schools"


DISCLAIMER = {
    "en": "This is general information, not medical advice. If you have symptoms, see a doctor.",
    "ur": "یہ عمومی معلومات ہیں، طبی مشورہ نہیں۔ اگر طبیعت خراب ہو تو ڈاکٹر سے رجوع کریں۔",
}

CATEGORY_NAMES_UR = {
    Category.GOOD: "اچھی",
    Category.MODERATE: "درمیانی",
    Category.USG: "حساس افراد کے لیے مضر",
    Category.UNHEALTHY: "مضرِ صحت",
    Category.VERY_UNHEALTHY: "انتہائی مضرِ صحت",
    Category.HAZARDOUS: "خطرناک",
}

G, M, S, U, V, H = (
    Category.GOOD,
    Category.MODERATE,
    Category.USG,
    Category.UNHEALTHY,
    Category.VERY_UNHEALTHY,
    Category.HAZARDOUS,
)

_EN: dict[Category, dict[Group, str]] = {
    G: {
        Group.GENERAL: "Air quality is good. Enjoy outdoor activities.",
        Group.SENSITIVE: "No precautions needed. A good time for outdoor play and walks.",
        Group.RESPIRATORY: "No special precautions. Keep your usual medicines with you.",
        Group.OUTDOOR_WORKERS: "Normal outdoor work is fine.",
        Group.SCHOOLS: "Outdoor assembly, sports and recess are fine.",
    },
    M: {
        Group.GENERAL: "Air quality is acceptable. Most people can be active outdoors.",
        Group.SENSITIVE: "Fine for most children and older adults. Unusually sensitive people "
        "should cut back on long or heavy outdoor exertion.",
        Group.RESPIRATORY: "If you are unusually sensitive, reduce long or heavy outdoor "
        "exertion and watch for coughing or shortness of breath.",
        Group.OUTDOOR_WORKERS: "Normal work is fine; take breaks if you feel unwell.",
        Group.SCHOOLS: "Outdoor activities are fine; let sensitive students take it easy.",
    },
    S: {
        Group.GENERAL: "Most people are fine. Consider shorter outdoor workouts.",
        Group.SENSITIVE: "Children and older adults should reduce long or heavy outdoor "
        "exertion and take more breaks.",
        Group.RESPIRATORY: "Reduce long or heavy outdoor exertion. Keep your reliever inhaler "
        "or medicines with you and follow your action plan.",
        Group.OUTDOOR_WORKERS: "Take more breaks, do heavy tasks when PM2.5 is lower, and "
        "consider a well-fitted N95/KN95 mask.",
        Group.SCHOOLS: "Move heavy sports indoors or shorten them; give sensitive students "
        "indoor options.",
    },
    U: {
        Group.GENERAL: "Everyone should reduce long or heavy outdoor exertion. Wear an "
        "N95/KN95 mask outside and keep windows closed when the air is worst.",
        Group.SENSITIVE: "Children and older adults should avoid long or heavy outdoor "
        "exertion; keep play and walks short and indoors if possible.",
        Group.RESPIRATORY: "Avoid long or heavy outdoor exertion. Stay indoors as much as "
        "possible, keep medicines close, and seek care if symptoms worsen.",
        Group.OUTDOOR_WORKERS: "Shorten heavy work outdoors, rotate tasks, take frequent "
        "breaks indoors and wear an N95/KN95 mask.",
        Group.SCHOOLS: "Hold assembly, PE and recess indoors. Keep windows closed and run "
        "air purifiers if available.",
    },
    V: {
        Group.GENERAL: "Avoid long or heavy outdoor exertion. Stay indoors with windows "
        "closed; use an air purifier if you have one; wear an N95/KN95 mask outside.",
        Group.SENSITIVE: "Children and older adults should stay indoors and avoid all "
        "physical activity outside.",
        Group.RESPIRATORY: "Avoid all outdoor physical activity. Stay indoors, keep "
        "medicines close, and contact a doctor if breathing gets harder.",
        Group.OUTDOOR_WORKERS: "Avoid heavy outdoor work. If work must continue, use "
        "N95/KN95 masks, short shifts and frequent indoor breaks.",
        Group.SCHOOLS: "Keep all activities indoors with windows closed. Consider "
        "rescheduling outdoor events.",
    },
    H: {
        Group.GENERAL: "Health emergency conditions. Everyone should avoid all outdoor "
        "physical activity and stay indoors with windows closed.",
        Group.SENSITIVE: "Children and older adults must remain indoors and keep activity "
        "levels low.",
        Group.RESPIRATORY: "Remain indoors and keep activity low. Follow your action plan "
        "and seek medical help quickly if symptoms appear.",
        Group.OUTDOOR_WORKERS: "Stop non-essential outdoor work. Essential work only with "
        "N95/KN95 masks and very short exposure.",
        Group.SCHOOLS: "No outdoor activities. Follow government notices on school "
        "closures or online classes.",
    },
}

_UR: dict[Category, dict[Group, str]] = {
    G: {
        Group.GENERAL: "ہوا صاف ہے۔ باہر کی سرگرمیوں سے لطف اٹھائیں۔",
        Group.SENSITIVE: "کسی احتیاط کی ضرورت نہیں۔ بچوں کے کھیلنے اور سیر کا اچھا وقت ہے۔",
        Group.RESPIRATORY: "خاص احتیاط کی ضرورت نہیں۔ اپنی معمول کی دوائیں ساتھ رکھیں۔",
        Group.OUTDOOR_WORKERS: "معمول کے مطابق کام کریں۔",
        Group.SCHOOLS: "اسمبلی، کھیل اور بریک باہر کر سکتے ہیں۔",
    },
    M: {
        Group.GENERAL: "ہوا قابلِ قبول ہے۔ زیادہ تر لوگ باہر سرگرم رہ سکتے ہیں۔",
        Group.SENSITIVE: "زیادہ تر بچوں اور بزرگوں کے لیے ٹھیک ہے۔ بہت حساس افراد لمبی یا سخت "
        "ورزش کم کریں۔",
        Group.RESPIRATORY: "اگر آپ زیادہ حساس ہیں تو باہر لمبی یا سخت ورزش کم کریں اور کھانسی یا "
        "سانس پھولنے پر نظر رکھیں۔",
        Group.OUTDOOR_WORKERS: "معمول کا کام ٹھیک ہے؛ طبیعت خراب ہو تو وقفہ لیں۔",
        Group.SCHOOLS: "باہر کی سرگرمیاں ٹھیک ہیں؛ حساس طلبہ کو آرام سے کھیلنے دیں۔",
    },
    S: {
        Group.GENERAL: "زیادہ تر لوگ ٹھیک ہیں۔ باہر ورزش کا وقت کم رکھیں۔",
        Group.SENSITIVE: "بچے اور بزرگ باہر لمبی یا سخت جسمانی سرگرمی کم کریں اور زیادہ وقفے لیں۔",
        Group.RESPIRATORY: "باہر لمبی یا سخت ورزش کم کریں۔ انہیلر اور دوائیں ساتھ رکھیں اور اپنے "
        "ڈاکٹر کے بتائے ہوئے منصوبے پر عمل کریں۔",
        Group.OUTDOOR_WORKERS: "زیادہ وقفے لیں، بھاری کام اس وقت کریں جب آلودگی کم ہو، اور "
        "N95/KN95 ماسک استعمال کریں۔",
        Group.SCHOOLS: "سخت کھیل اندر منتقل کریں یا کم کریں؛ حساس طلبہ کو اندر رہنے کا موقع دیں۔",
    },
    U: {
        Group.GENERAL: "سب لوگ باہر لمبی یا سخت جسمانی سرگرمی کم کریں۔ باہر N95/KN95 ماسک "
        "پہنیں اور آلودگی زیادہ ہونے پر کھڑکیاں بند رکھیں۔",
        Group.SENSITIVE: "بچے اور بزرگ باہر لمبی یا سخت سرگرمی سے پرہیز کریں؛ کھیل اور سیر مختصر "
        "رکھیں اور ہو سکے تو گھر کے اندر رہیں۔",
        Group.RESPIRATORY: "باہر لمبی یا سخت ورزش سے پرہیز کریں۔ زیادہ وقت گھر کے اندر گزاریں، "
        "دوائیں قریب رکھیں اور علامات بڑھیں تو ڈاکٹر سے رجوع کریں۔",
        Group.OUTDOOR_WORKERS: "باہر بھاری کام کا وقت کم کریں، بار بار اندر وقفہ لیں اور "
        "N95/KN95 ماسک پہنیں۔",
        Group.SCHOOLS: "اسمبلی، پی ٹی اور بریک کمروں کے اندر کریں۔ کھڑکیاں بند رکھیں اور ایئر "
        "پیوریفائر ہو تو چلائیں۔",
    },
    V: {
        Group.GENERAL: "باہر لمبی یا سخت سرگرمی سے پرہیز کریں۔ کھڑکیاں بند کر کے گھر کے اندر "
        "رہیں، ایئر پیوریفائر ہو تو چلائیں اور باہر N95/KN95 ماسک پہنیں۔",
        Group.SENSITIVE: "بچے اور بزرگ گھر کے اندر رہیں اور باہر ہر قسم کی جسمانی سرگرمی سے بچیں۔",
        Group.RESPIRATORY: "باہر ہر قسم کی جسمانی سرگرمی سے پرہیز کریں۔ گھر کے اندر رہیں، دوائیں "
        "قریب رکھیں اور سانس لینے میں دشواری ہو تو ڈاکٹر سے رابطہ کریں۔",
        Group.OUTDOOR_WORKERS: "باہر بھاری کام سے پرہیز کریں۔ کام ضروری ہو تو N95/KN95 ماسک، "
        "مختصر شفٹ اور بار بار اندر وقفہ لیں۔",
        Group.SCHOOLS: "تمام سرگرمیاں کھڑکیاں بند کر کے اندر کریں۔ باہر کی تقریبات ملتوی کرنے پر "
        "غور کریں۔",
    },
    H: {
        Group.GENERAL: "ہنگامی صورتحال۔ سب لوگ باہر ہر قسم کی جسمانی سرگرمی سے پرہیز کریں اور "
        "کھڑکیاں بند کر کے گھر کے اندر رہیں۔",
        Group.SENSITIVE: "بچے اور بزرگ لازماً گھر کے اندر رہیں اور سرگرمی کم رکھیں۔",
        Group.RESPIRATORY: "گھر کے اندر رہیں اور سرگرمی کم رکھیں۔ اپنے منصوبے پر عمل کریں اور "
        "علامات ظاہر ہوں تو فوراً طبی مدد لیں۔",
        Group.OUTDOOR_WORKERS: "غیر ضروری بیرونی کام روک دیں۔ ضروری کام صرف N95/KN95 ماسک کے "
        "ساتھ اور بہت کم وقت کے لیے کریں۔",
        Group.SCHOOLS: "باہر کوئی سرگرمی نہ کریں۔ اسکول بند ہونے یا آن لائن کلاسوں کے بارے میں "
        "حکومتی ہدایات پر عمل کریں۔",
    },
}

GUIDANCE: dict[Language, dict[Category, dict[Group, str]]] = {"en": _EN, "ur": _UR}


def category_from_label(label: str) -> Category:
    """Accept 'Unhealthy', 'very_unhealthy', 'USG', etc."""
    norm = label.strip().lower().replace("_", " ").replace("-", " ")
    aliases = {"usg": Category.USG, "unhealthy for sensitive groups": Category.USG}
    if norm in aliases:
        return aliases[norm]
    for cat in Category:
        if cat.label.lower() == norm:
            return cat
    raise ValueError(f"unknown AQI category: {label!r}")


def get_guidance(category: Category, group: Group, language: Language = "en") -> str:
    return GUIDANCE[language][category][group]


def guidance_with_disclaimer(category: Category, group: Group, language: Language = "en") -> str:
    return f"{get_guidance(category, group, language)} {DISCLAIMER[language]}"


def one_liner(category: Category, language: Language = "en") -> str:
    """Short advice for the general public (hero card, alerts)."""
    return get_guidance(category, Group.GENERAL, language)
