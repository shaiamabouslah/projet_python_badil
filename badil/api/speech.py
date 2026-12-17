import io
import json
import os
import re
import threading
from pathlib import Path

from badil.llm import get_client
from badil.paths import ROOT

MODEL = "whisper-large-v3-turbo"
MAX_BYTES = 10 * 1024 * 1024
MAX_SECONDS = 60
PROMPTS = {
    "fr": "Question d'un patient en Tunisie sur ses médicaments : Doliprane, Aprovel, Augmentin, Zyrtec, Efferalgan.",
    "en": "A patient in Tunisia asking about medicines: Doliprane, Aprovel, Augmentin, Zyrtec, Efferalgan.",
}
SILENCE_RE = re.compile(r"sous-titr|amara\.org|merci d'avoir regardé|thanks for watching|thank you for watching", re.I)

DERJA = "ar"
LANGUAGES = (*PROMPTS, DERJA)
VOSK_MODEL = Path(os.environ.get("BADIL_STT_MODEL", ROOT / "models" / "vosk-model-small-ar-tn-0.1-linto"))
VOSK_RATE = 16000
CHUNK_BYTES = 8000
DROPPED_TOKENS = {"<unk>", "[unk]", "<UNK>", "[noise]", "<noise>"}

_vosk = None
_vosk_lock = threading.Lock()


class AudioError(ValueError):
    pass


def derja_available() -> bool:
    try:
        import av  # noqa: F401
        import vosk  # noqa: F401
    except ImportError:
        return False
    return (VOSK_MODEL / "am" / "final.mdl").exists()


def vosk_model():
    global _vosk
    if _vosk is None:
        with _vosk_lock:
            if _vosk is None:
                from vosk import Model, SetLogLevel
                SetLogLevel(-1)
                _vosk = Model(str(VOSK_MODEL))
    return _vosk


def to_pcm(audio: bytes) -> bytes:
    import av
    try:
        with av.open(io.BytesIO(audio)) as container:
            stream = next(s for s in container.streams if s.type == "audio")
            resampler = av.AudioResampler(format="s16", layout="mono", rate=VOSK_RATE)
            chunks = []
            for frame in container.decode(stream):
                chunks.extend(f.to_ndarray().tobytes() for f in resampler.resample(frame))
            chunks.extend(f.to_ndarray().tobytes() for f in resampler.resample(None))
    except (av.error.FFmpegError, StopIteration) as error:
        raise AudioError("unreadable audio") from error
    pcm = b"".join(chunks)
    if len(pcm) / 2 / VOSK_RATE > MAX_SECONDS:
        raise AudioError("audio too long")
    return pcm


def clean(text: str) -> str:
    return " ".join(t for t in text.split() if t not in DROPPED_TOKENS)


def transcribe_derja(audio: bytes) -> str:
    from vosk import KaldiRecognizer
    pcm = to_pcm(audio)
    recognizer = KaldiRecognizer(vosk_model(), VOSK_RATE)
    parts = []
    for start in range(0, len(pcm), CHUNK_BYTES):
        if recognizer.AcceptWaveform(pcm[start:start + CHUNK_BYTES]):
            parts.append(json.loads(recognizer.Result()).get("text", ""))
    parts.append(json.loads(recognizer.FinalResult()).get("text", ""))
    return clean(" ".join(parts))


def transcribe(audio: bytes, filename: str, language: str) -> str:
    if language == DERJA:
        return transcribe_derja(audio)
    response = get_client().audio.transcriptions.create(
        file=(filename, audio), model=MODEL, language=language, prompt=PROMPTS[language], temperature=0,
        response_format="json",
    )
    text = (response.text or "").strip()
    return "" if SILENCE_RE.search(text) else text
