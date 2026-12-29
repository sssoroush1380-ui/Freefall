# Using Freefall

[Set up](#set-up) · [The bar](#the-bar) · [What to say](#what-to-say) · [Settings](#settings) · [Updates](#updates) ·
[Uninstall](#uninstall) · [Safety](#safety) · [Privacy](#privacy)

## Set up

After **Install.bat**, Freefall opens a window that checks your PC and suggests a setup.

![The setup window](home.png)

### Offline

1. Open **Brain > Offline**. If Ollama already has a suitable model, it is listed and chosen. Otherwise pick one to download:
   *Light* (1.9 GB) for PCs without a graphics card, *Standard* (3.3 GB) for about 6 GB of graphics memory.
2. Press **Finish setup** or **Download and install**. If Ollama itself is missing, Freefall installs it with Windows' own
   package manager; if that fails, get it from [ollama.com/download](https://ollama.com/download).
3. When it says "All set", press **Start**. From then on it works without internet.

### Online

1. Open **Brain > Online** and choose a provider.
2. Press **Get a key**, create a key on the provider's page and copy it.
3. Paste it and press **Connect**. The key is kept in Windows Credential Manager, not in a file.
4. Choose a model from the list. It must be able to see images.

| Provider | Cost | Worth knowing |
|---|---|---|
| Google Gemini | Free tier with daily limits | Each step of a task counts as one request. Models with "flash-lite" in the name usually allow many more a day. Google may use free-tier data to improve its products |
| OpenRouter | Some free models with daily limits | One key for many models |
| OpenAI | Pay per use | Separate from a ChatGPT subscription |

Limits and prices change, so check the provider's own page.

## The bar

![The bar](bar.jpg)

- **The orb** shows what is happening: calm at rest, rippling while you speak, rushing while it works, golden when it asks you.
  Click it to pause or resume listening.
- **The text** is what it heard, does or answers. Click it to type instead of talking.
- **Offline / Online** switches the AI. The **two sliders** open the settings. **✕** quits and frees the AI's memory.
- **Drag the bar** anywhere. It stays there. There is also an icon next to the clock.

While it works you see its own pointer and a glow around the screen. **To stop it**, say "stop", press any key, click, or move the
mouse quickly.

## What to say

You can talk normally: "could you get me some jazz on YouTube" works as well as "search YouTube for jazz". Several requests in
one sentence are fine, and so is changing your mind: "open Word, no wait, Excel".

![What to say, in the app](what-to-say.png)

| What | Examples |
|---|---|
| Apps | "Open Word", "Switch to Chrome", "Close this window", "Minimize", "Maximize", "Snap left" |
| Web | "Go to youtube.com", "Open Chrome and go to chess.com", "New tab", "Go back", "Refresh" |
| Search | "Search for train times", "Search PubMed for migraine", "Play some jazz on YouTube", "How do I get to the airport" |
| Clicking | "Click File", "Double click Data", "Press Enter". No name on the button? "Show numbers", then "seven" |
| Editing | "Copy", "Paste", "Undo", "Select all", "Make this bold", "Save it", "Type hello world" |
| Moving | "Scroll down", "Page up", "Go to the top", "Next slide" |
| Sound | "Volume up", "Mute", "Pause", "Next song" |
| Time | "What time is it", "Set a timer for ten minutes", "Remind me in an hour to take a break" (while Freefall is open) |
| Whole tasks | "Open Excel and make a table of my expenses", "Reply that Tuesday is fine" |
| Where is it? | "Where do I change the font?" It points and leaves the click to you |
| Questions | "Why is the sky blue?" |
| Freefall | "Stop", "Stop listening", "Report a problem", "Quit Freefall" |

**Dictation.** Click into a text field and say "start dictation". Everything you say is typed. "New line", "new paragraph" and
"scratch that" work as you would expect; "stop dictation" ends it. It doesn't type into passwords or terminals, and in chat
apps "new line" doesn't send the message.

**Selected text.** Select something and say "translate this to Persian", "explain this", "summarize this", "correct this", "make
this more polite". The answer appears on the bar. "Insert it" types it at the cursor.

**Your own shortcuts.** "When I say work mode, open Word and open EndNote." Then just say "work mode". "Show my shortcuts" lists
them, "forget the shortcut work mode" removes one.

**Chess.** Keep a flat 2D board fully visible and say "knight to f3", "e2 to e4", "bishop takes c6" or "castle kingside". From a new
game it learns what the pieces look like. When a pawn promotes, choose the piece yourself. Against the *computer* you can say
"make a move" and it picks one; it asks first, because such help against people is cheating.

**Languages.** English works best and has the most commands. German is understood for everyday requests. For Persian choose فارسی
under **Voice**; it has its own speech model, which comes with Freefall. There are fewer instant commands in Persian, and English
names of programs are sometimes misheard.

## Settings

| Page | What is there |
|---|---|
| This PC | What was found and what it recommends |
| Brain | Offline or online, model, provider, key |
| Voice | Always listening, "only when I say computer" (useful with a TV or other people in the room), spoken replies, language |
| The bar | Top, bottom, or wherever you dragged it |
| What to say | The list of examples |

With "Always listening" off, click the orb or hold a key to speak.

## Updates

Download the new version and double-click its **Install.bat**. That is all. It closes a running Freefall, copies only the files that
changed, and keeps your settings, key, shortcuts and models. Python parts are downloaded again only if the list of them
changed. Afterwards you can delete the downloaded folder.

## Uninstall

1. Quit Freefall.
2. Delete `%LOCALAPPDATA%\Programs\Freefall`, and the Freefall shortcuts on the desktop and in the Start menu.
3. For your settings and logs, delete `%APPDATA%\Freefall`. For saved keys, open Windows' Credential Manager and remove the entries
   for Freefall.
4. For the speech model, delete the folder starting with `models--istupakov--parakeet` in `%USERPROFILE%\.cache\huggingface\hub`.
5. Offline models belong to Ollama: `ollama list` shows them and `ollama rm NAME` removes one. Other programs may use them too.

## Safety

- It asks before clicking things like Send, Delete, Buy or Install, before Enter in chat and mail apps, and before using a
  terminal. Only a clear "yes" counts.
- It never types into password fields, and never closes a window you didn't ask it to close.
- It only starts apps that are in your Start menu; what you say is never run as a command.

The checks are plain code that recognises words in English, German and Persian. An unlabelled icon or another language can slip
through. Freefall can do whatever you can do on your PC, so watch it, and don't use it for banking or anything you can't undo.

## Privacy

- **Your voice** becomes text on your PC, always. Nothing is recorded, and with "Always listening" on the log doesn't contain
  what was said in the room. It does contain the steps of the tasks Freefall carried out.
- **Offline**, the AI runs on your PC, and Freefall refuses a model server that is somewhere else.
- **Online**, your requests, the contents of the window in front and a screenshot go to the provider you chose at every step that
  needs the screen; selected text goes there when you ask about it. Keep confidential things off the screen, and pause
  listening during private conversations.
- **"Report a problem"** saves a file on your desktop with the log, your last commands and a picture of your screen. It is not sent
  anywhere. Look at it before you share it.
