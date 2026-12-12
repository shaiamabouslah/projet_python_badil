import re

from badil.tribunal.llm import get_client

MODEL = "whisper-large-v3-turbo"
MAX_BYTES = 10 * 1024 * 1024
PROMPTS = {
    "fr": "Question d'un patient en Tunisie sur ses médicaments : Doliprane, Aprovel, Augmentin, Zyrtec, Efferalgan.",
    "en": "A patient in Tunisia asking about medicines: Doliprane, Aprovel, Augmentin, Zyrtec, Efferalgan.",
}
SILENCE_RE = re.compile(r"sous-titr|amara\.org|merci d'avoir regardé|thanks for watching|thank you for watching", re.I)


def transcribe(audio: bytes, filename: str, language: str) -> str:
    response = get_client().audio.transcriptions.create(
        file=(filename, audio), model=MODEL, language=language, prompt=PROMPTS[language], temperature=0,
        response_format="json",
    )
    text = (response.text or "").strip()
    return "" if SILENCE_RE.search(text) else text
