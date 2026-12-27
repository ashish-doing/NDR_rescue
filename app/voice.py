"""Phone calls through Twilio: a webhook that talks to the same agent as the chat.
Twilio listens (speech to text), sends the words here, and speaks our reply. Nothing else changes:
the agent, the confirm-before-write rule and the TMS writes are the same code as the chat.
Needs TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, TWILIO_FROM and PUBLIC_URL. Without them it is off."""
import base64
import hashlib
import hmac
from urllib.parse import parse_qs
from xml.sax.saxutils import escape

import httpx
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response

from app import config, service

router = APIRouter()
VOICE_LANG = {"en": "en-IN", "hinglish": "hi-IN", "hi": "hi-IN", "ta": "ta-IN", "te": "te-IN"}


def signature(url: str, params: dict) -> str:
    data = url + "".join(k + params[k] for k in sorted(params))
    return base64.b64encode(hmac.new(config.TWILIO_AUTH_TOKEN.encode(), data.encode(), hashlib.sha1).digest()).decode()


def twiml(parts) -> Response:
    return Response('<?xml version="1.0" encoding="UTF-8"?><Response>' + "".join(parts) + "</Response>",
                    media_type="application/xml")


def say(text, lang):
    return f'<Say language="{lang}">{escape(text)}</Say>'


@router.post("/api/voice/{conv_id}")
async def voice(conv_id: str, request: Request):
    params = {k: v[0] for k, v in parse_qs((await request.body()).decode()).items()}
    if config.TWILIO_AUTH_TOKEN:                    # only Twilio may call this
        url = config.PUBLIC_URL.rstrip("/") + request.url.path
        if not hmac.compare_digest(request.headers.get("x-twilio-signature", "").encode(), signature(url, params).encode()):
            raise HTTPException(403)
    conv = service.load(conv_id)
    if not conv:
        raise HTTPException(404)
    lang = VOICE_LANG.get(conv["language"], "en-IN")
    heard = params.get("SpeechResult", "").strip()
    if heard:
        replies = await service.receive(conv_id, heard) or []
        conv = service.load(conv_id)
        lang = VOICE_LANG.get(conv["language"], lang)
    else:                                           # first ring: read the opening message
        replies = [str(service.last_bot(conv_id) or "")]
    parts = [say(r, lang) for r in replies if r]
    if conv["state"] in ("open", "confirming"):
        parts.append(f'<Gather input="speech" language="{lang}" speechTimeout="auto" '
                     f'action="{escape(config.PUBLIC_URL.rstrip("/") + request.url.path)}" method="POST"/>')
        parts.append(say("Sorry, I could not hear you. We will message you instead. Goodbye.", "en-IN"))
    parts.append("<Hangup/>")
    return twiml(parts)


async def place_call(conv_id: str, to: str):
    """Ring `to` and start the conversation. The customer's real number is not stored, so ops types it."""
    if not (config.TWILIO_ACCOUNT_SID and config.TWILIO_AUTH_TOKEN and config.TWILIO_FROM and config.PUBLIC_URL):
        raise HTTPException(501, "Calling is not set up")
    async with httpx.AsyncClient(timeout=20) as web:
        r = await web.post(f"https://api.twilio.com/2010-04-01/Accounts/{config.TWILIO_ACCOUNT_SID}/Calls.json",
                           auth=(config.TWILIO_ACCOUNT_SID, config.TWILIO_AUTH_TOKEN),
                           data={"To": to, "From": config.TWILIO_FROM,
                                 "Url": f"{config.PUBLIC_URL.rstrip('/')}/api/voice/{conv_id}"})
    if r.status_code >= 300:
        raise HTTPException(502, "Twilio refused the call")
    return {"ok": True}
