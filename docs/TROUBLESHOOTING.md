# Troubleshooting

First the quick test: click the text on the bar, type `open notepad` and press Enter.

- **Works typed but not spoken:** see [It doesn't hear me](#it-doesnt-hear-me).
- **Doesn't work typed either:** see [It hears but does nothing](#it-hears-but-does-nothing).
- **There is no bar:** see [It won't install or start](#it-wont-install-or-start).

The log is `%APPDATA%\Freefall\log.txt`, and the one from the time before is `log-previous.txt`.

## It won't install or start

| What you see | What to do |
|---|---|
| "Freefall needs Python 3.11 or newer" | Install [Python](https://www.python.org/downloads/), tick "Add python.exe to PATH", run Install.bat again |
| Install.bat closes at once | Extract the ZIP first; don't run it from inside the ZIP |
| Nothing happens when opening it | It is probably already running: look for the icon next to the clock. Only one can run at a time |
| "Freefall couldn't start" | The log says why |
| **Start** stays grey | The line at the bottom says what is missing. Offline: **Brain > Finish setup**. Online: connect a key |
| A download fails | Try again; large downloads continue where they stopped. If you use a VPN or proxy, try with it switched the other way. The speech model comes from huggingface.co |
| Antivirus blocks it | Freefall watches mouse and keyboard and isn't signed. Read the message and decide yourself whether to allow it |

A full self-check, in the Command Prompt, with Freefall closed:

```bat
"%LOCALAPPDATA%\Programs\Freefall\.venv\Scripts\python.exe" "%LOCALAPPDATA%\Programs\Freefall\packaging\freefall_app.py" --selftest
type "%APPDATA%\Freefall\log.txt"
```

It should end with `SELFTEST OK`. That doesn't include the microphone: if the line starting with `PC(` says `microphone=''`,
Windows found none.

## It doesn't hear me

1. **Paused?** The orb is dim and the bar says so. Click the orb.
2. **Permission:** Windows *Settings > Privacy & security > Microphone*, and there also "Let desktop apps access your microphone".
3. **The right microphone:** Freefall uses the Windows default. Change it under *Settings > System > Sound*.
4. **Too quiet:** does the orb ripple when you speak? If not, raise the input volume in the same place.
5. **It is talking itself.** While it speaks it can't hear you. Turn off **Speak replies**.
6. **"Only when I say computer"** is on, under Voice.
7. **Persian** needs the language set to فارسی.
8. **It mishears single words?** Short commands are the hardest. A few more words help: "open Notepad please" instead of "Notepad".

## It hears but does nothing

| What you see | Why |
|---|---|
| "Stopped, you took over" | A key, a click or a quick mouse movement stops it. Keep your hands off while it works |
| "The offline model isn't set up yet" | Ollama isn't running or has no suitable model: **Brain > Finish setup** |
| It takes very long | It is looking at the screen with the offline model. Simple commands and online mode are faster |
| "I can't get an answer from the model" | Online: the daily limit may be used up, or the key is no longer valid. The log has the provider's answer |
| "The provider didn't accept this key" | A copying mistake, or the provider doesn't serve your country or network |
| It can't find a button | Use its visible name, or "show numbers". Some programs, such as games, don't tell Windows about their buttons |
| Nothing works in one program | It may run as administrator. Windows blocks other programs from controlling it |

## Chess

- The whole board must be visible, flat and from above. 3D boards and very unusual designs don't work.
- "I can't tell all the pieces apart": start one new game and say any move, and it learns the design.
- "The board didn't accept...": is it your turn, and is the move legal?

## Getting help

Say **"report a problem"** right when it happens. It saves `Freefall-report-....zip` on your desktop. **Look through it first:** it
contains a picture of your screen and your last commands. Then open an issue in this repository and describe what you said,
what happened and what the bar showed. Attach the report only if you are happy for others to see it.
