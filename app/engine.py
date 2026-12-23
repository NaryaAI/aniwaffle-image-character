"""What the page's server and the starter need to know about LiveKit: its settings, its rooms and whether it is up."""
import json
import os
import secrets
import socket
import time
from datetime import timedelta

import httpx
from livekit import api

PAGE = int(os.environ.get("PORT", 8790))
PORT = int(os.environ.get("LIVEKIT_PORT", 7880))        # signalling; +1 is sound over TCP, +2 sound over UDP, +3 the worker's health page


def address():
    """Where the browser reaches LiveKit."""
    return os.environ.get("LIVEKIT_URL") or f"ws://127.0.0.1:{PORT}"


def taken(host, port):
    with socket.socket() as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind((host, port))
        except OSError:
            return True
    return False


def server_config(host):
    rtc = {"tcp_port": PORT + 1, "udp_port": PORT + 2, "use_external_ip": False}
    if os.environ.get("NODE_IP"):                       # Docker: the browser finds the published ports at this address, whatever the container's own is
        rtc.update(node_ip=os.environ["NODE_IP"], advertise_internal_ip=True)
    else:                                               # offer 127.0.0.1 and the network address: Firefox refuses the first
        rtc["enable_loopback_candidate"] = True
    return json.dumps({"port": PORT, "bind_addresses": [host], "keys": {os.environ["LIVEKIT_API_KEY"]: os.environ["LIVEKIT_API_SECRET"]}, "rtc": rtc,
                       "room": {"empty_timeout": 30, "departure_timeout": 3}, "logging": {"level": "info" if os.environ.get("LOG_LEVEL") else "error"}})


def ready(wait=0):
    """Is a worker waiting for calls? The first start takes a few seconds."""
    end = time.time() + wait
    while True:
        try:
            if httpx.get(f"http://127.0.0.1:{PORT + 3}/", timeout=2).status_code == 200:
                return True
        except httpx.HTTPError:
            pass
        if time.time() >= end:
            return False
        time.sleep(.3)


def ticket(character, typing, **more):
    """The way into a new room of its own. Whoever enters with it also calls the worker, which joins as the character."""
    room = "call-" + secrets.token_hex(8)
    token = (api.AccessToken(os.environ["LIVEKIT_API_KEY"], os.environ["LIVEKIT_API_SECRET"]).with_identity("you").with_ttl(timedelta(minutes=10))
             .with_grants(api.VideoGrants(room_join=True, room=room, can_publish=True, can_subscribe=True, can_publish_data=True))
             .with_room_config(api.RoomConfiguration(agents=[api.RoomAgentDispatch(agent_name="character", metadata=json.dumps({"character": character, "typing": typing, **more}))])))
    return {"url": address(), "token": token.to_jwt()}
