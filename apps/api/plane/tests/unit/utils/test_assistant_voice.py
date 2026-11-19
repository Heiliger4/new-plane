"""How Griffin's answers are turned into speech: what is said, in which parts, and the audio that comes back."""

import base64
import struct
from unittest import mock

import pytest
from django.core.cache import cache

from plane.utils.ceo_assistant import assistant, voice


@pytest.fixture(autouse=True)
def clean_rests():
    keys = [assistant.REST_CACHE_KEY.format(model=model) for model in voice.TTS_MODELS]
    cache.delete_many(keys)
    yield
    cache.delete_many(keys)


def tts_reply(mime_type="audio/wav", data=b"RIFFaudio"):
    response = mock.Mock(status_code=200)
    response.json.return_value = {
        "candidates": [
            {"content": {"parts": [{"inlineData": {"mimeType": mime_type, "data": base64.b64encode(data).decode()}}]}}
        ]
    }
    return response


@pytest.mark.unit
class TestSpeakableText:
    def test_markdown_is_said_as_plain_sentences(self):
        answer = (
            "**Bottom line**: delivery is *at risk*.\n\n"
            "### What the numbers say\n"
            "- Core Banking finished 18 items (vs 11 → up 64%)\n"
            "1. `on_hold` items: 6, see [the board](https://example.com/board)\n"
            "> Move four items to __Sara__\n"
            "---\n"
        )
        assert voice.speakable_text(answer).splitlines() == [
            "Bottom line: delivery is at risk.",
            "What the numbers say.",
            "Core Banking finished 18 items (vs 11 to up 64%).",
            "on hold items: 6, see the board.",
            "Move four items to Sara.",
        ]

    def test_charts_are_named_and_code_is_skipped(self):
        answer = (
            "Done this month:\n"
            '```chart\n{"type": "bar", "title": "Completed by week", "labels": [], "series": []}\n```\n'
            '```chart\n{"type": "pie"}\n```\n'
            "```chart\nnot json\n```\n"
            "```sql\nSELECT 1;\n```\n"
            "That's all"
        )
        assert voice.speakable_text(answer).splitlines() == [
            "Done this month:",
            "The chart shows Completed by week.",
            "That's all.",
        ]

    def test_table_rows_are_read_cell_by_cell(self):
        answer = "| Person | Overdue |\n|---|---:|\n| Abebe | 14 |\n| Sara | |\n\nAfter the table"
        assert voice.speakable_text(answer).splitlines() == [
            "Person: Abebe, Overdue: 14.",
            "Person: Sara.",
            "After the table.",
        ]

    def test_a_line_ending_in_a_quote_keeps_its_own_full_stop(self):
        assert voice.speakable_text('It blocks the "Nightly restore test."') == 'It blocks the "Nightly restore test."'
        assert voice.speakable_text("Done (see the board)") == "Done (see the board)."

    def test_amharic_lines_end_with_amharic_full_stops(self):
        answer = "**ማጠቃለያ**፡ 3 ፕሮጀክቶች ዘግይተዋል።\n### ምክሮች\n- ሳራ 2 ስራዎች\n- Sara has 2"
        assert voice.speakable_text(answer).splitlines() == [
            "ማጠቃለያ፡ 3 ፕሮጀክቶች ዘግይተዋል።",
            "ምክሮች።",
            "ሳራ 2 ስራዎች።",
            "Sara has 2.",
        ]

    def test_amharic_is_cut_at_its_own_sentence_ends(self):
        parts = voice.speech_parts("በዚህ ወር 3 ፕሮጀክቶች ዘግይተዋል።አበበ 14 ስራዎች አሉት።", first=30, size=30)
        assert parts == ["በዚህ ወር 3 ፕሮጀክቶች ዘግይተዋል።", "አበበ 14 ስራዎች አሉት።"]

    def test_snake_case_words_keep_their_letters(self):
        assert voice.plain_inline("in_review and _started_ and 2*3*4") == "in review and started and 2*3*4"

    def test_nothing_to_say(self):
        assert voice.speakable_text("") == ""
        assert voice.speakable_text(None) == ""
        assert voice.speakable_text("```\ncode only\n```") == ""


