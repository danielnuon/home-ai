"""Tests for speech contract models: Dictation, Transcript, SpeakRequest, SpokenReply."""

import pytest
from pydantic import ValidationError

from control_center.contract.speech import (
    MAX_AUDIO_BASE64,
    Dictation,
    SpeakRequest,
    SpokenReply,
    Transcript,
)


class TestDictation:
    """Tests for the Dictation contract model."""

    def test_valid_dictation(self):
        """A short valid base64 string passes validation."""
        d = Dictation(audio_base64="dGVzdA==")
        assert d.audio_base64 == "dGVzdA=="

    def test_empty_string_rejected(self):
        """An empty string is rejected by min_length=1."""
        with pytest.raises(ValidationError):
            Dictation(audio_base64="")

    def test_over_limit_rejected(self):
        """A string exceeding MAX_AUDIO_BASE64 is rejected."""
        with pytest.raises(ValidationError):
            Dictation(audio_base64="a" * (MAX_AUDIO_BASE64 + 1))

    def test_exact_max_length_accepted(self):
        """A string exactly at MAX_AUDIO_BASE64 is accepted."""
        payload = "a" * MAX_AUDIO_BASE64
        d = Dictation(audio_base64=payload)
        assert len(d.audio_base64) == MAX_AUDIO_BASE64

    def test_non_string_rejected(self):
        """A non-string type is rejected."""
        with pytest.raises(ValidationError):
            Dictation(audio_base64=123)  # type: ignore[arg-type]

    def test_roundtrip(self):
        """Serializing and re-parsing a Dictation roundtrips correctly."""
        original = Dictation(audio_base64="dGVzdA==")
        restored = Dictation.model_validate(original.model_dump())
        assert restored.audio_base64 == original.audio_base64


class TestTranscript:
    """Tests for the Transcript contract model."""

    def test_valid_transcript(self):
        """A simple text string passes validation."""
        t = Transcript(text="Hello world")
        assert t.text == "Hello world"

    def test_empty_string_accepted(self):
        """An empty string is accepted (no min_length on text)."""
        t = Transcript(text="")
        assert t.text == ""

    def test_non_string_rejected(self):
        """A non-string type is rejected."""
        with pytest.raises(ValidationError):
            Transcript(text=42)  # type: ignore[arg-type]

    def test_roundtrip(self):
        """Serializing and re-parsing a Transcript roundtrips correctly."""
        original = Transcript(text="Hello world")
        restored = Transcript.model_validate(original.model_dump())
        assert restored.text == original.text


class TestSpeakRequest:
    """Tests for the SpeakRequest contract model."""

    def test_valid_request(self):
        """A short text string passes validation."""
        s = SpeakRequest(text="Speak this")
        assert s.text == "Speak this"

    def test_empty_string_rejected(self):
        """An empty string is rejected by min_length=1."""
        with pytest.raises(ValidationError):
            SpeakRequest(text="")

    def test_over_limit_rejected(self):
        """A string exceeding 20_000 is rejected."""
        with pytest.raises(ValidationError):
            SpeakRequest(text="a" * 20_001)

    def test_exact_max_length_accepted(self):
        """A string exactly at 20_000 is accepted."""
        payload = "a" * 20_000
        s = SpeakRequest(text=payload)
        assert len(s.text) == 20_000

    def test_non_string_rejected(self):
        """A non-string type is rejected."""
        with pytest.raises(ValidationError):
            SpeakRequest(text=99.9)  # type: ignore[arg-type]

    def test_roundtrip(self):
        """Serializing and re-parsing a SpeakRequest roundtrips correctly."""
        original = SpeakRequest(text="Speak this")
        restored = SpeakRequest.model_validate(original.model_dump())
        assert restored.text == original.text


class TestSpokenReply:
    """Tests for the SpokenReply contract model."""

    def test_empty_clips_accepted(self):
        """An empty clips list is accepted."""
        r = SpokenReply(clips=[])
        assert r.clips == []

    def test_single_clip(self):
        """A reply with one clip is accepted."""
        r = SpokenReply(clips=["clip1"])
        assert r.clips == ["clip1"]

    def test_multiple_clips_ordered(self):
        """A reply with multiple clips preserves order."""
        clips = ["a", "b", "c"]
        r = SpokenReply(clips=clips)
        assert r.clips == clips

    def test_non_list_rejected(self):
        """A non-list type for clips is rejected."""
        with pytest.raises(ValidationError):
            SpokenReply(clips="not a list")  # type: ignore[arg-type]

    def test_non_string_element_rejected(self):
        """A non-string element in clips is rejected."""
        with pytest.raises(ValidationError):
            SpokenReply(clips=["valid", 42])  # type: ignore[arg-type]

    def test_roundtrip(self):
        """Serializing and re-parsing a SpokenReply roundtrips correctly."""
        original = SpokenReply(clips=["x", "y"])
        restored = SpokenReply.model_validate(original.model_dump())
        assert restored.clips == original.clips
