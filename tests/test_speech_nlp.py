"""Speech services (metrics, validation, providers, TTS) and the Arabic NLP service."""

import pytest

from app.services import arabic_nlp
from app.speech.metrics import compare_transcripts, edit_operations, word_error_rate
from app.speech.stt import (MockSTT, STTError, STTUnavailable, FasterWhisperSTT, detect_format, get_stt,
                            set_stt, stt_status, validate_audio)
from app.speech.tts import BrowserTTS, TTSError, get_tts, tts_status

WAV = b"RIFF" + b"\x00\x00\x00\x00" + b"WAVE" + b"\x00" * 2000


class TestMetrics:
    def test_edit_operations(self):
        assert edit_operations("abc", "abc") == (0, 0, 0)
        assert edit_operations(["a", "b", "c"], ["a", "x", "c"]) == (1, 0, 0)
        assert edit_operations(["a", "b"], ["a"]) == (0, 1, 0)
        assert edit_operations(["a"], ["a", "b"]) == (0, 0, 1)

    def test_wer_cer_ignore_diacritics_and_punctuation(self):
        assert word_error_rate("ذَهَبَ الوَلَدُ.", "ذهب الولد") == 0.0
        cmp = compare_transcripts("في مدينة صغيرة", "في مدينة إنصغيرة")
        assert cmp.wer == pytest.approx(1 / 3) and len(cmp.missing_words) == 1 and len(cmp.extra_words) == 1
        assert 0 < cmp.cer < cmp.wer
        assert compare_transcripts("", "").wer == 0.0 and compare_transcripts("", "x").wer == 1.0
        assert compare_transcripts("مدرسة", "مدرسه").wer == 0.0  # speech profile folds ة/ه


class TestSTT:
    def test_validation_messages(self):
        with pytest.raises(STTError, match="No audio"):
            validate_audio(b"")
        with pytest.raises(STTError, match="too short"):
            validate_audio(b"RIFF1234WAVE")
        with pytest.raises(STTError, match="limit"):
            validate_audio(WAV, max_bytes=100)
        with pytest.raises(STTError, match="Unsupported"):
            validate_audio(b"\x00" * 5000, "clip.txt")
        assert validate_audio(WAV) == "wav"
        assert detect_format(b"OggS" + b"\x00" * 10) == "ogg" and detect_format(b"\x1aE\xdf\xa3" + b"\x00" * 10) == "webm"
        assert detect_format(b"ID3" + b"\x00" * 10) == "mp3" and detect_format(b"\x00" * 4 + b"ftyp" + b"\x00" * 8) == "m4a"
        assert detect_format(b"\x00" * 16, "a.flac") == "flac" and detect_format(b"\x00" * 16) is None

    def test_mock_provider_and_override(self):
        mock = MockSTT("مرحبا")
        set_stt(mock)
        assert get_stt() is mock
        result = mock.transcribe(WAV, "a.wav")
        assert result.text == "مرحبا" and result.provider == "mock" and result.audio_format == "wav"
        set_stt(None)
        assert get_stt().name == "mock"  # SPEECH_TO_TEXT_PROVIDER=mock in tests
        assert stt_status()["available"] is True

    def test_faster_whisper_availability_report(self, monkeypatch):
        stt = FasterWhisperSTT(model_size="small")
        usable, reason = stt.available()
        assert isinstance(usable, bool) and "faster-whisper" in reason
        assert isinstance(FasterWhisperSTT.model_is_cached("small"), bool)

    def test_faster_whisper_missing_dependency_is_reported(self, monkeypatch):
        import builtins
        real_import = builtins.__import__

        def fake_import(name, *args, **kwargs):
            if name.startswith("faster_whisper"):
                raise ImportError("not installed")
            return real_import(name, *args, **kwargs)
        monkeypatch.setattr(builtins, "__import__", fake_import)
        FasterWhisperSTT._models.clear()
        stt = FasterWhisperSTT(model_size="tiny")
        assert stt.available()[0] is False
        with pytest.raises(STTUnavailable):
            stt.transcribe(WAV, "a.wav")

    def test_openai_provider_requires_key(self):
        from app.speech.stt import OpenAISTT
        assert OpenAISTT().available()[0] is False
        with pytest.raises(STTUnavailable):
            OpenAISTT().transcribe(WAV, "a.wav")


class TestTTS:
    def test_browser_synthesis_request(self):
        request = BrowserTTS().synthesize("مرحبا بكم", rate=3.0)
        assert request.provider == "browser" and request.mode == "client" and request.rate == 1.5
        assert request.voice_hints[0] == "ar-SA" and request.fallback_notice
        with pytest.raises(TTSError):
            BrowserTTS().synthesize("hello only english")
        with pytest.raises(TTSError):
            BrowserTTS().synthesize("")
        assert get_tts().name == "browser" and tts_status()["available"] is True

    def test_unknown_provider(self, monkeypatch):
        monkeypatch.setenv("TEXT_TO_SPEECH_PROVIDER", "cloud-x")
        with pytest.raises(TTSError):
            get_tts()
        assert tts_status()["available"] is False


class TestArabicNLP:
    def test_status_and_tokenize(self):
        status = arabic_nlp.status()
        assert status["backend"] in ("camel", "camel-tokenizer+lexicon", "lexicon")
        assert arabic_nlp.word_tokenize("ذهب الولدُ إلى المدرسة.") == ["ذهب", "الولدُ", "إلى", "المدرسة"]

    def test_analysis_has_lemma_and_pos_with_any_backend(self):
        analyses = arabic_nlp.analyze_text("الأولاد يذهبون إلى المدارس")
        assert len(analyses) == 4 and all(a.lemma and a.pos for a in analyses)
        stats = arabic_nlp.lexical_stats("ذهب الولد إلى المدرسة")
        assert stats["tokens"] == 4 and 0 < stats["lexical_diversity"] <= 1

    def test_fallback_clitic_stripping(self):
        assert "كتاب" in arabic_nlp.strip_clitics("والكتاب")
        assert "مدرس" in arabic_nlp.strip_clitics("المدرسة")

    def test_targets_used(self):
        assert arabic_nlp.targets_used("أستيقظ في الصباح ثم أذهب إلى العمل", ["أستيقظ", "أذهب", "أتناول"]) == ["أستيقظ", "أذهب"]
        assert arabic_nlp.targets_used("نص", []) == []
