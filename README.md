# Mezame

[日本語](README.ja.md)

*Mezame* (目覚め) is Japanese for waking up. Drop in a picture of a character, and about half a minute later they wake up with a name, a personality and a voice. You can talk with them, out loud or by typing, and their face moves while they speak.

![A fox-eared shrine guardian says hello: her mouth, eyes and expression move with the words](docs/hello-en.webp)

**Try it at [mezame.aniwaffle.com](https://mezame.aniwaffle.com/)**, or run it on your own computer as described below. Both work with your own keys. 26 ready-made characters are included, in Japanese and English, and you can hear them say hello without any key.

![The front page: her poster, and a button to bring your own picture](docs/home-en.webp)

## Start

**With Docker** (Linux, macOS, Windows):

```sh
git clone https://github.com/NaryaAI/aniwaffle-mezame
cd aniwaffle-mezame
docker compose up --build
```

**Without Docker** (Linux, macOS, WSL). You need Python 3.12 or newer and Node.js 20 or newer. On a Mac, also run `brew install livekit`.

```sh
git clone https://github.com/NaryaAI/aniwaffle-mezame
cd aniwaffle-mezame
./run.sh
```

Then open **http://localhost:8790** and add your keys under **Settings**. The page tries each key and only keeps the ones that work. If you prefer a file, copy `.env.example` to `.env` and fill it in.

## Keys

| Key | What it does | Needed for |
| --- | --- | --- |
| [Aniwaffle](https://aniwaffle.com/app/keys) | speaks, and designs new voices | talking |
| [OpenAI](https://platform.openai.com/api-keys) | thinks of the replies | talking |
| [Deepgram](https://console.deepgram.com/) | turns your speech into text | talking out loud; without it you can type |
| [Gemini](https://aistudio.google.com/apikey) | looks at a picture you add and draws the expressions | your own pictures, about $0.30 each |

Without any key you can look around and hear the characters say hello. Each service bills you directly under its own prices.

Keys are stored in `.env` in this folder (with Docker: in the volume), readable only by you, and are sent only to the service they belong to. Git ignores the file. The page never shows a key again, only its last four characters.

## How it works

![During a call: her expression changes with what she says, and you can also type](docs/call.webp)

```
browser ──── LiveKit server ──── worker (app/agent.py)
   │         on your computer       ├─ Deepgram Flux   hears you and knows when you are done
   │                                ├─ OpenAI          writes the reply, with tags such as [happy]…[/happy]
   │                                └─ Aniwaffle       speaks it, sentence by sentence
   └──────── page server (app/main.py)
                └─ Gemini  reads an added picture; draws blinks, mouth shapes and moods
```

- `python -m app` starts all three parts and stops them together.
- `app/speech.py` connects Aniwaffle's streaming speech API to [LiveKit Agents](https://github.com/livekit/agents). It is one small file, so you can reuse it in your own agent.
- The same tags steer voice and face: the page changes the expression when a tag arrives with the sound.
- The mouth follows the loudness of the voice. Expressions are drawn once per character and then only blended in the browser, so talking costs no drawing.
- Pictures and characters are kept in `data/`.

## Settings in `.env`

| Name | Default |
| --- | --- |
| `OPENAI_MODEL` | `gpt-6-luna` |
| `OPENAI_BASE_URL` | `https://api.openai.com/v1`; any service with the same API should do |
| `DEEPGRAM_MODEL` | `flux-general-multi-v1.5` |
| `ANIWAFFLE_TTS_MODEL` | `waffle:0.1-preview` |

Set these in the shell instead: `PORT` (8790), `LIVEKIT_PORT` (7880; the next three ports are used too), `LOG_LEVEL=INFO` to see each reply and where its time went, and `LIVEKIT_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET` to use a LiveKit server you already have.

## When something does not work

- **"Port … is in use"**: the app is already running, or something else uses the port. Choose others with `PORT` and `LIVEKIT_PORT`.
- **The call does not connect in Firefox with Docker on a Mac or Windows**: Firefox does not use the address Docker offers there. Use another browser, or start the app without Docker.
- **The microphone is blocked**: open the page as `http://localhost:8790`. Browsers allow the microphone only there or over HTTPS.
- **Out of the box the app is for one person on one computer.** It has no login and only answers to `localhost`. To put it on the internet, switch on the website mode below.

## As a website for other people

The same app can run as a public website where every visitor brings their own keys. Set these for the container:

| Name | What for |
| --- | --- |
| `SITE_HOST` | switches the website mode on: the domain, for example `demo.example.com`. More names separated by commas lead to the first one |
| `SECRET_KEY` | any long random text; it encrypts the visitors' cookies |
| `LIVEKIT_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET` | a LiveKit server that browsers can reach, for example a [LiveKit Cloud](https://livekit.io/cloud) project |
| `SITE_CALLS` | how many calls may run at the same time (6) |
| `SITE_CALL_MINUTES` | how long one call may last (5) |
| `SITE_MINUTES` | how many minutes all calls of a day may last together (600), because LiveKit bills them to you |

It needs HTTPS in front, a volume at `/data`, and 1 CPU with 2 GB of memory for six calls. `/healthz` answers when it is up.

- A visitor's keys are encrypted into a cookie that only this server can read, and which scripts on the page cannot. The server holds them in memory while it makes a character or connects a call. It never writes them down, and it never uses keys of its own for visitors.
- Visitors see the ready-made characters and their own, nobody else's. Their characters are deleted after 7 days.
- Calls end when their time is up. Uploads, key checks, voices and calls are limited per address (`app/visitors.py`).

## Rules for pictures

Only drawn or rendered characters. Photos of real people, likenesses of public figures, nudity and gore are refused. Characters who look young are kept innocent and friendly. Please use only pictures you made or may use.

Conversations are for a general audience. The characters say they are an AI when sincerely asked.

## Tests

```sh
.venv/bin/python -m pip install pytest
.venv/bin/python -m pytest tests
```

They need no keys: small stand-ins answer for the services. One test makes a whole typed call through the real LiveKit server.

## Bugs and ideas

Please [open an issue](https://github.com/NaryaAI/aniwaffle-mezame/issues). For a security problem, use [a private report](https://github.com/NaryaAI/aniwaffle-mezame/security/advisories/new) instead. Never paste a key into either.

## Licence

The code and the characters in `seed/` are under the [MIT licence](LICENSE). The characters were drawn with an image model for this project.

Other parts keep their own licences: [LiveKit](https://github.com/livekit) (Apache-2.0), the cut-out model from [anime-segmentation](https://github.com/SkyTNT/anime-segmentation) (Apache-2.0, downloaded at the first start), and the fonts (SIL Open Font License). What the services produce is covered by their terms. Some Aniwaffle voices do not allow commercial use; the API says so for each voice (`commercial_use`).
