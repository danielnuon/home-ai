"""Speech routes (spec v2 14): what works, dictation and reading a reply aloud.

Text from a recording only goes back to the message box. Nothing here sends a message or decides
an approval, whatever was said.
"""

from fastapi import APIRouter

from control_center.contract.speech import (
    Dictation,
    SpeakRequest,
    SpeechOverview,
    SpokenReply,
    Transcript,
)
from control_center.routes import BackendsDep

router = APIRouter()


@router.get("/speech")
def speech(backends: BackendsDep) -> SpeechOverview:
    """Whether dictation and reading aloud answer, and how long the last ones took."""
    return backends.speech.overview()


@router.post("/speech/transcribe")
def transcribe(body: Dictation, backends: BackendsDep) -> Transcript:
    """The words of a recording; 409 when dictation isn't set up or doesn't answer."""
    return backends.speech.transcribe(body)


@router.post("/speech/speak")
def speak(body: SpeakRequest, backends: BackendsDep) -> SpokenReply:
    """One piece of a reply as sound; 404 past the last piece, 409 when reading doesn't answer."""
    return backends.speech.speak(body)
