# Freefall

Talk to your Windows PC and it does the work: it opens apps, clicks, types, searches, dictates and even plays your chess
moves while you watch. An independent take on the idea behind OpenAI's Skydive, not connected to OpenAI.

![The Freefall bar on Windows](docs/bar.jpg)

- **Just talk.** No key to hold and no wake word. English, German and Persian.
- **Works offline.** Speech recognition and Freefall's own small AI run on your PC.
- **No server needed.** If you want a stronger AI, the app talks directly to a provider with your own key.
- **Asks first** before it sends, deletes, buys or installs.

## Install

You need Windows 10 or 11 and [Python 3.11 to 3.14](https://www.python.org/downloads/) (tick "Add python.exe to PATH").

1. On this page choose **Code > Download ZIP** and extract it.
2. Double-click **Install.bat**. It needs no administrator rights. The first time it downloads about 300 MB.
3. Freefall opens. Choose **offline** or **online** and follow the page. It downloads the speech model once (up to 700 MB).
4. Press **Start**, wait for "I'm listening", and say **"Open Notepad"**.

If Windows shows a blue warning, choose *More info > Run anyway*: the app isn't signed. Your antivirus may ask too, because
Freefall watches mouse and keyboard so that you can take over at any time.

**Offline or online?** Everyday commands, dictation and chess need neither. For tasks that need *looking* at the screen:

| | Offline | Online |
|---|---|---|
| Needs | [Ollama](https://ollama.com/download) and a model of 2 to 7 GB, which the app can set up | An API key, for example from Google Gemini or OpenRouter (both have free tiers with daily limits) |
| Speed per look | 15 to 40 seconds without a graphics card | Much faster in general, depending on the provider |
| Privacy | Nothing leaves your PC | Window contents and a screenshot go to the provider at every step |

## First things to say

| | |
|---|---|
| Apps and web | "Open Chrome and go to youtube.com", "Search PubMed for migraine" |
| Any window | "Click File", "Show numbers", "Scroll down", "Maximize", "Make this bold" |
| Dictation | "Start dictation" ... "New paragraph" ... "Stop dictation" |
| Selected text | "Translate this to German", "Explain this", "Correct this", then "Insert it" |
| Reminders | "Remind me in twenty minutes to call Sara" |
| Chess | "Knight to f3", "Castle kingside" |
| Bigger tasks | "Open Word and write a letter to my landlord" |
| Stop | "Stop", or just grab the mouse |

**[The full guide](docs/GUIDE.md)** has every command, the settings, updates and how to uninstall.
Something wrong? See **[Troubleshooting](docs/TROUBLESHOOTING.md)**, or say "report a problem".

![Freefall working in Notepad](docs/working.jpg)

## How good is it?

It is an early version, so watch what it does and keep it away from banking.

- **Understanding requests:** the small AI planned 94% of 88 everyday requests correctly that it had never seen, in about
  0.1 seconds each. The developer wrote those requests, as clean text. On the 70 that the large offline model `gemma4:e4b` can
  express too, the small AI got 93% right and the large one 43%.
- **Hearing:** 0.1 to 0.6 seconds per sentence on slow test machines. On 90 recordings of people reading in each language, 5% of the
  words were wrong in English and in German, and 10% in Persian. Short commands with a strong foreign accent are harder: of 270
  spoken by computer voices that imitate one, 74% led to the right action.
- **Chess:** 12 of 12 spoken moves were played on two browser boards.
- **Looking at the screen** is the slow and less reliable part offline. It can do the wrong thing and still report success.

## Safety and privacy

Ordinary code, not the AI, decides what needs your "yes", so text on a web page can't talk it out of that. It never types into
password fields and only starts apps from your Start menu. These are keyword checks, **not a guarantee**.

Your voice is turned into text on your PC in both modes, and no recording is kept. While it listens, anything said in the room
can be taken as a command; in online mode the text of it can go to the provider. Click the orb to pause.
[More about both](docs/GUIDE.md#safety).

## For developers

[docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) explains the code and the tests, and [training/](training/README.md) how the small AI
was made and how to train your own. Working on this with Claude? It reads [CLAUDE.md](CLAUDE.md) by itself.

## Built with

[Gemma 3](https://ai.google.dev/gemma/terms) (the small AI is a modified version, under the Gemma Terms of Use),
[Parakeet](https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3) and [tinyasr](https://github.com/dkaraush/tinyasr) (GPL-3.0 or later) for
speech, [faster-whisper](https://github.com/SYSTRAN/faster-whisper) as a fallback, [python-chess](https://github.com/niklasf/python-chess) (GPL-3.0), Qt for Python, ONNX Runtime and Ollama.

## Licence

Copyright (C) 2026 sssoroush1380-ui. Freefall is free software under the [GNU General Public License, version 3](LICENSE): you may use,
change and share it, and if you share it, then under the same terms and with the source code. It comes without any warranty.

The files in `freefall/planner/` are not covered by the GPL. They are a modified Gemma model and stay under the
[Gemma Terms of Use](https://ai.google.dev/gemma/terms).