@pytest.mark.unit
class TestSpeechParts:
    def test_paragraphs_are_grouped_with_parts_growing_from_a_short_first(self):
        text = "\n".join(f"Sentence number {index} is here." for index in range(30))
        parts = voice.speech_parts(text, first=60, size=200)
        assert len(parts[0]) <= 60
        assert 60 < len(parts[1]) <= 120
        assert 120 < len(parts[2]) <= 200
        assert all(len(part) <= 200 for part in parts)
        # nothing lost, nothing cut mid-sentence
        assert "\n".join(parts).splitlines() == text.splitlines()

    def test_a_long_paragraph_is_cut_at_sentence_ends_then_words(self):
        paragraph = "First short one. " + "word " * 40 + "end."
        parts = voice.speech_parts(paragraph, first=50, size=50)
        assert parts[0] == "First short one."
        assert all(len(part) <= 50 for part in parts)
        assert " ".join(parts).split() == paragraph.split()

    def test_no_text_no_parts(self):
        assert voice.speech_parts("") == []


@pytest.mark.unit
class TestAudio:
    def test_raw_pcm_is_wrapped_as_wav(self):
        audio, mime = voice.playable_audio(
            {"mimeType": "audio/L16;codec=pcm;rate=16000", "data": base64.b64encode(b"\x01\x00" * 4).decode()}
        )
        assert mime == "audio/wav"
        assert audio[:4] == b"RIFF" and audio[8:12] == b"WAVE"
        assert struct.unpack("<I", audio[24:28])[0] == 16000
        assert audio[44:] == b"\x01\x00" * 4

    def test_lower_case_pcm_is_wrapped_too(self):
        audio, mime = voice.playable_audio(
            {"mimeType": "audio/l16; rate=24000", "data": base64.b64encode(b"\x00\x00").decode()}
        )
        assert mime == "audio/wav" and audio[:4] == b"RIFF"
        assert struct.unpack("<I", audio[24:28])[0] == 24000

    def test_wav_passes_through_and_non_audio_is_ignored(self):
        assert voice.playable_audio({"mimeType": "audio/wav", "data": base64.b64encode(b"RIFF").decode()}) == (
            b"RIFF",
            "audio/wav",
        )
        assert voice.playable_audio({"mimeType": "text/plain", "data": "eA=="}) is None
        assert voice.playable_audio({}) is None


@pytest.mark.unit
class TestSpeak:
    def test_a_stalled_voice_is_tried_again(self, monkeypatch):
        monkeypatch.setenv("GEMINI_API_KEY", "test-key")
        stalled = assistant.requests.Timeout()
        with mock.patch(
            "plane.utils.ceo_assistant.assistant.requests.post", side_effect=[stalled, tts_reply()]
        ) as post:
            speech = voice.speak("Hello.")
        assert speech["model"] == "gemini-3.8-flash-tts" and len(post.call_args_list) == 2

    def test_without_a_key_it_says_so(self, monkeypatch):
        monkeypatch.delenv("GEMINI_API_KEY", raising=False)
        with pytest.raises(assistant.AssistantUnavailable):
            voice.speak("Hello.")

    def test_the_chosen_voice_is_asked_for(self, monkeypatch):
        monkeypatch.setenv("GEMINI_API_KEY", "test-key")
        monkeypatch.setenv("GEMINI_TTS_VOICE", "Kore")
        with mock.patch("plane.utils.ceo_assistant.assistant.requests.post", return_value=tts_reply()) as post:
            speech = voice.speak("Hello.")
        assert speech == {"audio": b"RIFFaudio", "mime_type": "audio/wav", "model": "gemini-3.8-flash-tts"}
        config = post.call_args.kwargs["json"]["generationConfig"]
        assert config["responseModalities"] == ["AUDIO"]
        assert config["speechConfig"]["voiceConfig"]["prebuiltVoiceConfig"]["voiceName"] == "Kore"
        # a short part is given up sooner than a long one if Gemini stalls
        assert post.call_args.kwargs["timeout"] == voice.speech_timeout("Hello.")
        assert voice.speech_timeout("x" * 800) > voice.speech_timeout("x" * 280) > voice.SPEECH_TIMEOUT_BASE_SECONDS

    def test_a_rate_limited_voice_hands_over_to_the_next(self, monkeypatch):
        monkeypatch.setenv("GEMINI_API_KEY", "test-key")
        limited = mock.Mock(status_code=429, text="quota")
        limited.json.return_value = {}
        with mock.patch(
            "plane.utils.ceo_assistant.assistant.requests.post", side_effect=[limited, tts_reply()]
        ) as post:
            speech = voice.speak("Hello.")
        assert speech["model"] == "gemini-3.8-flash-lite-tts"
        assert len(post.call_args_list) == 2

    def test_no_audio_from_any_model(self, monkeypatch):
        monkeypatch.setenv("GEMINI_API_KEY", "test-key")
        empty = mock.Mock(status_code=200)
        empty.json.return_value = {"candidates": [{"content": {"parts": [{"text": "hi"}]}}]}
        with (
            mock.patch("plane.utils.ceo_assistant.assistant.requests.post", return_value=empty),
            pytest.raises(assistant.AssistantUnavailable),
        ):
            voice.speak("Hello.")


