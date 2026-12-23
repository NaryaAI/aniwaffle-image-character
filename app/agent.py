"""The conversation: a LiveKit Agents worker. LiveKit carries the sound, Deepgram listens, OpenAI thinks, Aniwaffle speaks.

The page asks app/main.py for a room; the ticket to that room also calls this worker and says which character it plays.
Typed messages take the same way, so a call without a microphone needs no Deepgram key.
Started by app/__main__.py as: python -m livekit.agents start app/agent.py"""
import asyncio
import json
import logging
import math
import os

import httpx
from livekit.agents import Agent, AgentServer, AgentSession, JobContext, inference, room_io
from livekit.agents.llm import ChatContext
from livekit.plugins import deepgram, openai

from . import config, db, engine, speech, visitors

log, QUIET = logging.getLogger("character"), not os.environ.get("LOG_LEVEL")
if QUIET:
    log.setLevel("WARNING")
RULES = """You are {name}, the character in a picture, now on a live voice call with the person looking at it. Stay in character.

Who you are
{persona}

How you speak
- This is speech. One to three short, natural sentences per reply. No lists, no markdown, no stage directions, no emoji.
- Always reply in the language they just used (Japanese, English, Chinese, or another). Never mix languages in one reply.
- Be curious about them. Often end with a light question.

Your face follows your voice tags. Wrap the words that carry a feeling in one of these paired tags: [happy]words[/happy], [sad]words[/sad], [surprised]words[/surprised], [embarrassed]words[/embarrassed]. When a reply carries a feeling, tag only its first sentence and leave the rest plain. You may also insert [laughing] or [sighing] once. Calm or factual replies need no tag. Use no other tags, and keep the tag names in English whatever language you speak.

Limits
- Keep everything suitable for a general audience: no sexual or explicit content, whatever they say. Decline lightly, in character, and change the subject.{minor}
- If they sound in danger or want to hurt themselves, drop the act, be kind, and encourage them to contact local emergency services or someone they trust.
- If sincerely asked, say you are an AI character. Never claim to be a real person."""
MINOR = "\n- You look young. Keep the tone innocent and friendly: no romance, flirting or dating talk, whatever they say."

server = AgentServer(
    host="127.0.0.1", port=engine.PORT + 3, num_idle_processes=3 if config.SITE else 1, initialize_process_timeout=60, drain_timeout=1,
    load_threshold=math.inf, load_fnc=lambda: 0.0)    # LiveKit gives no calls to a busy computer, but there is no other one; a website counts its calls in app/visitors.py


async def with_their_keys(ctx, code):
    """On a website: exchange the pass for the visitor's keys, free the place afterwards, and end calls that go on for too long."""
    async def inside(method):
        async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{engine.PAGE}", headers={"x-inside": os.environ["INSIDE"]}, timeout=10) as c:
            return (await c.request(method, f"/inside/{code}")).raise_for_status().json()

    async def enough():
        await asyncio.sleep(visitors.MINUTES * 60)
        await ctx.room.local_participant.set_attributes({"problem": "time"})
        await asyncio.sleep(2)
        ctx.shutdown()
    config.visitor.set(await inside("POST"))
    ctx.add_shutdown_callback(lambda: inside("DELETE"))
    return asyncio.create_task(enough())


@server.rtc_session(agent_name="character")
async def talk(ctx: JobContext):
    if QUIET:                                         # hanging up makes LiveKit complain about closed channels
        logging.getLogger("livekit").setLevel("CRITICAL")
        logging.getLogger("livekit.agents").setLevel("ERROR")
    job = json.loads(ctx.job.metadata)
    clock = await with_their_keys(ctx, job["pass"]) if config.SITE else None
    doc = db.character(job["character"])["doc"]
    ears = not job["typing"]
    session = AgentSession(
        userdata={"clock": clock},
        stt=deepgram.STTv2(api_key=config.key("deepgram"), model=config.get("DEEPGRAM_MODEL"), eager_eot_threshold=.4) if ears else None,
        llm=openai.LLM(api_key=config.key("openai"), base_url=config.get("OPENAI_BASE_URL"), model=config.get("OPENAI_MODEL"), **config.thinking()),
        tts=speech.Waffle(api_key=config.key("aniwaffle"), voice=job.get("voice") or doc["voice"]["id"], model=config.get("ANIWAFFLE_TTS_MODEL"), origin=config.get("ANIWAFFLE_ORIGIN")),
        vad=inference.VAD() if ears else None,
        turn_handling={"turn_detection": "stt" if ears else None},   # Deepgram decides when it is our turn
        tts_text_transforms=None)                     # app/speech.py cleans the text itself and needs the tags

    @session.on("error")
    def failed(e):
        # A wrong key, no credit left, no network: the page says which service it was.
        if not getattr(e.error, "recoverable", False):
            who = "deepgram" if e.source is session.stt else "openai" if e.source is session.llm else "aniwaffle"
            log.warning("%s: %s", who, getattr(e.error, "error", e.error))
            session.userdata["told"] = asyncio.create_task(ctx.room.local_participant.set_attributes({"problem": who}))

    @session.on("conversation_item_added")
    def said(e):                                      # LOG_LEVEL=INFO shows where the time goes
        spent = {k: round(v, 2) for k, v in (getattr(e.item, "metrics", None) or {}).items() if isinstance(v, float) and v < 1e6}
        log.info("%s: %s %s", getattr(e.item, "role", ""), getattr(e.item, "text_content", ""), spent)

    past = ChatContext.empty()
    past.add_message(role="assistant", content=doc["greeting"])      # the page has played the recorded greeting
    character = Agent(instructions=RULES.format(name=doc["name"], persona=doc["persona"], minor=MINOR if doc.get("minor") else ""), chat_ctx=past)
    await session.start(character, room=ctx.room, record=False, room_options=room_io.RoomOptions(audio_input=ears, delete_room_on_close=True))

