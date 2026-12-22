"""Tries a key with the cheapest request its service has. The settings page only keeps keys that work."""
import httpx

from . import config


def request(service, key):
    if service == "aniwaffle":
        return config.get("ANIWAFFLE_ORIGIN") + "/v1/voices", {"Authorization": f"Bearer {key}"}
    if service == "openai":
        return f"{config.get('OPENAI_BASE_URL')}/models/{config.get('OPENAI_MODEL')}", {"Authorization": f"Bearer {key}"}
    if service == "deepgram":
        return "https://api.deepgram.com/v1/auth/token", {"Authorization": f"Token {key}"}
    return "https://generativelanguage.googleapis.com/v1beta/models?pageSize=1", {"x-goog-api-key": key}


def check(service, key):
    """'ok', 'refused', 'model' (the key works, but not for the chosen OpenAI model) or 'unreachable'."""
    url, headers = request(service, key)
    try:
        r = httpx.get(url, headers=headers, timeout=15)
    except (httpx.HTTPError, UnicodeEncodeError) as e:      # a key with odd characters cannot even be sent
        return "unreachable" if isinstance(e, httpx.HTTPError) else "refused"
    if r.status_code < 400:
        return "ok"
    if service == "openai" and r.status_code == 404:
        return "model"
    return "refused" if r.status_code < 500 and r.status_code != 429 else "unreachable"