@pytest.mark.unit
class TestTranscribe:
    @pytest.fixture(autouse=True)
    def clean_answer_models(self):
        keys = [assistant.REST_CACHE_KEY.format(model=model) for model in assistant.MODELS]
        cache.delete_many(keys)
        yield
        cache.delete_many(keys)

    @staticmethod
    def text_reply(text):
        response = mock.Mock(status_code=200)
        response.json.return_value = {
            "candidates": [{"content": {"parts": [{"text": "thinking", "thought": True}, {"text": text}]}}]
        }
        return response

    def test_the_recording_is_written_down_in_amharic_or_english(self, monkeypatch):
        monkeypatch.setenv("GEMINI_API_KEY", "test-key")
        reply = self.text_reply(" በዚህ ወር ማን ብዙ overdue ስራ አለው? \n")
        with mock.patch("plane.utils.ceo_assistant.assistant.requests.post", return_value=reply) as post:
            text = voice.transcribe(b"webm-bytes", "audio/webm")
        assert text == "በዚህ ወር ማን ብዙ overdue ስራ አለው?"
        parts = post.call_args.kwargs["json"]["contents"][0]["parts"]
        assert parts[0]["inlineData"] == {"mimeType": "audio/webm", "data": base64.b64encode(b"webm-bytes").decode()}
        assert "Amharic" in parts[1]["text"] and "English" in parts[1]["text"]
        # Griffin's own (answer) models listen, fastest first
        assert assistant.MODELS[0] in post.call_args.args[0]

    def test_a_busy_model_hands_over(self, monkeypatch):
        monkeypatch.setenv("GEMINI_API_KEY", "test-key")
        limited = mock.Mock(status_code=429, text="quota")
        limited.json.return_value = {}
        with mock.patch(
            "plane.utils.ceo_assistant.assistant.requests.post", side_effect=[limited, self.text_reply("Hi")]
        ) as post:
            assert voice.transcribe(b"x", "audio/webm") == "Hi"
        assert assistant.MODELS[1] in post.call_args.args[0]

    def test_without_a_key_it_says_so(self, monkeypatch):
        monkeypatch.delenv("GEMINI_API_KEY", raising=False)
        with pytest.raises(assistant.AssistantUnavailable):
            voice.transcribe(b"x", "audio/webm")


@pytest.mark.unit
class TestVoiceUnavailable:
    def test_a_used_up_daily_allowance_is_explained(self):
        for model in voice.TTS_MODELS:
            assistant.rest_model(model, 5 * 3600, "daily_quota")
        message = voice.voice_unavailable_message()
        assert "today's free Gemini allowance" in message and "about 5 hours" in message

    def test_otherwise_it_is_just_busy(self):
        assistant.rest_model(voice.TTS_MODELS[0], 600, "rate_limit")
        assert voice.voice_unavailable_message() == "Griffin's voice is busy right now."
