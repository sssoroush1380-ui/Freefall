# Freefall

A voice assistant that operates a Windows PC. Start with `README.md` for what it does and `docs/DEVELOPMENT.md` for how the code fits
together, the tests and common changes. `docs/TROUBLESHOOTING.md` lists known problems.

## Helping someone use it

- Install or update: run `Install.bat` (set `CI_NO_PAUSE=1` to run it unattended; the app is then not started). It installs to
  `%LOCALAPPDATA%\Programs\Freefall`. Never edit files there: change the repository and run Install.bat again.
- Something is broken: read `%APPDATA%\Freefall\log.txt` **before** starting the app again, then run the self-check from
  `docs/TROUBLESHOOTING.md`. It does not test the microphone.
- Freefall uses the real mouse and keyboard. Ask people to save and close their work before any test that acts.
- Never ask for an API key in the chat. It is pasted into the app's own window.
- Don't change antivirus, VPN or Windows security settings; show what you found and let the person decide.
- Ask before large downloads, and don't reinstall Ollama or its models if they are there.

## Changing the code

- Run `python -m pytest -q` (works on Linux too). Add a test with every fix.
- **GitHub Actions runs only on request**, and in a private copy it costs the owner minutes. Only write `[test]` or `[test-ai]` in a commit message
  when the owner agreed to it.
- `safety.py` and the checks in `Agent._act` protect the user. Don't weaken them to make something work.
- Prefer rules (`instant.py`) over the small AI, and the small AI over the large model: each step is far slower than the one before.
- `freefall/planner/` and `freefall/tiny/` hold files of 40 to 90 MB. Commit them only when a model really changed, since every version
  stays in the history.
- A "yes" to a safety question is only taken from the main speech model. Keep it that way (`Engine.judge`).
- `training/exam.txt` and `final_exam.txt` were used for tuning. `third_exam.txt` has been used once. For an honest new score, write new
  requests before looking at any mistakes.
- `tokenizers` must stay below version 1, and dependencies are listed only in `pyproject.toml`: changing them makes every user
  download packages again.
- With an open microphone, never log what was heard.
- Texts in the app are short, friendly and free of jargon.
