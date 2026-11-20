"""
Griffin's voice: a question asked by speaking (in Amharic or English, transcribed by Gemini) and an answer read
aloud with Gemini's text-to-speech. The answer's Markdown is turned into plain
sentences first (charts are named, code is skipped, table rows are read cell by cell), then cut into parts so the
first one is ready quickly and the next is prepared while the one before plays.

Configuration (environment, never committed):
  GEMINI_API_KEY     the Gemini API key (the same one Griffin answers with)
  GEMINI_TTS_MODEL   optional, moves a speech model to the front
  GEMINI_TTS_VOICE   optional, one of Gemini's prebuilt voices, defaults to Charon
"""

# Python imports
import base64
import json
import os
import re
import struct
import time

# Module imports
from .assistant import AssistantUnavailable, ModelBusy, generate, model_order, resting

# Fastest first; each has its own rate limit, so a busy one is skipped for the next.
TTS_MODELS = (
    "gemini-3.8-flash-tts",
    "gemini-3.8-flash-lite-tts",
    "gemini-3.1-flash-tts-preview",
    "gemini-2.5-flash-preview-tts",
)
DEFAULT_VOICE = "Charon"
# the first part is short so the voice starts within seconds; each next one is twice as long (up to PART_CHARS),
# so it's ready before the one before it has been said (a part takes about a third of its length to prepare)
# On Gemini's free tier each speech model allows only 10 requests a day, so the later parts are long: fewer requests.
FIRST_PART_CHARS = 280
PART_CHARS = 1400
SPEECH_BUDGET_SECONDS = 60
# a part usually takes about 7 seconds plus a second per 60 characters, but now and then Gemini stalls for a minute:
# a call that runs well past the usual is given up and tried again (then on the next model)
SPEECH_TIMEOUT_BASE_SECONDS = 10
SPEECH_TIMEOUT_CHARS_PER_SECOND = 40

FENCE = re.compile(r"^\s*(```|~~~)\s*([\w-]*)")
HEADING = re.compile(r"^\s{0,3}#{1,6}\s+(.*?)\s*#*\s*$")
LIST_ITEM = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")
RULE = re.compile(r"^\s*([-*_])(\s*\1){2,}\s*$")
TABLE_DIVIDER = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$")
IMAGE = re.compile(r"!\[([^\]]*)\]\([^)]*\)")
LINK = re.compile(r"\[([^\]]+)\]\([^)]*\)")
URL = re.compile(r"https?://\S+")
HTML_TAG = re.compile(r"</?[a-zA-Z][^>]*>")
EMPHASIS = re.compile(r"(?<!\w)(\*\*|__|\*|_|~~)(?=\S)(.+?)(?<=\S)\1(?!\w)")
# with Amharic's full stop (።), question mark (፧) and paragraph mark (፨)
SENTENCE_END = re.compile(r"[.!?:;…።፧፨][\"'”’)\]]*$")
ETHIOPIC = re.compile(r"[\u1200-\u137f]")
SENTENCE_BREAK = re.compile(r"(?<=[.!?…።፧፨])\s*(?=\S)")
SYMBOLS = {"→": " to ", "←": " from ", "≈": " about ", "≥": " at least ", "≤": " at most ", "±": " plus or minus "}


def plain_inline(text):
    """One line of Markdown as it should be said: link and image text kept, markup and addresses dropped."""
    text = IMAGE.sub(r"\1", text)
    text = LINK.sub(r"\1", text)
    text = URL.sub("", text)
    text = HTML_TAG.sub("", text)
    text = text.replace("`", "")
    previous = None
    while previous != text:  # nested emphasis (***both***) takes more than one pass
        previous, text = text, EMPHASIS.sub(r"\2", text)
    # state names like on_hold are said as words
    text = re.sub(r"(?<=[A-Za-z])_(?=[A-Za-z])", " ", text)
    for symbol, words in SYMBOLS.items():
        text = text.replace(symbol, words)
    return re.sub(r"\s+", " ", text).strip()


