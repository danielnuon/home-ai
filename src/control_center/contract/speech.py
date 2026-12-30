"""Speech contract models for dictation, transcript, and text-to-speech."""

from pydantic import Field

from control_center.contract.base import ContractModel

MAX_AUDIO_BASE64 = 16_000_000


class Dictation(ContractModel):
    """Audio dictation payload with base64-encoded audio data."""

    audio_base64: str = Field(min_length=1, max_length=MAX_AUDIO_BASE64)


class Transcript(ContractModel):
    """Transcribed text from a dictation."""

    text: str


class SpeakRequest(ContractModel):
    """Text-to-speech request specifying text to speak."""

    text: str = Field(min_length=1, max_length=20_000)


class SpokenReply(ContractModel):
    """Response containing one or more audio clips."""

    clips: list[str]
