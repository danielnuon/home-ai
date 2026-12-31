"""Speaking to Atlas and hearing replies, on this Mac only (spec v2 14, voice with Atlas).

This has nothing to do with the old voice profiles for phone calls under ``/voice``. Which voice
reads and how fast are the Owner's settings; the page sends them with each request.
"""

from typing import Literal

from pydantic import Field

from control_center.contract.base import ContractModel

MAX_AUDIO_BASE64 = 16_000_000
"""Longest recording, in base64 characters: the 12 MB a recording may have, encoded."""
ReadingVoice = Literal["heart", "bella", "michael", "george"]
ReadingSpeed = Literal["slower", "normal", "faster"]


class Dictation(ContractModel):
    """A recording to turn into text: a WAV file in base64."""

    audio_base64: str = Field(min_length=1, max_length=MAX_AUDIO_BASE64)


class Transcript(ContractModel):
    """The words of a recording, for the message box. The Owner sends them, not this."""

    text: str


class SpeakRequest(ContractModel):
    """A reply to read aloud, one piece at a time.

    The whole text goes with every request, so nothing is kept between them. ``piece`` counts from
    0. Asking for the next one while this one plays leaves no gap.
    """

    text: str = Field(min_length=1, max_length=20_000)
    voice: ReadingVoice = "heart"
    speed: ReadingSpeed = "normal"
    piece: int = Field(default=0, ge=0)


class SpokenReply(ContractModel):
    """One piece of a reply, read aloud.

    ``clips`` holds its WAV file in base64 and ``texts`` the words in it, so the page can light up
    what is being read; both are empty when the reply has nothing to read. ``pieces`` is how many
    pieces the whole reply has.
    """

    clips: list[str]
    texts: list[str] = Field(default_factory=list)
    pieces: int = 0


class SpeechPart(ContractModel):
    """Dictation or reading: whether it answers, and how many seconds the last one took."""

    ready: bool
    seconds: float | None


class SpeechOverview(ContractModel):
    """What works right now, for the numbers on the Voice page."""

    dictation: SpeechPart
    reading: SpeechPart