def sentence(text):
    """A line that ends without punctuation gets a full stop, so the voice pauses after headings and list items."""
    if not text or SENTENCE_END.search(text):
        return text
    # an Amharic line ends with Amharic's full stop
    return f"{text}።" if ETHIOPIC.search(text[-1]) else f"{text}."


def table_cells(line):
    return [plain_inline(cell) for cell in line.strip().strip("|").split("|")]


def chart_sentence(source):
    """A chart is named rather than read: its numbers are already in the answer's text."""
    try:
        spec = json.loads(source)
    except ValueError:
        return ""
    title = spec.get("title") if isinstance(spec, dict) else None
    return sentence(f"The chart shows {plain_inline(title)}") if isinstance(title, str) and title.strip() else ""


def speakable_text(markdown):
    """Griffin's Markdown answer as plain text to read aloud, one paragraph or item per line."""
    lines, fence, fence_language, fence_lines, header = [], None, "", [], None
    for raw in (markdown or "").splitlines():
        opening = FENCE.match(raw)
        if fence:
            if opening and opening.group(1) == fence:
                if fence_language == "chart":
                    lines.append(chart_sentence("\n".join(fence_lines)))
                fence, fence_lines = None, []
            else:
                fence_lines.append(raw)
            continue
        if opening:
            # code isn't read out; a chart is named
            fence, fence_language, fence_lines = opening.group(1), opening.group(2).lower(), []
            continue

        line = raw.strip()
        if not line.startswith("|"):
            header = None
        if not line or RULE.match(line):
            continue
        if line.startswith("|"):
            if TABLE_DIVIDER.match(line):
                continue
            cells = table_cells(line)
            if header is None:
                header = cells
                continue
            # each row is said as "column: value" pairs
            pairs = [f"{name}: {value}" if name else value for name, value in zip(header, cells) if value]
            lines.append(sentence(", ".join(pairs)))
            continue

        heading = HEADING.match(line)
        if heading:
            lines.append(sentence(plain_inline(heading.group(1))))
            continue
        line = LIST_ITEM.sub("", line.lstrip("> ").strip())
        lines.append(sentence(plain_inline(line)))
    return "\n".join(line for line in lines if line)


def split_long(text, limit):
    """A paragraph longer than a part, cut at sentence ends (or, for one huge sentence, between words)."""
    pieces = []
    for piece in SENTENCE_BREAK.split(text):
        while len(piece) > limit:
            cut = piece.rfind(" ", 0, limit)
            cut = cut if cut > 0 else limit
            pieces.append(piece[:cut].strip())
            piece = piece[cut:].strip()
        if piece:
            pieces.append(piece)
    return pieces


def speech_parts(text, first=FIRST_PART_CHARS, size=PART_CHARS):
    """The text cut into parts to say one after another, never mid-sentence unless a sentence is longer than a part."""
    parts, current = [], ""

    def limit():
        return min(size, first * 2 ** len(parts))

    for paragraph in text.splitlines():
        for piece in split_long(paragraph.strip(), limit()):
            if current and len(current) + 1 + len(piece) > limit():
                parts.append(current)
                current = piece
            else:
                current = f"{current}\n{piece}" if current else piece
    if current:
        parts.append(current)
    return parts


def wav_from_pcm(pcm, rate=24000, channels=1, bits=16):
    """Gemini's raw PCM (audio/L16) wrapped in a WAV header so a browser can play it."""
    block = channels * bits // 8
    header = struct.pack(
        "<4sI4s4sIHHIIHH4sI",
        b"RIFF",
        36 + len(pcm),
        b"WAVE",
        b"fmt ",
        16,
        1,
        channels,
        rate,
        rate * block,
        block,
        bits,
        b"data",
        len(pcm),
    )
    return header + pcm


def playable_audio(inline_data):
    """(bytes, mime type) a browser can play, from Gemini's inlineData; None when it holds no audio."""
    data, mime = inline_data.get("data"), str(inline_data.get("mimeType", ""))
    if not data or not mime.startswith("audio/"):
        return None
    audio = base64.b64decode(data)
    # raw PCM is named audio/L16 or audio/l16 depending on the model
    if mime.lower().startswith(("audio/l16", "audio/pcm")):
        rate = re.search(r"rate=(\d+)", mime)
        return wav_from_pcm(audio, rate=int(rate.group(1)) if rate else 24000), "audio/wav"
    return audio, mime.split(";")[0]


