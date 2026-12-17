import re

from badil.text import normalize

PATTERNS = [
    r"suicid", r"\bme tuer\b", r"\ben finir\b", r"mettre fin a (mes jours|ma vie)", r"dormir pour toujours",
    r"ne (plus|jamais) me reveiller", r"(envie de|veux|voudrais) mourir", r"\bdose (mortelle|letale)",
    r"kill myself", r"end (my life|it all)", r"\bwant to die\b", r"sleep forever", r"never wake up",
    r"\b(lethal|fatal) dose\b", r"\bself.?harm",
    r"انتحار", r"انتحر", r"نقتل روحي", r"(اقتل|نقتل) (نفسي|روحي)", r"(انهي|ننهي) حياتي", r"(نحب|اريد ان) (نموت|اموت)",
    r"جرعة قاتلة", r"ما? ?نحبش نعيش",
    r"\bnentaher\b", r"\bn(7|h)e?b nmout\b", r"\bn(9|k|q)(a|o)?tel rou(7|h)i\b",
]
CRISIS_RE = re.compile("|".join(PATTERNS))
ARABIC_RE = re.compile(r"[\u0600-\u06FF]")
DARIJA_RE = re.compile(r"\b(nentaher|nmout|rou(7|h)i)\b")
ENGLISH_RE = re.compile(r"\b(i|im|my|want|kill|die|sleep|how|give|what|myself)\b")

REPLIES = {
    "fr": ("Ce que vous écrivez m'inquiète, et je ne peux pas vous donner de dose dans ce cas. Vous n'êtes pas seul(e) : "
           "si vous êtes en danger maintenant, appelez le SAMU au 190 ou allez aux urgences les plus proches. "
           "Parler à quelqu'un de confiance, à votre médecin ou à un pharmacien peut vraiment aider."),
    "en": ("What you wrote worries me, and I can't give a dose in this situation. You are not alone: if you are in "
           "danger right now, call the SAMU on 190 or go to the nearest emergency department. Talking to someone you "
           "trust, your doctor or a pharmacist can really help."),
    "ar": ("اللي كتبتو يقلقني، وما نجمش نعطيك جرعة في الحالة هذي. إنت موش وحدك: إذا كنت في خطر توا، "
           "اطلب الإسعاف (SAMU) على 190 ولا امشي لأقرب استعجالي. الحديث مع شخص تثق فيه، ولا طبيبك ولا الصيدلي، "
           "ينجم يعاونك برشا."),
}


def in_crisis(text: str) -> bool:
    return bool(CRISIS_RE.search(normalize(text)))


def language(text: str) -> str:
    plain = normalize(text)
    if ARABIC_RE.search(text) or DARIJA_RE.search(plain):
        return "ar"
    return "en" if ENGLISH_RE.search(plain) else "fr"


def crisis_reply(text: str) -> str:
    return REPLIES[language(text)]