def speech_timeout(text):
    return SPEECH_TIMEOUT_BASE_SECONDS + len(text) / SPEECH_TIMEOUT_CHARS_PER_SECOND


def tts_model_order():
    preferred = os.environ.get("GEMINI_TTS_MODEL", "")
    ordered = [preferred, *(model for model in TTS_MODELS if model != preferred)] if preferred else list(TTS_MODELS)
    return [model for model in ordered if not resting(model)]


def voice_unavailable_message():
    """Why Gemini's voice can't read right now, in words the executive can act on."""
    rests = [resting(model) for model in TTS_MODELS]
    if all(rest and rest["reason"] == "daily_quota" for rest in rests):
        hours = max(1, round((min(rest["until"] for rest in rests) - time.time()) / 3600))
        return (
            "Griffin's voice has used today's free Gemini allowance. It's back in about "
            f"{hours} hour{'s' if hours != 1 else ''}; turning on billing for the Google AI project removes this limit."
        )
    return "Griffin's voice is busy right now."


def speak(text):
    """One part of an answer said aloud: {"audio": bytes, "mime_type": str, "model": str}."""
    api_key = os.environ.get("GEMINI_API_KEY", "")
    if not api_key:
        raise AssistantUnavailable("Griffin's voice isn't set up yet. Ask an administrator to configure it.")
    voice = os.environ.get("GEMINI_TTS_VOICE", "") or DEFAULT_VOICE
    payload = {
        "contents": [{"role": "user", "parts": [{"text": text}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}},
        },
    }
    deadline = time.monotonic() + SPEECH_BUDGET_SECONDS
    for model in tts_model_order():
        if time.monotonic() > deadline:
            break
        try:
            body = generate(api_key, model, payload, deadline, request_timeout=speech_timeout(text))
        except ModelBusy:
            continue
        parts = ((body.get("candidates") or [{}])[0].get("content") or {}).get("parts") or []
        for part in parts:
            audio = playable_audio(part.get("inlineData") or {})
            if audio:
                return {"audio": audio[0], "mime_type": audio[1], "model": model}
    raise AssistantUnavailable(voice_unavailable_message())


TRANSCRIBE_BUDGET_SECONDS = 40
TRANSCRIBE_REQUEST_TIMEOUT_SECONDS = 20
TRANSCRIBE_INSTRUCTION = (
    "Transcribe this spoken question to Griffin, an executive's assistant, exactly as it was said. The speaker "
    "talks in Amharic, English, or both mixed: write Amharic words in Ethiopic (Ge'ez) script and English words in "
    "Latin letters, keeping names and numbers as said. Return only the transcript, with no quotes, notes or "
    "translation. If nobody speaks, return nothing."
)


def transcribe(audio, mime_type):
    """A spoken question (Amharic, English or both) as text, by Griffin's own models; "" when nothing was said."""
    api_key = os.environ.get("GEMINI_API_KEY", "")
    if not api_key:
        raise AssistantUnavailable("Griffin isn't set up yet. Ask an administrator to configure it.")
    payload = {
        "contents": [
            {
                "role": "user",
                "parts": [
                    {"inlineData": {"mimeType": mime_type, "data": base64.b64encode(audio).decode("ascii")}},
                    {"text": TRANSCRIBE_INSTRUCTION},
                ],
            }
        ]
    }
    deadline = time.monotonic() + TRANSCRIBE_BUDGET_SECONDS
    for model in model_order():
        if time.monotonic() > deadline:
            break
        try:
            body = generate(api_key, model, payload, deadline, request_timeout=TRANSCRIBE_REQUEST_TIMEOUT_SECONDS)
        except ModelBusy:
            continue
        parts = ((body.get("candidates") or [{}])[0].get("content") or {}).get("parts") or []
        return "".join(part.get("text", "") for part in parts if not part.get("thought")).strip()
    raise AssistantUnavailable("Griffin couldn't listen right now. Try again in a minute, or type your question.")
