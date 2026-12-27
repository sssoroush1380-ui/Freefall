"""Writes training examples: python training/make_data.py OUT.jsonl COUNT [SEED]. See FORMAT.md for the answers."""
from __future__ import annotations

import json
import random
import re
import sys
from pathlib import Path

R = random.Random()
LATIN, PERSIAN = (part.split() for part in Path(__file__).with_name("words.txt").read_text("utf-8").split("---"))


class Open(list):
    """A list of things that could be anything: often replaced by words the model has never seen in that place,
    so that it learns to copy what was said instead of remembering favourites."""

    def __init__(self, items, words=LATIN, chance=0.45, most=4):
        super().__init__(items)
        self.words, self.chance, self.most = words, chance, most


def strange(words, most: int) -> str:
    """One to four arbitrary words, some of them glued together into names nobody has heard of."""
    out = []
    for _ in range(R.randint(1, most)):
        w = R.choice(words)
        if R.random() < 0.25:
            w = w[:R.randint(2, 5)] + R.choice(words)[-R.randint(3, 6):]
        out.append(w)
    if len(out) > 2 and words is LATIN and R.random() < 0.5:
        out[1] = R.choice(["and", "of", "for", "in", "with", "the", "to", "on"])
    return " ".join(out)


def pick(x):
    if isinstance(x, Open) and R.random() < x.chance:
        return strange(x.words, x.most)
    return R.choice(x)


def say(pattern: str, **slots) -> str:
    """"[please ]open {app}[ for me]" with (a|b) choices and [optional] parts."""
    while m := re.search(r"\(([^()\[\]]*)\)|\[([^()\[\]]*)\]", pattern):
        part = pick(m[1].split("|")) if m[1] is not None else (pick(m[2].split("|")) if R.random() < 0.5 else "")
        pattern = pattern[:m.start()] + part + pattern[m.end():]
    return " ".join(pattern.format(**slots).split(" ")).replace("  ", " ").strip()


# ---------------------------------------------------------------- things people talk about
APPS = {  # how it is said -> how it is written in the answer
    "word": "word", "microsoft word": "word", "excel": "excel", "microsoft excel": "excel", "powerpoint": "powerpoint", "outlook": "outlook",
    "onenote": "onenote", "notepad": "notepad", "the calculator": "calculator", "calculator": "calculator", "paint": "paint", "teams": "teams",
    "slack": "slack", "zoom": "zoom", "skype": "skype", "discord": "discord", "telegram": "telegram", "spotify": "spotify", "steam": "steam",
    "vlc": "vlc", "endnote": "endnote", "zotero": "zotero", "mendeley": "mendeley", "spss": "spss", "stata": "stata", "rstudio": "rstudio",
    "matlab": "matlab", "python": "python", "visual studio code": "visual studio code", "vs code": "visual studio code", "foxit": "foxit",
    "the pdf reader": "foxit", "adobe acrobat": "acrobat", "photoshop": "photoshop", "after effects": "after effects", "premiere": "premiere",
    "blender": "blender", "obs": "obs", "audacity": "audacity", "the file explorer": "file explorer", "file explorer": "file explorer",
    "the settings": "settings", "settings": "settings", "the control panel": "control panel", "the task manager": "task manager",
    "the camera": "camera", "the clock": "clock", "the store": "microsoft store", "sticky notes": "sticky notes", "the snipping tool": "snipping tool",
    "the photos app": "photos", "the mail app": "mail", "whatsapp": "whatsapp", "signal": "signal", "firefox": "firefox", "edge": "edge",
    "microsoft edge": "edge", "chrome": "chrome", "google chrome": "chrome", "the browser": "chrome", "my browser": "chrome", "brave": "brave",
    "opera": "opera", "review manager": "review manager", "libreoffice writer": "libreoffice writer", "thunderbird": "thunderbird", "anki": "anki",
    "obsidian": "obsidian", "notion": "notion", "todoist": "todoist", "itunes": "itunes", "epic games": "epic games", "minecraft": "minecraft",
    "the voice recorder": "sound recorder", "maps": "maps", "the weather app": "weather", "autocad": "autocad", "figma": "figma", "docker": "docker",
}
BROWSER = ["chrome", "chrome", "google chrome", "firefox", "edge", "the browser", "microsoft edge", "brave"]
SITES = {
    "youtube": "youtube.com", "gmail": "gmail.com", "my gmail": "gmail.com", "google": "google.com", "google maps": "maps.google.com",
    "google drive": "drive.google.com", "google docs": "docs.google.com", "google translate": "translate.google.com",
    "google calendar": "calendar.google.com", "google scholar": "scholar.google.com", "google photos": "photos.google.com", "pubmed": "pubmed.gov",
    "wikipedia": "wikipedia.org", "chess.com": "chess.com", "lichess": "lichess.org", "amazon": "amazon.com", "ebay": "ebay.com", "netflix": "netflix.com",
    "facebook": "facebook.com", "instagram": "instagram.com", "twitter": "x.com", "reddit": "reddit.com", "linkedin": "linkedin.com",
    "github": "github.com", "stack overflow": "stackoverflow.com", "chatgpt": "chatgpt.com", "claude": "claude.ai", "duolingo": "duolingo.com",
    "whatsapp web": "web.whatsapp.com", "booking.com": "booking.com", "airbnb": "airbnb.com", "the bbc": "bbc.com", "cnn": "cnn.com",
    "the guardian": "theguardian.com", "paypal": "paypal.com", "twitch": "twitch.tv", "pinterest": "pinterest.com", "imdb": "imdb.com",
    "the cochrane library": "cochranelibrary.com", "clinicaltrials.gov": "clinicaltrials.gov", "coursera": "coursera.org", "udemy": "udemy.com",
    "the new york times": "nytimes.com", "der standard": "derstandard.at", "spiegel": "spiegel.de", "willhaben": "willhaben.at", "ikea": "ikea.com",
    "researchgate": "researchgate.net", "arxiv": "arxiv.org", "overleaf": "overleaf.com", "canva": "canva.com", "deepl": "deepl.com",
    "outlook web": "outlook.office.com", "openai.com": "openai.com", "microsoft.com": "microsoft.com", "apple.com": "apple.com", "nature.com": "nature.com",
    "weather.com": "weather.com", "skyscanner": "skyscanner.com", "tripadvisor": "tripadvisor.com", "digikala": "digikala.com", "aparat": "aparat.com",
}
DOMAINS = ["example.com", "nhs.uk", "who.int", "python.org", "mozilla.org", "nasa.gov", "orf.at", "zeit.de", "uptodate.com", "medscape.com", "kaggle.com",
           "dropbox.com", "speedtest.net", "bild.de", "tesla.com", "samsung.com", "hp.com", "lufthansa.com", "oebb.at", "bahn.de", "uni-graz.at", "isna.ir"]
THINGS = """the history of rome|cheap flights to paris|how to tie a tie|vegan recipes|the best laptops of this year|noise cancelling headphones|
quantum computing|how to remove red wine stains|electric cars|the exchange rate of the dollar|a good dentist|train times to salzburg|apartments for rent|
climate change|how to write a cover letter|second hand bikes|the population of canada|how to learn guitar|winter boots|a gift for my sister|holidays in greece|
python tutorials|how to boil rice|the symptoms of flu|back pain exercises|the tallest building in the world|concert tickets|car insurance|a moving company|
how to grow tomatoes|the meaning of the word serendipity|cat food|used cameras|the opening hours of the museum|jobs in munich|how to fix a dripping tap|
visa requirements for japan|a hairdresser|new science fiction books|the lyrics of let it be|birthday cake ideas|yoga for beginners|the moon landing|
world war two|solar panels|how to invest money|a cheap phone|local news|the stock market|formula one results|football scores|how to clean an oven|
the distance from vienna to budapest|wedding dresses|running plans for a marathon|coffee machines|the next solar eclipse|hiking trails near me|
kitchen tables|how vaccines work|a translation of guten morgen|bus tickets|free fonts|the recipe for tiramisu|how to change a tyre|baby names|
the best movies of all time|chess openings|the sicilian defence|how long to bake salmon|museums in london|cheap hotels in lisbon|how to delete an account""".replace("\n", "").split("|")
MUSIC = """jazz|classical music|mozart|some beatles songs|relaxing music|rain sounds|workout music|queen bohemian rhapsody|persian music|shajarian|german radio|
piano music|lofi|abba|taylor swift|eminem|music for studying|movie soundtracks|hans zimmer|a podcast about history|techno|christmas songs|googoosh|rammstein|
opera arias|guitar solos|sleep sounds|white noise|the new coldplay album|metallica|ebi|meditation music|beethoven's ninth|nineties hits""".replace("\n", "").split("|")
VIDEOS = """cat videos|cooking videos|a documentary about whales|the news|german lessons|a tutorial for excel|how to use spss|magnus carlsen|chess tutorials|funny videos|
the latest trailer|a video about volcanoes|ted talks|football highlights|home workouts|how to draw|english grammar lessons|a lecture on statistics|makeup tutorials|
how to repair a laptop|travel videos about iran|a guide to photoshop|bob ross|cartoons for kids|an interview with einstein|knitting for beginners|space documentaries""".replace("\n", "").split("|")
PAPERS = """statins and dementia|vitamin c and colds|exercise in older adults|diabetes and depression|covid vaccines|omega three and heart disease|breast cancer screening|
sleep apnea|aspirin in primary prevention|obesity in children|migraine treatment|sglt2 inhibitors|asthma and air pollution|antibiotic resistance|hypertension guidelines|
physical therapy after stroke|the gut microbiome|intermittent fasting|parkinson's disease|chronic kidney disease|meta analysis of knee surgery|smoking cessation|
fatty liver disease|ibuprofen and bleeding|cognitive behavioural therapy|osteoporosis in men|malaria prevention|machine learning in radiology""".replace("\n", "").split("|")
PEOPLE = ["anna", "thomas", "my boss", "maria", "ali", "sara", "my mother", "the landlord", "professor weber", "julia", "reza", "peter", "my wife", "my brother",
          "the hospital", "doctor klein", "mina", "john", "the team", "my colleague", "lisa", "david", "my sister", "the bank"]
PLACES = ["graz", "vienna", "the train station", "the nearest supermarket", "the hospital", "munich", "a petrol station", "the university", "the post office",
          "central park", "tehran", "a good pizza place", "the city hall", "a bakery", "the cinema", "ikea", "the swimming pool", "berlin", "a parking garage", "my hotel"]
WIKI = ["albert einstein", "the roman empire", "photosynthesis", "vienna", "cyrus the great", "black holes", "the french revolution", "ada lovelace", "penguins", "mount everest",
        "leonardo da vinci", "the great wall", "insulin", "alan turing", "the pyramids", "hafez", "volcanoes", "the amazon river", "sigmund freud", "dna"]
BUTTONS = ["save", "cancel", "ok", "next", "back", "continue", "settings", "file", "insert", "view", "download", "upload", "search", "log out", "log in", "sign in", "sign up", "sign out", "send", "submit", "add", "delete", "enter", "ok", "register", "home",
           "help", "more", "edit", "close", "play", "options", "apply", "browse", "open", "new game", "reply", "forward", "inbox", "profile", "messages", "data", "analyze",
           "layout", "references", "review", "design", "start", "finish", "skip", "accept all", "reject all", "show more", "add to cart", "checkout", "print", "share", "filters",
           "advanced", "details", "history", "bookmarks", "notifications", "my account", "contact", "menu", "export", "import", "variables", "formulas", "play online", "computer"]
NOTES = ["buy bread and cheese", "meeting at three with anna", "call the dentist", "hello world", "dear sir or madam", "thank you for your help", "the results are not significant",
         "pick up the parcel", "my phone number is 555 1234", "to do list", "chapter one", "see you tomorrow", "please find the file attached", "i will be there at five",
         "ask maria about the budget", "the patient was discharged on monday", "water the plants", "best regards sara", "good morning everyone", "apples pears and grapes",
         "remember the milk", "introduction", "pay the rent", "we should talk about this next week", "happy birthday", "no comment", "to be continued", "invoice number 4711"]
CHORES = ["check the oven", "call my mother", "take my medicine", "leave for the airport", "join the meeting", "turn off the stove", "stretch", "drink some water", "feed the cat",
          "send the report", "pick up the kids", "water the plants", "take a break", "look at the laundry", "pay the bill", "call anna back", "move the car", "book the tickets"]
WINDOWS = {  # program, titles, kind
    "": ([""], "none"), "explorer": (["Downloads", "Documents", "Pictures", "This PC", "Desktop", "Thesis"], "files"),
    "winword": (["Document1 - Word", "Letter.docx - Word", "Thesis.docx - Word", "Report final.docx - Word", "CV.docx - Word", "Dokument1 - Word"], "text"),
    "notepad": (["Untitled - Notepad", "notes.txt - Notepad", "Unbenannt - Editor", "todo.txt - Notepad"], "text"),
    "excel": (["Book1 - Excel", "Budget.xlsx - Excel", "Data 2026.xlsx - Excel", "Patients.xlsx - Excel"], "sheet"),
    "powerpnt": (["Presentation1 - PowerPoint", "Talk.pptx - PowerPoint", "Defense.pptx - PowerPoint"], "slides"),
    "outlook": (["Inbox - Outlook", "Posteingang - Outlook", "Untitled - Message"], "mail"),
    "chrome": (["New Tab", "News", "Google", "Wikipedia", "Weather", "Amazon", "Recipe for bread", "Login", "Form", "Search results", "Forum", "Blog", "Settings"], "page"),
    "msedge": (["New tab", "Bing", "News", "Shopping cart", "Contact"], "page"), "firefox": (["Mozilla Firefox", "Wiki", "Forum"], "page"),
    "acrobat": (["Paper.pdf", "Invoice.pdf", "Smith 2024.pdf"], "pdf"), "foxitpdfreader": (["Article.pdf", "Guidelines.pdf", "Manual.pdf"], "pdf"),
    "spss": (["Data Editor", "Output1 - IBM SPSS"], "stats"), "stata": (["Stata/SE 17", "Stata"], "stats"), "rstudio": (["RStudio"], "stats"),
    "telegram": (["Telegram", "Sara - Telegram"], "chat"), "slack": (["general - Slack", "Slack"], "chat"), "whatsapp": (["WhatsApp"], "chat"),
    "calculator": (["Calculator", "Rechner"], "calc"), "spotify": (["Spotify"], "media"), "vlc": (["film.mp4 - VLC"], "media"), "settings": (["Settings", "Einstellungen"], "none"),
}
VIDEO_TITLES = ["YouTube", "Guitar lesson 1 - YouTube", "Nature documentary - YouTube", "Netflix", "News live - YouTube", "Twitch", "Lecture 3 - YouTube"]
CHESS_TITLES = ["Chess.com - Play Chess Online", "Play Chess Online Against the Computer - Chess.com", "lichess.org", "Game vs Stockfish - Lichess"]
MAIL_TITLES = ["Inbox (3) - Gmail", "Gmail", "Re: Meeting - Gmail"]


def window(*kinds) -> tuple[str, str]:
    if "video" in kinds and R.random() < 1 / len(kinds):
        return pick(["chrome", "chrome", "msedge", "firefox"]), pick(VIDEO_TITLES)
    if "webmail" in kinds and R.random() < 1 / len(kinds):
        return "chrome", pick(MAIL_TITLES)
    fits = [(p, t) for p, (t, k) in WINDOWS.items() if not kinds or k in kinds]
    if not fits:
        return ("chrome", pick(VIDEO_TITLES))
    p, t = pick(fits)
    return p, pick(t)


THINGS, MUSIC, VIDEOS, PAPERS = Open(THINGS), Open(MUSIC, most=3), Open(VIDEOS, chance=0.3), Open(PAPERS)
PEOPLE, PLACES, WIKI, NOTES = Open(PEOPLE, chance=0.35, most=2), Open(PLACES, chance=0.4, most=2), Open(WIKI, most=3), Open(NOTES, most=7)

# ---------------------------------------------------------------- intents: each returns (words, steps, window)
ANY = lambda: window() if R.random() < 0.6 else ("", "")
OPEN = ["(open|start|launch|run|bring up|pull up|fire up|load|get|open up|start up) {x}[ for me]", "(i need|i want|give me|show me|get me|let's use|let's open) {x}",
        "{x} please", "can we (open|use|start) {x}", "i (need to|want to|have to|would like to) (use|work in|work with|open|start) {x}", "would you (open|start) {x}",
        "time to (open|use) {x}", "{x}", "(put|have) {x} (on the screen|open)", "is {x} (open|installed) if not (open|start) it"]
VISIT = ["(go to|visit|open|browse to|navigate to|take me to|bring me to|head over to|get on|go on|jump to|hop on) {x}", "(open|load|show me|bring up|pull up) [the ]{x} (website|page|site)",
         "i (want|need) to (go to|check|be on|visit|see) {x}", "(check|open up) {x}[ for me]", "{x} (please|website)", "(log in to|sign in to|log me into) {x}", "let's (go to|visit|check) {x}",
         "can you (get|open|bring) me {x}"]


def app():
    if R.random() < 0.15:  # a program we have never heard of
        x = strange(LATIN, 2)
        return say(pick(["(open|start|launch|run|bring up|fire up) {x}[ for me]", "(can|could) you (open|start) {x}", "(open|start) the (program|app) {x}"]), x=x), [f"open {x}"], ANY()
    said = pick(list(APPS))
    return say(pick(OPEN), x=said), [f"open {APPS[said]}"], ANY()


def web():
    if R.random() < 0.25:
        d = pick(DOMAINS + [d for d in SITES.values()])
        said = d.replace(".", " dot ") if R.random() < 0.35 else d
        return say(pick(VISIT), x=said), [f"web {d}"], ANY()
    said = pick(list(SITES))
    return say(pick(VISIT), x=said), [f"web {SITES[said]}"], ANY()


def search():
    k = R.random()
    if k < 0.36:
        x = pick(THINGS)
        w = pick(["(search|look|google|search online|search the web|search google|search the internet) for {x}", "(look up|google|find|research|check) {x}", "(find|show|get) me {x}",
                  "(find|look up|get) (some |)information (about|on) {x}", "i (want|need|would like) to (know|read|find out|learn) [something |more ]about {x}", "i'm looking for {x}",
                  "(what|anything) (can you find|do you find) (about|on) {x}", "can you (google|look up|check|search) {x}", "(let's|let me) (see|look for|search for) {x}",
                  "do a (quick |)search (for|on) {x}", "(show me|i want to see) (pictures|photos|images|results) (of|for) {x}"])
        w = w.replace(" for {x}", " {x}") if w.startswith("(search|look|google") and R.random() < 0.1 else w
        return say(w, x=x), [f"search google: {x}"], ANY()
    if k < 0.44:
        x, s = pick([("the weather in " + (c := pick(["berlin", "graz", "london", "tehran", "vienna", "new york", "paris"])), f"weather {c}"), ("the weather", "weather"),
                     ("the forecast for the weekend", "weather forecast weekend"), ("the weather today", "weather today"), ("tomorrow's weather", "weather tomorrow"),
                     ("the temperature outside", "temperature outside"), ("the news today", "news today"), ("the price of gold", "price of gold"), ("the euro to dollar rate", "euro to dollar rate")])
        w = pick(["what's {x}[ like]", "how is {x}", "(show|tell|give) me {x}", "(check|look up) {x}", "what is {x} (now|like|right now)"])
        if R.random() < 0.3:
            y = pick(["is it going to rain (today|tomorrow|this weekend)", "do i need an umbrella (today|tomorrow)", "how (warm|cold) will it be tomorrow", "will it snow (today|this week)"])
            y = say(y)
            return y, [f"search google: weather {re.search(r'(today|tomorrow|this weekend|this week)', y)[1]}"], ANY()
        return say(w, x=x), [f"search google: {s}"], ANY()
    if k < 0.62:
        x = pick(pick([MUSIC, VIDEOS, THINGS]))
        w = pick(["(play|put on|start|turn on) {x}[ on youtube]", "(play|find|show|search) {x} on youtube", "i (want|would like|feel like|am in the mood) to (listen to|hear|watch|see) {x}",
                  "(search|look on|check|go on) youtube for {x}", "let's (watch|listen to|hear|put on) {x}", "(find|show) me (a video|videos|something) (about|on|with) {x}",
                  "can (we|you) (watch|play|put on) {x}", "youtube {x}", "(listen to|watch) {x}[ on youtube]", "how about (some |){x}"])
        w = w if "am in the mood" not in w else "i (want|would like) to (listen to|hear|watch|see) {x}"
        return say(w, x=x), [f"search youtube: {x}"], ANY()
    if k < 0.76:
        x = pick(PAPERS)
        if R.random() < 0.55:
            return say(pick(["(search|check|look in|go through) pubmed for {x}", "(find|look up|search) {x} (on|in) pubmed", "pubmed {x}", "what does pubmed (say|have) (about|on) {x}",
                             "(find|get) me (articles|studies|papers|trials) (about|on) {x} (on|in|from) pubmed"]), x=x), [f"search pubmed: {x}"], ANY()
        return say(pick(["(find|look for|search for|get|show me|find me) (papers|studies|articles|publications|research|literature|clinical trials|evidence) (on|about|for) {x}",
                         "(search|check) (google |)scholar for {x}", "is there (any |)(research|evidence|literature) (on|about) {x}", "i need (papers|references|sources|studies) (on|about) {x}"]), x=x), \
            [f"search scholar: {x}"], ANY()
    if k < 0.9:
        x = pick(PLACES)
        return say(pick(["how do i get to {x}", "(show me|give me|find) (the way|directions|the route) to {x}", "where is {x}", "(find|show me) {x} on (the map|google maps|maps)",
                         "(navigate|directions) to {x}", "how far is {x}", "(search|look for) {x} on (the map|maps|google maps)", "where can i find {x}", "is there {x} (nearby|near me|around here)"]), x=x), \
            [f"search maps: {x}"], ANY()
    x = pick(WIKI)
    return say(pick(["(look up|search|find|open) {x} (on|in) wikipedia", "(search|check) wikipedia for {x}", "wikipedia {x}", "(show me|open) the wikipedia (page|article) (of|about|on|for) {x}",
                     "what does wikipedia say about {x}"]), x=x), [f"search wikipedia: {x}"], ANY()


SWITCHABLE = ["word", "excel", "chrome", "outlook", "powerpoint", "notepad", "teams", "slack", "spotify", "telegram", "spss", "stata", "endnote", "firefox", "file explorer", "calculator", "rstudio"]


def switch():
    x = pick(SWITCHABLE)
    alias = {"excel": ["my table", "the spreadsheet", "my excel sheet"], "chrome": ["the browser", "the internet"], "word": ["my document", "the letter", "my text"],
             "outlook": ["my mails", "my mail program"], "powerpoint": ["my slides", "the presentation"], "spotify": ["my music"]}
    said = pick(alias[x]) if x in alias and R.random() < 0.3 else x
    return say(pick(["(switch|go back|change|jump|return|swap|get back|flip) to {x}[ again]", "(back to|over to) {x}", "(show|bring) me (back to |){x} again", "switch over to {x}",
                     "bring {x} (to the front|back|forward|back up)", "let's (go|get) back to {x}", "i want {x} (back|in front)", "(focus|activate) {x}"]), x=said), [f"switch {x}"], ANY()


def click():
    x = pick(BUTTONS)
    w = pick(["(click|press|tap|hit|select|choose|push|click on|tap on|press on) {x}", "(click|press|hit|tap|push) the {x} button", "(click|press|open) the {x} (tab|link|menu|icon)", "(choose|select|pick) {x}",
              "(go to|open) {x} in the menu", "(can|could) you (click|press) [on ]{x}", "press the button (that says|called|labelled) {x}", "i want to click [on ]{x}", "{x} button"])
    if x in ("home", "back", "enter", "print", "delete") and w.startswith("(click|press|tap"):
        w = "click [on ]{x}"
    return say(w, x=x), [f"click {x}"], window("page", "text", "sheet", "mail", "stats", "none", "files")


def write():
    x = pick(NOTES)
    w = pick(["(type|write|write down|enter|put|insert|put down|note down|jot down) {x}[ here]", "(type|write) the (words|text|sentence|following) {x}", "(put|write|type) {x} in (here|there|this field|the box)",
              "please (type|write) {x}", "note {x}", "(make|take) a note (that says|saying) {x}"])
    if "note (that" in w:
        w = "(make|take) a note (that says|saying) {x}"
    return say(w, x=x), [f"type {x}"], window("text", "sheet", "page", "chat", "mail")


KEYS = [  # steps, phrasings, kinds of window
    ("press ctrl+c", ["copy[ this| that| it]", "(copy|take) (the selected text|what i selected|the selection|this part)", "put this (on|in) the clipboard", "make a copy of this text"], ()),
    ("press ctrl+v", ["paste[ it| that| it here| it in]", "(paste|insert|put) (what i copied|the clipboard|the copied text)[ here]", "drop it (in |)here"], ("text", "mail", "chat", "sheet")),
    ("press ctrl+x", ["cut (this|that|it)[ out]", "cut the (selection|selected text)"], ("text", "mail")),
    ("press ctrl+z", ["undo[ that| it| this]", "(take|go) (that |)back (one step|a step)", "(oh no|oops|damn) (go back one step|undo that|bring it back|that was a mistake)", "(bring|get) (it|that|the text) back[ i deleted (it|too much)]", "(that was wrong|oops|wrong|no not that) undo[ it]", "reverse (that|the last step|the last change)", "revert (that|it)",
                      "undo (the last|my last) (step|change|thing|action)", "i didn't (want|mean) that[ take it back]"], ("text", "sheet", "slides", "mail", "stats")),
    ("press ctrl+y", ["redo[ that| it]", "do (that|it) again", "(bring|put) (that|it) back again"], ("text", "sheet", "slides")),
    ("press ctrl+s", ["save[ this| it| that| the file| the document| my work| everything]", "(store|keep) (this|the file|my changes)", "don't lose this save it", "make sure (this|it) is saved"],
     ("text", "sheet", "slides", "stats")),
    ("press ctrl+a", ["select (all|everything|the whole text|all of it|the entire (page|document))", "mark (everything|all|the whole text)", "highlight everything"], ("text", "page", "sheet", "mail")),
    ("press ctrl+b", ["(make|turn|set) (this|it|that|the text|the title|the selection) bold", "bold[ this| that| text]", "(put|write) (this|it) in bold", "i want (this|it) (in |)bold", "thicker letters"], ("text", "slides", "mail", "sheet")),
    ("press ctrl+i", ["(make|turn|set) (this|it|that|the text|the word) italic", "italic[s| this]", "(put|write) (this|it) in italics", "slanted text"], ("text", "slides", "mail", "sheet")),
    ("press ctrl+u", ["underline[ this| that| it| the word| the title]", "put a line under (this|it)", "(make|get) (this|it) underlined"], ("text", "slides", "mail", "sheet")),
    ("press ctrl+e", ["(center|centre) (this|it|the text|the title|the paragraph)", "(put|move) (this|it|the title) in the (middle|center)", "align (this|it) in the (middle|center)"], ("text",)),
    ("press ctrl+l", ["align (this|it|the text) (left|to the left)", "left align[ this]", "(put|move|push|shift) (the text|this text|the paragraph|the line) (to|on|over to) the left[ side| margin]"], ("text",)),
    ("press ctrl+r", ["align (this|it|the text) (right|to the right)", "right align[ this]", "(put|move|push|shift) (the text|this text|the paragraph|the line) (to|on|over to) the right[ side| margin]"], ("text",)),
    ("press ctrl+p", ["print[ this| it| the page| the document]", "(i need|i want|make) (this|it) (on paper|printed)", "send (this|it) to the printer", "get me a printout"], ("text", "page", "pdf", "sheet", "slides")),
    ("press ctrl+f", ["(open |)(find|search) (in|on) (this|the) (page|document)", "search (this|the) (page|document|text)", "open the search (box|field)"], ("text", "page", "pdf")),
    ("press ctrl+n", ["(new|start a new|create a new|make a new|blank|open a blank|i need a new) (document|file|sheet|page)"], ("text", "sheet", "slides")),
    ("press ctrl+o", ["open (a|another) (file|document)", "(show|open) the open dialog"], ("text", "sheet", "slides", "stats")),
    ("press ctrl+t", ["[open |make |give me |start ](a new|another|one more|a fresh|an empty) tab", "new tab"], ("page",)),
    ("press ctrl+w", ["close (this|the|the current) tab", "(shut|kill|get rid of) this tab", "i don't need this tab[ anymore]", "close this page"], ("page",)),
    ("press ctrl+shift+t", ["(reopen|restore|bring back|open again|get back) (the|that|my) (last |closed |last closed |previous )tab", "i closed (a|the|the wrong) tab (by accident|bring it back|by mistake get it back)", "undo closing the tab"], ("page",)),
    ("press ctrl+tab", ["[go to |show me |switch to ]the next tab", "next tab", "one tab (further|to the right)"], ("page",)),
    ("press ctrl+shift+tab", ["[go to |show me |switch to ]the (previous|last) tab", "previous tab", "one tab (back|to the left)"], ("page",)),
    ("press alt+left", ["go back[ to the last page| a page| one page]", "(previous|last) page", "back[ please]", "take me back", "return to the (previous|last) (page|site)"], ("page", "files")),
    ("press alt+right", ["go forward[ again| a page]", "forward[ again]", "(next|one) page forward"], ("page", "files")),
    ("press f5", ["(refresh|reload|update)[ this| it| the page| the site| the website]", "load (this|the page|it) again", "(the page|it) is stuck reload it"], ("page",)),
    ("press f5", ["(start|begin|run|play|launch) (the |my |)(presentation|slideshow|slide show|talk)", "present (this|it|now)", "show (the slides|it) in full screen", "let's present"], ("slides",)),
    ("press right", ["[go to |show ]the next slide", "next slide", "(one slide|a slide) (further|forward)", "(continue|advance) to the next slide"], ("slides",)),
    ("press left", ["[go to |show |go back to ]the (previous|last) slide", "previous slide", "one slide back"], ("slides",)),
    ("press ctrl+m", ["(add|insert|make|create|new|i need) (a new|another|one more|an empty) slide"], ("slides",)),
    ("press esc", ["(stop|end|exit|leave|quit) (the |)(presentation|slideshow|full screen|fullscreen)", "escape", "(press|hit) escape", "(leave|get out of) full screen"], ("slides", "video")),
    ("press alt+f4", ["close (this|the|the current) (window|program|app|application)", "(shut|quit|exit|end|kill) this (window|program|app)", "i'm done (here|with this) close it", "close (word|excel|this)[ now]"],
     ("text", "sheet", "slides", "pdf", "stats", "calc", "page")),
    ("press alt+tab", ["(switch|change|swap) (the |)(window|windows|programs)", "[go to |show me |switch to ]the (other|last|previous) (window|program|app)", "back to the last window", "flip between the windows"], ()),
    ("press win+d", ["show [me ](the|my) desktop", "(hide|minimize|clear) (everything|all windows|all the windows|all of this)[ away]", "(clear|clean) my screen", "i want to see (the|my) desktop"], ()),
    ("press win+up", ["(maximize|enlarge) [this|it|the window|this window]", "make (this|the) window (bigger|as big as possible|full size)", "(fill|use) the whole screen"], ()),
    ("press win+left", ["(put|move|snap|dock|send) (this|it|the window) (to the left|on the left|left)[ half| side]", "left half of the screen", "window to the left"], ()),
    ("press win+right", ["(put|move|snap|dock|send) (this|it|the window) (to the right|on the right|right)[ half| side]", "right half of the screen", "window to the right"], ()),
    ("press win+l", ["lock (the |my |this |)(screen|pc|laptop|computer)", "i'm (leaving|going for lunch|off to lunch|stepping out|off to a meeting) lock (the screen|it|up)", "lock (it|up)[ i'm leaving| please]"], ()),
    ("press win+e", ["(show|open) my files", "open (a|the) folder window"], ()),
    ("press win+printscreen", ["[take|make|do|grab] a screenshot", "(capture|save|photograph) (the|my) screen", "take a (picture|photo) of (my|the) (screen|desktop)"], ()),
    ("press ctrl+home", ["(go|scroll|jump|take me) (to the |all the way to the )(top|beginning|start)", "(all the way|right) up", "beginning of the (page|document)"], ("text", "page", "pdf")),
    ("press ctrl+end", ["(go|scroll|jump|take me) (to the |all the way to the )(bottom|end)", "(all the way|right) down", "(bottom|end) of the (page|document)"], ("text", "page", "pdf")),
    ("press ctrl+plus", ["zoom in", "(make|get) (this|it|the page|everything|the letters) (bigger|larger)", "i can't read this (it's too small|make it bigger)", "(bigger|larger) (text|letters|font) please"], ("page", "pdf")),
    ("press ctrl+minus", ["zoom out", "(make|get) (this|it|the page|everything) smaller", "(this|it) is too big (zoom out|make it smaller)"], ("page", "pdf")),
    ("press f11", ["[go ](full screen|fullscreen)[ please| mode]", "(show|make) (this|the page|it) full screen"], ("page",)),
    ("press f", ["[make |put |watch ](this|it|the video) [in |on ](full screen|fullscreen)", "(full screen|fullscreen|enlarge the video)"], ("video",)),
    ("press enter", ["(press|hit|push|tap) (enter|return|the enter key)", "enter", "confirm with enter", "(new|next|another) line", "start a new line", "line break"], ("text", "chat", "mail")),
    ("press enter; press enter", ["(new|next|start a new|another) paragraph", "(leave|skip) a line", "(empty|blank) line"], ("text", "mail")),
    ("press tab", ["(press|hit) (tab|the tab key)", "(go to |jump to |)the next (field|cell|box)"], ("page", "sheet")),
    ("press backspace", ["(delete|remove|erase) (the last (letter|character)|one letter)", "(press |hit |)backspace"], ("text", "chat", "mail")),
    ("press ctrl+backspace", ["(delete|remove|erase|scratch) (the last|that|this last) word"], ("text", "chat", "mail")),
    ("press delete", ["(delete|remove|erase) (this|it|that|the selection|the selected (text|file))", "(throw|take) (this|it) away", "get rid of (this|it)", "(throw|put|toss|move) (this|it|the file) (in|into) the (bin|trash|recycle bin)"], ("text", "files", "sheet")),
    ("press ctrl+a; press delete", ["(delete|erase|clear|remove) (everything|all of it|all the text|the whole text)", "(empty|clear) the (page|document)", "start over with an empty page"], ("text",)),
    ("press ctrl+a; press ctrl+c", ["(copy|take) (everything|all of it|the whole (text|page|document)|all the text)", "select (all|everything) and copy it"], ("text", "page", "mail")),
    ("press ctrl+a; press ctrl+b", ["(make|turn) (everything|all of it|the whole text) bold", "everything in bold"], ("text",)),
    ("press ctrl+h", ["open (find and |)replace", "(find and replace|search and replace)"], ("text", "sheet")),
    ("press f2", ["rename (this|it|the file|this file|the folder|this folder)", "(change|edit) the (name|filename) of (this|the file)", "give (this|the file) (a new|another) name"], ("files",)),
    ("press ctrl+shift+n", ["(make|create|add|new|i need) (a |)(new |)folder"], ("files",)),
    ("press ctrl+d", ["(bookmark|save) this (page|site)[ as a bookmark]", "add (this|it) to my (bookmarks|favourites|favorites)"], ("page",)),
    ("press ctrl+shift+delete", ["(clear|delete) (my |the |)(browsing |browser |)history"], ("page",)),
    ("press ctrl+k", ["(insert|add) a link[ here]"], ("text", "mail")),
    ("press playpause", ["(pause|resume|continue|unpause)[ the| this] (music|song|video|movie|playback|film)", "(pause|play|continue)[ it| that]", "(stop|hold) the (music|song|video) (for a moment|please|for a second)",
                         "(go on|carry on|keep) playing", "hit (play|pause)"], ("video", "media", "none")),
    ("press nexttrack", ["(next|skip this|skip the|another) (song|track)", "(skip|play the next one|i don't like this (song|one)|something else please)", "next one"], ("media",)),
    ("press nexttrack", ["(next|skip this|skip the) (song|track)", "play the next (song|track)"], ()),
    ("press previoustrack", ["(previous|last) (song|track)", "(play|go back to) the (previous|last) (song|track|one)", "(play that|that song) again", "(give me|play|back to) the (song|track|one) (before|before this one|from before)", "(one|a) (song|track) back"], ("media", "none")),
]


def kind_of(where) -> str:
    return "video" if where[1] in VIDEO_TITLES else "webmail" if where[1] in MAIL_TITLES else WINDOWS.get(where[0], ("", "page"))[1]


def key(where=None):
    """Some shortcuts mean different things in different programs, so in a chain they must fit the window in front."""
    steps, phrases, kinds = pick([k for k in KEYS if where is None or not k[2] or kind_of(where) in k[2]])
    return say(pick(phrases)), steps.split("; "), where or (window(*kinds) if kinds else ANY())


def small():
    """Volume, scrolling, clocks, dictation and the like."""
    k = pick(["volume", "volume", "scroll", "scroll", "timer", "timer", "timer", "time", "date", "dictate", "numbers", "minimize", "quit", "sleep"])
    if k == "volume":
        d, w = pick([("up", ["(turn|crank) (it|the volume|the sound|the music) up[ a bit| a little]", "(louder|more volume)[ please]", "make it (louder|a bit louder)", "i can't hear (it|anything|this|you)[ well]",
                             "(raise|increase) the (volume|sound)", "volume up", "it's (too quiet|very quiet|so quiet)", "speak up", "i can (hardly|barely) hear (it|you|the music|a thing)", "a bit more (sound|volume)", "(crank|pump) up the (volume|sound|music)"]),
                     ("down", ["(turn|bring) (it|the volume|the sound|the music) down[ a bit| a little]", "(quieter|softer|less volume)[ please]", "make it (quieter|less loud)", "(lower|reduce|decrease) the (volume|sound)",
                               "volume down", "(this|that|it) is (way |)too loud", "not so loud", "(turn|keep) (that|this) (noise|racket) down", "my ears hurt", "(it|this|the music|the video)'s (too|way too|a bit too) loud", "(take|bring) (it|the volume) down (a notch|a little)", "(tone|quiet) it down"]),
                     ("mute", ["mute[ it| the sound| the computer| this]", "(turn|switch) (off the sound|the sound off|the sound back on)", "(unmute|sound on|sound off|no sound please)", "(silence|make the computer silent)", "be quiet for a call", "(shh|hush|quiet|silence)[ please| now]", "(shut|kill|cut) the (sound|noise|audio)[ off]"])])
        return say(pick(w)), [f"volume {d}"], ANY()
    if k == "scroll":
        d, w = pick([("down", ["scroll (down|further down|down a bit|a bit down|down please)", "(further|go|move|keep going|a bit) down", "(show me|what is) (what's |)(below|further down)", "page down", "(more|continue|keep scrolling)", "read on"]),
                     ("up", ["scroll (up|further up|up a bit|a bit up|back up)", "(go|move|a bit|back) up[ a bit]", "page up", "(what was|show me what's) above", "higher"])])
        return say(pick(w)), [f"scroll {d}"], window("page", "text", "pdf", "chat", "mail")
    if k == "timer":
        n, unit, s = duration()
        what = pick(CHORES)
        if R.random() < 0.45:
            return say(pick(["remind me in {n} to {w}", "in {n} remind me to {w}", "remind me to {w} in {n}", "tell me to {w} in {n}", "i have to {w} in {n} remind me", "don't let me forget to {w} in {n}"]), n=n, w=what), \
                [f"timer {n}: {what}"], ANY()
        return say(pick(["(set|start|make|put on) a timer (for|of) {n}", "timer {n}", "{n} timer", "(wake me|call me|tell me|alert me|ping me|let me know) (in|after) {n}", "(count|time) {n}", "alarm in {n}",
                         "(set|give me) an alarm (in|for) {n}"]), n=n), [f"timer {n}"], ANY()
    phrases = {
        "time": ["what time is it", "(what's|tell me|give me|do you know) the time", "how late is it", "(is it|what's) late already what time is it", "the time please"],
        "date": ["what('s| is) (the date|today's date|the day)[ today]", "(what|which) day (is it|is today)", "what's today", "tell me (the date|today's date)", "what month is it"],
        "dictate": ["(start|begin|take|i want to|let's|switch to) (dictation|dictate|dictating)", "(write down|type) (what|everything) i say", "(take|start taking) (a |)dictation", "i('ll| will) (dictate|talk) and you (write|type)",
                    "listen and (type|write)", "i'll (talk|speak|say it) (you|and you) (write|type)[ it down| along]", "(please |)(take|write) this down as i speak", "(put|get) my words (on the page|on paper)"],
        "numbers": ["(show|display|give me|put) (the |)numbers", "(number|label) (the buttons|everything|the links)", "(show|put) (numbers|labels) on (the buttons|the screen|the links)", "which buttons are there show numbers"],
        "minimize": ["minimize[ this| it| the window| this window]", "(put|send) (this|the window|it) (away|down|to the taskbar)", "make this window (disappear|go away|vanish)", "hide this[ window| program]", "(get|move) this (window |)out of (my|the) way", "i don't need this window (now|right now)"],
        "quit": ["(quit|exit|close|shut down|turn off|end) (freefall|yourself|the assistant)", "(goodbye|bye bye|good night) freefall", "you can (go|stop|close yourself) now i'm done for today", "(that's|that is|that was|this is) (all|it|everything) (for today|for now|thanks) (close|shut down|turn off) (yourself|now)", "(shut|switch|turn) yourself (down|off)", "(alright|okay) (close|end) yourself", "i don't need you anymore[ today| for today]"],
        "sleep": ["(stop|pause) listening[ to me]", "(go to sleep|take a nap|don't listen)[ now| for a moment| for now]", "(be quiet|stop) and don't listen", "turn (your|the) microphone off", "mute your (ears|microphone)"],
    }
    return say(pick(phrases[k])), [k], ANY()


WORDS_N = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty".split()


def spoken(n: int) -> str:
    if n <= 20:
        return WORDS_N[n]
    tens = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"][n // 10 % 10] if n < 100 else ""
    return (tens + (" " + WORDS_N[n % 10] if n % 10 else "")) if n < 100 else str(n)


def duration() -> tuple[str, str, int]:
    k = R.random()
    if k < 0.12:
        return pick([("half an hour", "", 1800), ("an hour", "", 3600), ("a minute", "", 60), ("an hour and a half", "", 5400), ("a quarter of an hour", "", 900), ("one and a half hours", "", 5400),
                     ("two and a half hours", "", 9000), ("a couple of minutes", "", 120), ("three quarters of an hour", "", 2700), ("one and a half minutes", "", 90)])
    n = pick([1, 2, 3, 4, 5, 5, 6, 7, 8, 9, 10, 10, 12, 15, 15, 20, 20, 25, 30, 30, 35, 40, 45, 50, 60, 90, R.randint(1, 99)])
    unit, size = pick([("minute", 60), ("minute", 60), ("minute", 60), ("second", 1), ("hour", 3600)])
    if unit == "hour":
        n = pick([1, 2, 3, 4, 5, 6, 8])
    said = str(n) if R.random() < 0.5 else spoken(n)
    if unit == "hour" and R.random() < 0.2:
        m = pick([5, 10, 15, 20, 30, 45])
        return f"{said} hour{'s' if n > 1 else ''} and {m if R.random() < .5 else spoken(m)} minutes", "", n * 3600 + m * 60
    return f"{said} {unit}{'s' if n > 1 else ''}", "", n * size


LANGS = ["german", "english", "persian", "farsi", "french", "spanish", "italian", "turkish", "arabic", "russian"]


def selection():
    where = window("pdf", "page", "text", "mail")
    this = pick(["this", "that", "this text", "this paragraph", "this sentence", "the selected text", "the selection", "this part", "this section", "it", "these lines"])
    k = R.random()
    if k < 0.34:
        x = pick(LANGS)
        return say(pick(["translate {t} (to|into|in) {x}", "(put|turn|convert) {t} into {x}", "(what is|what's|how do you say) {t} in {x}", "i (need|want) {t} in {x}", "(give me|make|write) {t} in {x}", "{x} translation (of {t}|please)"]),
                   t=this, x=x), [f"selection translate {'persian' if x == 'farsi' else x}"], where
    kind, phrases = pick([
        ("explain", ["(explain|clarify) {t}[ to me| please]", "what (does|do) {t} mean", "i (don't|do not) (understand|get) {t}", "what is {t} (saying|about)", "help me understand {t}", "(explain|say) {t} (simply|in simple words)", "break {t} down for me"]),
        ("summarize", ["(summarize|summarise|sum up) {t}", "(give me|make|write) a (summary|short summary) of {t}", "what are the (main|key) points (of|in) {t}", "(tl dr|too long give me the short version of {t})", "{t} in one sentence",
                       "(boil|cut) {t} down to the (essentials|main point)", "(give me|what is) the (short version|gist|essence) of {t}"]),
        ("correct", ["(correct|proofread|fix) {t}", "(check|fix|correct) the (spelling|grammar|mistakes|errors) (in|of) {t}", "are there any (mistakes|errors|typos) in {t}", "clean up {t}[ for me]", "is {t} correct if not fix it"]),
        ("shorten", ["(shorten|condense) {t}", "make {t} (shorter|more concise|briefer)", "{t} is too (long|wordy) (shorten it|make it shorter|cut it down)", "(cut|trim) {t} (down|a bit)"]),
        ("rephrase more formal", ["make {t} (more formal|more professional|sound professional|sound more formal)", "rewrite {t} (formally|in a formal style|more formally)"]),
        ("rephrase more polite", ["make {t} (more polite|friendlier|sound nicer|politer)", "say {t} (more politely|in a nicer way)"]),
        ("rephrase", ["(rephrase|reword|rewrite|paraphrase) {t}", "say {t} (differently|in other words|another way)", "find (another|a better) way to say {t}"]),
        ("rephrase simpler", ["(simplify) {t}", "make {t} (simpler|easier to read|easier to understand)"]),
        ("rephrase better", ["(improve|polish) {t}", "make {t} (better|sound better|nicer to read)"])])
    return say(pick(phrases), t=this), [f"selection {kind}"], where


PIECES = ["knight", "bishop", "rook", "queen", "king", "pawn"]


def chess():
    sq = lambda: pick("abcdefgh") + pick("12345678")
    where = (pick(["chrome", "msedge", "firefox"]), pick(CHESS_TITLES)) if R.random() < 0.85 else ANY()
    k, a, b, p = R.random(), sq(), sq(), pick(PIECES)
    if a == b:
        b = "e4" if a != "e4" else "d4"
    spread = lambda s: s if R.random() < 0.7 else s[0] + " " + (s[1] if R.random() < .5 else WORDS_N[int(s[1])])
    if k < 0.3:
        return say(pick(["{a} to {b}", "{a} {b}", "(move|play|go) {a} to {b}", "(move|take) (the piece|my piece|the one) (on|from) {a} to {b}", "from {a} to {b}", "(move|put) [my |the ]{p} (from|on) {a} to {b}"]),
                   a=spread(a), b=spread(b), p=p), [f"chess {a}{b}"], where
    if k < 0.66:
        return say(pick(["{p} [to ]{b}", "(move|play|put|bring) [my |the ]{p} (to|on|onto) {b}", "{p} (takes|captures|takes on) {b}", "(take|capture) (on|the piece on|the {q} on|whatever is on) {b} with [my |the ]{p}",
                         "{p} takes [the ]{q} (on|at) {b}", "i (want|would like) to (move|play) [my |the ]{p} to {b}", "let's play {p} {b}"]), p=p, b=spread(b), q=pick(PIECES[:4] + ["pawn"])), \
            [f"chess {b}" if p == "pawn" else f"chess {p} {b}"], where
    if k < 0.76:
        return say(pick(["{b}", "(play|move to|go) {b}", "pawn {b}", "(push|move) (the |my |)pawn to {b}"]), b=spread(b)), [f"chess {b}"], where
    if k < 0.88:
        long = R.random() < 0.4
        return say(pick(["castle long", "castle queenside", "(castle|castling) on the (long|queen's) side", "long castle", "castle to the queenside"] if long else
                        ["castle[ short| kingside]", "(castle|castling) on the (short|king's) side", "short castle", "castle to the kingside", "do a castle", "bring the king to safety castle"])), \
            [f"chess castle {'long' if long else 'short'}"], where
    return say(pick(["(make|play|do|choose|find) (a|the best|a good|the next|your|your best) move", "(play|move|decide) for me", "(it's|now it's) your turn", "what (would you play|is the best move)[ here]", "you (move|play|choose)",
                     "(make|choose) a move (for me|yourself)", "play (something|anything)"])), ["chess choose"], where


SCREEN = [  # goals that need looking; {g} is what remains. phrase, goal, windows
    (["(open|click|choose|play|take) the (first|second|third|last|top) (result|link|video|one|item|message|mail)"], None, ("page", "mail", "video")),
    (["(count|how many) (the |)(words|pages|characters)[ (does this have|are there)]", "(put|add|show) (page numbers|the date|my name|a line|a border|the logo) (at|on) (the |)(bottom|top|first page|every page|the side)", "(set|make) the (line spacing|margins|indent) (to |)(double|one and a half|wider|single)", "(insert|add|make|create) a table with (two|three|four|five) (rows|columns)[ and three (rows|columns)]", "(add|insert) (a picture|an image|a footnote|page numbers|a header|a table of contents|a chart|a comment)"], None, ("text",)),
    (["(change|set) the (font|font size|colour|color|line spacing|margins) to (arial|calibri|14|12|red|blue|1.5|narrow)", "make the (title|heading|first line) (red|blue|bigger|green)"], None, ("text", "slides")),
    (["(replace|change) (every|all|each) (colour|he|patient|2025|foo) (with|to|by) (color|she|participant|2026|bar)[ everywhere]"], None, ("text", "sheet")),
    (["what is the (average|sum|highest value|lowest value|median) (of|in) (this column|column b|these cells|the table)", "(put|insert|add) (today's date|the time|a formula|a dropdown) (here|in here|in this cell)", "(sum|add up|average|sort|calculate the (mean|average|total) of) (this column|column (a|b|c)|the (first|second|last) column|these numbers|the values)", "(make|draw|insert) a (bar chart|line chart|pie chart|graph) (of|from) (this|these numbers|the data)",
      "(filter|sort) (the table|the data|it) by (date|name|age|price)", "(freeze|hide|delete) the (first|second|top) (row|column)", "fill (this|the formula) down"], None, ("sheet",)),
    (["(run|do|calculate|make) (a|an) (t test|anova|regression|correlation|chi square test|descriptive statistics|frequency table|scatter plot|histogram|logistic regression)[ (with|of|on) (these|the two|my) (variables|groups)]",
      "(show|give|get) me (the |)(frequencies|descriptives|means|distribution|percentages) (for|of) (age|gender|sex|income|the score|both groups)", "(load|open|import) (my|the) (data|dataset|excel file|csv file)", "(recode|compute|create) a (new |)variable"], None, ("stats",)),
    (["(reply|answer|respond)[ to (this|the) (mail|email|message)] (and say|saying|that) (yes|no|i will come|i can't make it|thank you|that works for me|i need more time)", "(forward|send) this (mail|email|message) to (anna|thomas|my boss)",
      "(read|show me) (the latest|my new|the newest|unread) (mail|mails|emails|messages)", "(delete|archive) (this|the first|all the spam) (mail|mails|message)", "do i have (new|any|unread) (mails|messages|emails)"], None, ("mail", "webmail")),
    (["(write|send|text) (anna|sara|him|her|the group) (that|and say) (i'm late|i'm coming|i'll call later|dinner is ready|we meet at five)", "(send|write) a message to (ali|maria|peter)[ saying hello]"], None, ("chat",)),
    (["(buy|order|add) (this|the blue one|the cheapest one|two of these)[ to (the|my) (cart|basket)]", "(fill in|fill out|complete) (the|this) form[ with my name and address]", "(sort|filter) by (price|date|rating)", "(accept|reject|close) (the cookies|this popup|the banner)",
      "(what|how much) does (this|it|the first one) cost", "(find|show me) the (contact page|opening hours|price|phone number|download link)[ here]", "(select|choose|pick) (the second option|size medium|march|germany)", "(subscribe to|like) this (channel|video)",
      "(open|read) the article (about|on) (sports|the election|technology)", "log (in|out)[ here]", "(show|read) me the comments", "(next|previous|last|first) page", "(write|put|enter|type) (my name|my address|the date|my email) (in|into) the (first|second|last|name|top) (field|box|line)", "show (me |)(only |)(shoes|places|flats|cars|offers|hotels) (under fifty euros|for four people|with a garden|in my size|near the centre)"], None, ("page", "video")),
    (["(open|find|show me) (the newest|the last|yesterday's|the biggest|my latest) (file|document|download|photo|pdf)", "(move|copy) (this file|the pdf|all photos) to (documents|the desktop|the usb stick)", "(sort|group) (the files|them|it) by (date|size|name)",
      "(delete|zip|unzip|send) (this file|the first file|all the pdfs)", "(open|go to|go into) the folder (photos|taxes|thesis|2026)"], None, ("files",)),
    (["(what|who|how many|where) (is|are) (on|in) (the|this) (screen|picture|window|photo)", "(read|tell me) (what's|what is) (on the screen|written here|in this window)", "(fix|solve|get rid of) this (error|problem|message)", "why (doesn't|isn't) (this|it) (work|working)",
      "(where|how) (is|do i find|can i change|do i change) the (font|print|language|margin|zoom|export|sound|password) (button|setting|settings|option)", "(show|help) me how to (do this|insert a chart|change the language|make a pivot table|add references)",
      "how do i (make a table of contents|export this as pdf|merge cells|add a reference|remove the background)[ here]", "do the same (for|with) the (next|other|second) one", "(finish|continue) (this|what you were doing)", "(choose|click) (that one|the blue button|the big one|the icon in the corner)"], None, ()),
    (["(turn|switch) (on|off) (bluetooth|wifi|dark mode|night light|airplane mode|the hotspot|the microphone)", "(make|turn) the (screen|display) (brighter|darker)", "(connect|disconnect) (my|the) (headphones|speaker|printer|phone|mouse)", "(change|set) (my|the) (wallpaper|desktop background|language|keyboard layout|default browser)",
      "(check|install|look for) (for |)(updates|windows updates)", "(uninstall|remove) (a program|this app|spotify|the old version)", "how much (space|battery|memory) (do i have|is) (left|free)", "(what's|show me) my (ip address|wifi password|battery level)"], "settings", ()),
    (["(start|begin|play|open) (a new|another|one more) game[ (against|with|versus) (the computer|a bot|stockfish|a friend)]", "(resign|offer a draw|flip the board|give me a hint|rematch|take the move back|analyze the game|i give up|i resign)", "set the (level|difficulty) (to|of the bot to) (three|easy|hard|1500)"], None, ("chess",)),
]


def screen():
    phrases, special, kinds = pick(SCREEN)
    words = say(pick(phrases))
    where = (pick(["chrome", "msedge"]), pick(CHESS_TITLES)) if kinds == ("chess",) else window(*kinds) if kinds else window()
    if special == "settings":
        return words, ["open settings", f"screen {words}"], ANY()
    return words, [f"screen {words}"], where


# Open-ended goals: any verb with any thing, so the model learns the idea and not a list.
WHICH = ["the first", "the second", "the third", "the last", "the newest", "the oldest", "the cheapest", "the most expensive", "the best", "the biggest", "the blue", "the red", "the green", "the big", "the small", "the next", "the other", "the top", "this", "that",
         "one", "two", "all", "the same", "a different", "another", "my", "the most popular", "the longest", "the shortest", "every", "the middle", "the left", "the right"]
DO = {
    "page": (["book", "buy", "order", "reserve", "choose", "pick", "select", "compare", "read", "open", "add", "remove", "cancel", "confirm", "rate", "share", "report", "follow", "download", "print", "watch", "show me", "find", "send", "rent", "return", "track", "pay for", "check", "like", "hide", "put", "save", "change", "try", "answer", "skip"],
             ["room", "ticket", "seat", "flight", "hotel", "shirt", "size", "shoes", "review", "article", "comment", "order", "parcel", "bill", "offer", "photo", "picture", "recipe", "course", "lesson", "table", "address", "payment", "date", "appointment", "car", "book", "phone", "video", "post", "profile", "question", "option", "answer", "box", "plan", "job", "house", "headline", "episode", "ad"]),
    "mail": (["open", "read", "answer", "forward", "delete", "archive", "print", "mark", "find", "show me", "move", "reply to", "star", "flag", "report", "check"], ["mail", "email", "message", "attachment", "invitation", "newsletter", "draft", "conversation", "spam", "invoice", "mail from the bank", "email from my boss", "message from anna"]),
    "files": (["open", "copy", "move", "delete", "rename", "print", "zip", "share", "find", "show me", "sort", "preview", "play", "send"], ["file", "folder", "document", "photo", "video", "pdf", "download", "picture", "song", "spreadsheet", "backup", "scan"]),
    "text": (["insert", "delete", "move", "change", "format", "add", "remove", "number", "replace", "highlight", "indent", "resize", "copy", "colour", "accept", "reject"], ["table", "picture", "footnote", "heading", "paragraph", "sentence", "bullet point", "page break", "reference", "caption", "comment", "page", "margin", "list", "header", "footer", "link", "change", "column", "line"]),
    "sheet": (["insert", "delete", "colour", "hide", "sort", "filter", "sum up", "copy", "merge", "format", "lock", "multiply", "round", "count", "add", "highlight"], ["row", "column", "cell", "table", "chart", "sheet", "value", "price", "number", "total", "formula", "duplicate", "date", "name"]),
    "slides": (["delete", "duplicate", "move", "change", "add", "insert", "animate", "hide", "resize", "colour"], ["slide", "title", "picture", "text box", "background", "chart", "logo", "theme", "animation", "video", "arrow"]),
    "stats": (["run", "compute", "plot", "recode", "load", "export", "check", "compare", "describe", "drop", "label"], ["variable", "group", "model", "graph", "dataset", "test", "table", "outlier", "case", "output", "missing value", "mean", "column"]),
}
TAILS = ["", "", "", "", " please", " here", " for me", " on this page", " in the list", " if there is one", " with tomorrow's date", " for two people", " in black", " to the end", " from the top", " to the list", " before friday", " under fifty euros"]


def free_screen():
    kind = pick(list(DO))
    verbs, things = DO[kind]
    verb, thing, which = pick(verbs), pick(things), pick(WHICH)
    if which in ("two", "all", "every"):
        which = {"two": "two", "all": "all the", "every": "every"}[which]
        thing = thing if which == "every" else thing + ("es" if thing.endswith("x") else "s")
    goal = f"{verb} {which} {thing}{pick(TAILS)}"
    goal = goal.removesuffix(" please")
    words = goal if R.random() < 0.7 else say(pick(["i (want|need|would like) to {g}", "(help me|let's|try to) {g}", "is it possible to {g}", "the next step is to {g}", "we (need|have) to {g}"]), g=goal)
    return words, [f"screen {goal}"], (pick(["chrome", "msedge", "firefox"]), pick(["Booking.com", "Amazon", "Online shop", "Forum", "News", "Recipe for bread", "Airbnb", "Deutsche Bahn", "Bank", "University", "Library", "Facebook"])) if kind == "page" else window(kind)


def everyday():
    """Smaller families that a first round of training got wrong."""
    k = pick(["calendar", "find", "find", "folder", "cell", "carry", "twice", "downloads", "system", "system", "system", "org", "sport", "resume", "game", "yes", "cart", "box", "unread", "spell", "nearby", "shop"])
    if k == "calendar":
        w = say(pick(["(check|show me|open|look at) my (calendar|appointments|schedule)[ for (today|tomorrow|next week|friday)]", "what (is|do i have) (on my calendar|planned|scheduled) (today|tomorrow|this week|on monday)", "do i have (any |)(meetings|appointments) (today|tomorrow|next week)", "(add|put) (a meeting|an appointment|dinner with anna) (in|to|on) my calendar", "am i free (tomorrow|on friday)[ afternoon]"]))
        return w, ["web calendar.google.com", f"screen {w}"], ANY()
    if k == "find":
        x = pick(Open(["budget", "dose", "conclusion", "anna", "price", "method", "refund", "age", "vienna", "table two", "side effects", "his mother", "the war", "delivery", "password", "chapter three", "limitations", "2024", "warranty", "opening hours", "sample size", "ethics"], most=2))
        w = say(pick(["(find|look for|search for|search) the (word|term|phrase) {x}[ here| in this document| on this page]", "(where|does it|is there anything|is there something) (does it mention|about|say anything about) {x}[ here| on this page| in here]", "(find|search for|look for) {x} (on this page|in this document|in this text|in the document|on the page|in here)",
                      "(jump|go) to (the part about|the section on|where it says) {x}", "does (this page|this article|the text|it) (mention|say anything about|talk about) {x}"]), x=x)
        w = re.sub(r"^(where|does it|is there anything|is there something) (does it mention|about|say anything about)", lambda m: {"where": "where does it mention", "does it": "does it say anything about"}.get(m[1], m[1] + " about"), w)
        return w, ["press ctrl+f", f"type {x}"], window("text", "page", "pdf")
    if k == "folder":
        x = pick(Open(["taxes 2026", "photos", "work", "old files", "exam", "projects", "invoices", "summer", "receipts", "backup", "anna", "german course", "thesis data"], most=2))
        return say(pick(["(make|create|add|open) a (new |)folder (called|named|with the name) {x}", "new folder {x}", "i need a folder for {x}", "put a (new |)folder (called|named) {x} here"]), x=x), ["press ctrl+shift+n", f"type {x}", "press enter"], window("files")
    if k == "cell":
        x = pick(Open(["rent", "food", "total", "january", "1500", "name", "average", "42", "age", "3.5", "yes", "control group", "anna", "electricity"], most=2))
        return say(pick(["(write|put|enter|type|insert) {x} (in|into) (this|the|that) (cell|field|box)", "(this|the) cell (should say|is) {x}", "(enter|type) {x}", "{x} (goes|should go) in here"]), x=x), [f"type {x}"], window("sheet")
    if k == "carry":
        a = pick(["word", "excel", "notepad", "outlook", "powerpoint", "telegram"])
        return say(pick(["copy (this|that|it|the text|the selection) (and|then) (put|paste|insert) (it|that) (in|into) {a}", "(take|bring|move|carry) (this|the selection|this text) (over |)(to|into) {a}", "copy (this|it) (over |)(to|into) {a}", "paste this (in|into) {a}"]), a=a), ["press ctrl+c", f"switch {a}", "press ctrl+v"], window("page", "pdf", "text")
    if k == "twice":
        key_, words = pick([("enter", "enter"), ("esc", "escape"), ("tab", "tab"), ("down", "the down arrow"), ("up", "the up key"), ("right", "right"), ("backspace", "backspace"), ("space", "the space bar"), ("left", "left arrow"), ("pagedown", "page down")])
        n, how = pick([(1, "")] * 3 + [(2, " twice"), (2, " two times"), (3, " three times")])
        return say(pick(["(press|hit|push|tap) {k}{n}", "please (press|hit) {k}{n}"]), k=words, n=how), [f"press {key_}"] * n, ANY()
    if k == "downloads":
        x = pick(["downloads", "documents", "pictures", "music", "videos", "desktop folder", "usb stick", "thesis folder"])
        w = say(pick(["(open|show me|go to|take me to) (my|the) {x}", "where are my {x}", "i need (my|the) {x}"]), x=x)
        return w, ["open file explorer", f"screen open {x}"], ANY()
    if k == "system":
        w = say(pick(["(turn|make|set|put) (the |my |)(brightness|screen brightness) (up|down|lower|higher|to fifty percent)", "the screen is too (dark|bright)", "(connect|pair) (to |)(my|the) (headphones|earbuds|speaker|keyboard|new mouse|printer)", "(connect|switch) to (the wifi|another network|the hotspot|my home network)",
                      "(uninstall|remove|delete) (that|this|the) (program|app|game|software)", "(is there|check for|install) (an update|updates|the latest update)", "(turn|switch) (on|off|enable) (dark mode|bluetooth|wifi|airplane mode|night light|do not disturb|battery saver)", "how (is|full is|much is left of) (the|my) battery",
                      "how much (space|storage|memory) is (left|free)", "(change|set) (the|my) (time zone|display language|mouse speed|screen resolution|volume of the microphone|default browser|wallpaper|password)", "(add|set up) (a new|the) (printer|user|vpn|screen)", "why is my (computer|laptop) so slow", "my (sound|microphone|camera) (doesn't|does not) work"]))
        return w, ["open settings", f"screen {w}"], ANY()
    if k == "org":
        x = pick(["the university of graz", "the city of munich", "my health insurance", "the medical university of vienna", "the embassy of iran", "the red cross", "the tax office", "the german railway", "the european union", "a car rental", "the national library", "the ministry of health", "lego", "bosch", "the local newspaper"])
        return say(pick(["(take me to|open|go to|show me|find) the (website|homepage|page|site) of {x}", "(find|open|go to) {x}('s website| online| website)"]), x=x), [f"search google: {x}"], ANY()
    if k == "sport":
        w = say(pick(["who won (the game|the match|the election|the oscar|the race|the world cup)[ yesterday| last night| this year| today]", "what's the score (of|in) (the game|the final|bayern against dortmund)", "when is (easter|the next holiday|the next bus|the concert|the match|the next full moon)", "how is (the traffic|the stock market|bitcoin doing|the dollar)[ today| right now]",
                      "what's (new|happening|going on) in (vienna|the world|iran|sports)[ today]", "how much (is|does) (a flight to rome|a new iphone|a tesla|a ticket for the opera)(| cost)", "(is|are) (the pharmacy|the shops|the museum) open (today|now|on sunday)"]))
        return w, [f"search google: {w}"], ANY()
    if k == "resume":
        w = say(pick(["(continue|keep|resume|go on) watching (my show|the series|where i left off|that film)", "(play|start|put on) (the next episode|season two|the trailer|this film|my list)", "(turn|switch) (on|off) (the subtitles|autoplay)", "(change|set) the (language|subtitles|speed|quality) to (english|german|1.5|hd)", "skip (the intro|the ad|ahead ten seconds|this part)"]))
        return w, [f"screen {w}"], (pick(["chrome", "msedge"]), pick(["Netflix", "YouTube", "Disney+", "Prime Video", "Guitar lesson 1 - YouTube"]))
    if k == "game":
        w = say(pick(["(i give up|i resign|i lost resign|give up)", "(start|begin|open|set up) (a new|another|the next) game[ (against|with|versus) (the computer|the bot|a stronger bot|stockfish)]", "(play|a game) against (the computer|a bot|the machine)", "(accept|decline|offer) (the |a )draw", "(flip|turn) the board", "take back my last move", "show me (a hint|the analysis|my mistakes)", "(another|one more) (round|game)"]))
        return w, [f"screen {w}"], (pick(["chrome", "msedge"]), pick(CHESS_TITLES))
    if k == "yes":
        w = say(pick(["(say|answer|tick|choose|click) (yes|no) (here|to that|on that|to the question)", "(close|get rid of|dismiss) (this|that|the) (popup|window in the middle|message|ad|banner|warning)", "(agree|disagree) to the terms", "(accept|refuse) (all |the |)cookies"]))
        return w, [f"screen {w}"], window("page")
    if k == "cart":
        w = say(pick(["(put|throw|add) (it|this|that|two of them|both) (in|into|to) (the|my) (basket|cart|shopping bag|wish list)", "(take|remove) (it|this) (out of|from) (the|my) (basket|cart)", "(go|proceed) to (the checkout|payment|my basket)", "(pay|check out) with (paypal|my card)", "i'll take (this one|the second one|both)"]))
        return w, [f"screen {w}"], (pick(["chrome", "firefox"]), pick(["Amazon", "Shopping cart", "Ikea", "Zalando", "Online shop"]))
    if k == "box":
        x = pick(["i agree", "remember me", "stay signed in", "newsletter", "same address", "i am not a robot", "express delivery", "male", "yes", "terms and conditions", "option b"])
        return say(pick(["(tick|check|mark|activate) (the box |the checkbox |)(that says |for |)(){x}", "(tick|check) {x}", "(set|put) a tick (at|next to|in) {x}"]), x=x).replace("()", ""), [f"click {x}"], window("page")
    if k == "unread":
        w = say(pick(["(are there|do i have|is there) (any |)(new|unread|important) (messages|mails|emails|mail)", "(read|open|show) (me |)(the latest|my unread|the new) (mail|message|messages|emails)", "(did|has) (anna|my boss|the bank|professor weber) (write|written|reply|answered)[ me]", "(what|who) (is this mail about|wrote to me)", "(write|start|compose) a new (mail|email|message)"]))
        return w, [f"screen {w}"], window("mail", "webmail")
    if k == "spell":
        a, b = pick([("we", "i"), ("he", "she"), ("2025", "2026"), ("patient", "participant"), ("colour", "color"), ("mister smith", "doctor smith"), ("very", "extremely"), ("old", "new")])
        return say(pick(["(replace|change|swap) (every|all|each|the word) {a} (with|to|by|for) {b}[ everywhere| in the whole document]"]), a=a, b=b), ["press ctrl+h", f"screen replace {a} with {b}"], window("text", "sheet")
    if k == "nearby":
        x = pick(["restaurants", "a nice cafe", "a gym", "an atm", "a doctor", "parking", "a vegan restaurant", "a barber", "bus stops", "a playground", "a bookshop", "a car wash", "hotels", "a supermarket that is open"])
        return say(pick(["(find|show me|search for|look for|where is) {x} (nearby|near me|around here|close by|in the area)", "is there {x} (nearby|around here|close to me)", "i'm looking for {x} (nearby|near me)"]), x=x), [f"search maps: {x}"], ANY()
    x = pick(["a new laptop bag", "running shoes", "a birthday present", "a coffee grinder", "a winter jacket", "a desk lamp", "cat food", "a phone charger", "textbooks", "a backpack", "headphones", "a used bike"])
    return say(pick(["i (want|need|would like|have) to (buy|order|get) {x}", "(where can i|help me) (buy|find|get) {x}", "i'm (shopping|looking) for {x}", "(compare|check) (the |)prices (for|of) {x}"]), x=x), [f"search google: {x}"], ANY()


WHO = ["he", "she", "they", "we", "my mother", "my friend", "the doctor", "anna", "the teacher", "my neighbour", "someone", "nobody", "our boss", "the baby", "his brother"]
DID = ["called", "came home", "forgot", "laughed", "left early", "moved to linz", "bought a house", "is getting married", "didn't like it", "was right", "had a headache", "never answers", "wants to sell the car", "told me everything", "will bring the cake", "missed the bus", "is on holiday",
       "cooked for us", "got the job", "slept badly", "paid for it", "hates waiting", "was born in may", "broke the glass", "is waiting outside", "said yes", "can't come"]
WHEN = ["", "", " yesterday", " last night", " this morning", " again", " on monday", " i think", " you know", " after all", " as always", " by the way", " two weeks ago", " apparently", " right", " anyway"]


def talk():
    """Talk between people: open-ended too."""
    k = R.random()
    if k < 0.45:
        w = f"{pick(['', '', 'and ', 'but ', 'well ', 'yeah ', 'no ', 'because ', 'i heard ', 'i think ', 'so '])}{pick(WHO)} {pick(DID)}{pick(WHEN)}"
    elif k < 0.65:
        w = say(pick(["(did|didn't) {w} (tell you|say anything|call you|come over)[ yesterday| today]", "(are|were) you (hungry|tired|at home|busy|serious|listening to him|cold)[ yesterday| now]", "(have|haven't) you (eaten|slept|seen my glasses|talked to her|finished)[ yet| already]", "(where|when|why) did {w} (go|leave|do that|say that)", "how was (your day|the party|work|the trip|school)"]), w=pick(WHO[:10]))
    elif k < 0.85:
        w = say(pick(["(mm|mhm|hm|aha|oh) (yeah|yes|no|okay|right)[ (that's what i thought|i see|exactly|makes sense|i remember)]", "(that's|this is) (true|nice|crazy|what i said|not my problem|so sweet|fine by me)", "(no|yes) (thank you|not now|of course|never|in a minute|i'm coming)", "(careful|quiet|look|listen) (the baby is asleep|it's slippery|there he is|to your father)",
                          "i'll (be right back|call you later|tell him|pay for this|be there in ten minutes)", "(one|just a) (second|moment|minute) (i'm on the phone|someone's here|please i'm coming|honey)", "(come|sit|eat|go) (here|down|your soup|to bed)[ (sweetheart|kids|now please)]"]))
    else:
        w = say(pick(["(the|this) (soup|coffee|wine|pizza|bread) (is|was) (cold|great|too salty|burnt)", "(it|the train|the lift) (is|was) (late|full|broken) (again|as usual|today)", "(happy birthday|good luck|get well soon|congratulations|sleep well|safe travels)[ (anna|my dear|to you both)]", "(we|i) (need|forgot) (milk|new tyres|to water the plants|bread|the umbrella)[ again]",
                      "(dinner|lunch|breakfast|the food) is (ready|on the table|getting cold)", "(what|such) a (day|mess|surprise|pity|beautiful dog)"]))
    return " ".join(w.split()), ["ignore"], ANY()


MESSAGE = ["i will be late", "i'm on my way", "the meeting is cancelled", "thank you for yesterday", "i am ill today", "we need to talk", "the report is ready", "happy birthday", "i can't come tomorrow", "please call me back", "dinner is at seven"]


def project():
    """Open something and carry on there: the everyday two-part requests."""
    k = R.random()
    p, m = pick(PEOPLE), pick(MESSAGE)
    if k < 0.3:
        app_, w = pick([("outlook", ["(write|send) (an email|a mail|a message|an e-mail) to {p}[ (saying|that|and say) {m}]", "(mail|email) {p}[ that {m}]", "(open|start) outlook and (write|send) {p} (a mail|an email)[ (saying|that) {m}]", "i (need|have|want) to (mail|email) {p}", "(write|compose|send) (a new |an |a )(mail|email)", "(new|another) (mail|email)"]),
                        ("whatsapp", ["(send|write) {p} a whatsapp[ (saying|that) {m}]", "(open|start) whatsapp and (write|tell) {p}[ that {m}]", "tell {p} on whatsapp that {m}", "whatsapp {p} that {m}"]),
                        ("telegram", ["(send|write) {p} (a message |)on telegram[ (saying|that) {m}]", "tell {p} on telegram that {m}", "(open|start) telegram and (write|tell) {p}[ that {m}]"]),
                        ("teams", ["(call|message|write) {p} on teams", "(open|start) teams and (call|message) {p}"]), ("slack", ["(message|write) {p} on slack[ that {m}]"])])
        words = say(pick(w), p=p, m=m)
        goal = re.sub(r"^(open|start) \w+ and ", "", words)
        return words, [f"open {app_}", f"screen {goal}"], ANY()
    if k < 0.75:
        app_, tasks = pick([
            ("word", ["(write|draft|type|compose) (a letter to {p}|an application|a cover letter|a short story|an invitation|a complaint|my cv|an essay about bees|a summary of my day|a poem|a contract)"]),
            ("excel", ["(make|create|start|set up) (a budget|a table of my expenses|a list of patients|a timetable|a shopping list with prices|a table with names and ages|a chart of my weight)"]),
            ("powerpoint", ["(make|create|prepare) (a presentation about sleep|slides for my talk|a title slide|a presentation with three slides)"]),
            ("calculator", ["(calculate|work out|compute) (17 times 23|15 percent of 80|the square root of 2|1250 divided by 12|45 plus 78)"]), ("paint", ["(draw|paint) (a house|a red circle|a tree)"]),
            ("spss", ["(import|load) (my excel file|the data)", "(run|do) (a t test|a regression|an anova)"]), ("spotify", ["play (my playlist|some jazz|my favourite songs|discover weekly)"]),
            ("endnote", ["(add|import) (a reference|the new papers|this citation)"]), ("settings", ["(turn on|activate|switch on) (dark mode|bluetooth|the hotspot|night light)", "(change|set) the (language|resolution|time zone)"]),
            ("file explorer", ["(go to|show|find) (my photos|the downloads|the usb stick|my thesis)"]), ("zoom", ["(join|start) (a|the|my) meeting"]), ("outlook", ["(show|check) my (calendar|appointments)[ for (today|tomorrow)]", "check for new mail"])])
        goal = say(pick(tasks), p=p)
        joint = pick([" and ", " and then ", " then ", ", ", " to ", " and please "])
        words = say(pick(["(open|start|launch|go to|use) {a}", "open up {a}"]), a=app_) + joint + goal if R.random() < 0.65 else say(pick(["{g} in {a}", "{g} with {a}", "use {a} to {g}", "i want to {g} in {a}"]), g=goal, a=app_)
        return words, [f"open {app_}", f"screen {goal}"], ANY()
    said = pick(["youtube", "gmail", "amazon", "netflix", "chess.com", "lichess", "google maps", "facebook", "booking.com", "google calendar", "linkedin", "google drive", "reddit", "ebay", "instagram", "duolingo"])
    goal = say(pick({"youtube": ["(open|play) my (watch later list|subscriptions|history)", "play the first video"], "gmail": ["(check|read) (my mail|the new messages|if anna wrote)", "write to {p}"], "amazon": ["(check|show) my orders", "(buy|order) (coffee|batteries|a phone case)"],
                     "netflix": ["(play|continue) (the crown|my series|something funny)"], "chess.com": ["(start|play) a (new |)game[ (against|with) (the computer|a bot)]", "(solve|do) (some|a) puzzles"], "lichess": ["(start|play) a game (against|with) (the computer|stockfish)"],
                     "google maps": ["show the traffic"], "facebook": ["(check|read) my messages"], "booking.com": ["find a (hotel|room) in (rome|prague|hamburg)"], "google calendar": ["(add|create) an appointment (tomorrow at nine|on friday)", "show me next week"],
                     "linkedin": ["(look for|find) jobs", "check my messages"], "google drive": ["(open|find) my thesis"], "reddit": ["open the top post"], "ebay": ["check my bids"], "instagram": ["(check|answer) my messages"], "duolingo": ["(start|do) (a|the next) lesson"]}[said]), p=p)
    return say(pick(["(go to|open|visit|go on) {s}", "take me to {s}"]), s=said) + pick([" and ", " and then ", " then ", ", "]) + goal, [f"web {SITES[said]}", f"screen {goal}"], ANY()


QUESTIONS = """what is the capital of {c}~who invented the {i}~how (tall|old|big|far) is (the eiffel tower|the moon|mount everest|the sun)~why is the (sky blue|sea salty|grass green)~how many {u} are in a {v}~what does {w} mean~
who (was|is) (napoleon|marie antoinette|the president of france|hafez|the author of hamlet)~when (did the titanic sink|was world war one|did the berlin wall fall|was mozart born)~what is ({n} times {m}|{n} plus {m}|{n} percent of {m})~
how do (planes fly|magnets work|you say thank you in german|birds sleep)~what's the (difference between a virus and a bacterium|formula for water|boiling point of alcohol|plural of ox)~(explain|tell me about) (photosynthesis|relativity|inflation|p values|the immune system)~
tell me (a story|a fun fact|something interesting|something funny|a riddle)~which (ocean is the largest|planet is the hottest|animal is the fastest)~(give me|suggest) (an idea for dinner|a name for a cat|some advice|three book tips)~
what should i (cook|wear|read) (today|tonight|next)~is a (tomato a fruit|whale a fish)~how do you spell (necessary|rhythm|diarrhoea)~what is the normal (blood pressure|heart rate|body temperature)~what are the side effects of (ibuprofen|aspirin|metformin)~
can you help me (decide|think of a title)~who are you~what can you do~how are you~do you like (music|chess)~what is the meaning of life""".replace("\n", "").split("~")


def ask():
    q = say(pick(QUESTIONS), c=pick(["france", "japan", "brazil", "canada", "iran", "austria", "egypt"]), i=pick(["telephone", "light bulb", "wheel", "internet"]), u=pick(["grams", "seconds", "metres", "days"]),
            v=pick(["pound", "week", "mile", "leap year"]), w=pick(["ubiquitous", "empathy", "idiopathic", "schadenfreude", "placebo"]), n=R.randint(2, 99), m=R.randint(2, 99))
    return q, [f"ask {q}"], ANY()


CHAT = """i (told|asked) (him|her|them) (yesterday|already|about it|to wait)~(yes|yeah|no|okay|right|sure) (i know|that's true|exactly|of course|i think so|not really|maybe later)~(he|she) said (it was fine|he would call|no|they are coming)~(we|they) (went|were|had dinner) (there|at home|together) (last week|yesterday|on sunday)~
(mom|dad|honey|anna|hey sara) (where are you|can you come here|dinner is ready|did you see my keys|i'm home|the phone is ringing)~(what|where|when) (did you|are you|were you) (say|doing|going|eating)[ tonight]~it was (so|really|very) (funny|nice|cold|boring) (yesterday|there|last night)~(i'm|i am) (on the phone|coming|tired|hungry|almost done|not sure)[ right now]~
(hello|hi) (who is this|how are you doing|yes speaking|this is reza|can you hear me)~(the kids|my parents|the neighbours) are (sleeping|coming over|so loud|at school)~(and|so) then (he|she|we) (just left|started laughing|said nothing|missed the train)~(oh|ah) (i see|really|come on|that's great|no way)~
(let's|we should) (eat|go outside|talk later|meet on friday|go home)[ soon]~(thanks|thank you) (for coming|for the coffee|honey|so much for your help yesterday)~(pass|give) me the (salt|remote|water)[ please]~(do|don't) you (think so|remember him|want some tea|like it)~(good|nice) (idea|job|to see you|evening everyone)~
(the train|the doctor|the exam|the meeting) (was late|is tomorrow|went well|was cancelled)~i (love|hate|miss) (this song|mondays|summer|that place)~(wait|hold on) (a second|let me think|someone is at the door|i have a call)~(is it|was it) (expensive|far|good|yours)~you know what i mean~(hmm|uh|um|well) (i don't know|let me think|never mind|whatever)~
(she's|he's) (a doctor|from italy|my cousin|always late)~i (bought|sold|lost|found) (it|my keys|a new car) (last month|in graz|on sale)~(stop it|leave it|careful it's hot|sit down)~as i was saying (the results|the patient|the weather) (was|were) (good|fine|terrible)~(according to|in) the (news|paper|book) (it|they) (will rain|won the election|died)""".replace("\n", "").split("~")


def chat():
    return say(pick(CHAT)), ["ignore"], window("video", "none", "page", "text", "media") if R.random() < 0.5 else ("", "")


# ---------------------------------------------------------------- German and Persian
DE_APPS = {"Word": "word", "Excel": "excel", "den Rechner": "calculator", "Chrome": "chrome", "den Browser": "chrome", "Outlook": "outlook", "die Einstellungen": "settings", "den Editor": "notepad", "Spotify": "spotify", "den Explorer": "file explorer",
           "PowerPoint": "powerpoint", "Teams": "teams", "Firefox": "firefox", "SPSS": "spss", "Stata": "stata", "EndNote": "endnote", "Telegram": "telegram", "die Kamera": "camera", "Notepad": "notepad"}
DE_THINGS = ["Rezept für Apfelstrudel", "Wohnungen in Graz", "Zugverbindung nach Linz", "gebrauchte Autos", "Jobs in Wien", "Öffnungszeiten der Apotheke", "Symptome einer Grippe", "günstige Hotels in Salzburg", "deutsche Grammatik", "Kinofilme",
             "Laptop im Angebot", "Übungen gegen Rückenschmerzen", "Geschichte Österreichs", "Geschenkideen", "Flüge nach Teheran", "Fahrradwege"]
DE_THINGS = Open(DE_THINGS, most=3)
DE = [
    lambda: (lambda a: (say(pick(["(öffne|starte|mach) [bitte ]{x}[ auf]", "(kannst du|könntest du) [bitte ]{x} (öffnen|starten|aufmachen)", "ich (brauche|möchte) {x}", "{x} (öffnen|starten|bitte)"]), x=a), [f"open {DE_APPS[a]}"], ANY()))(pick(list(DE_APPS))),
    lambda: (lambda a: (say(pick(["(geh|geh mal|gehe) (auf|zu) {x}", "öffne [die Seite |die Website ]{x}", "(zeig|zeige) mir {x}", "ich (will|möchte) (auf|zu) {x}", "bring mich zu {x}"]), x=a), [f"web {SITES[a]}"], ANY()))(pick(["youtube", "gmail", "wikipedia", "google maps", "amazon", "facebook", "netflix", "chess.com", "willhaben", "der standard", "google drive", "linkedin"])),
    lambda: (lambda a: (say(pick(["(suche|such|such mal|google|googel) [nach |im Internet nach ]{x}", "ich suche {x}", "finde {x}", "(zeig|such) mir {x}", "(schau|schau mal) nach {x}"]), x=a), [f"search google: {a}"], ANY()))(pick(DE_THINGS)),
    lambda: (lambda a: (say(pick(["(spiel|spiele) {x}[ auf YouTube| ab]", "ich (will|möchte) {x} (hören|sehen)", "(such|suche) [nach ]{x} auf YouTube", "mach {x} an"]), x=a), [f"search youtube: {a}"], ANY()))(pick(["klassische Musik", "Mozart", "die Nachrichten", "Falco", "Entspannungsmusik", "ein Hörbuch", "Jazz", "Deutschkurs B1", "Schach Tutorial"])),
    lambda: (say(pick(["wie wird das Wetter (morgen|heute|am Wochenende)", "(regnet|schneit) es (morgen|heute)", "wie ist das Wetter heute"])), ["search google: wetter"], ANY()),
    lambda: pick([("volume up", ["(mach|dreh) (es |die Musik |)lauter", "lauter[ bitte]", "ich höre nichts", "das ist zu leise"]), ("volume down", ["(mach|dreh) (es |die Musik |)leiser", "leiser[ bitte]", "das ist zu laut", "nicht so laut"]), ("volume mute", ["Ton aus", "stumm[ schalten]", "schalte den Ton aus"]),
                  ("scroll down", ["(scroll|scrolle) [bitte |mal ](nach unten|runter)", "(weiter |)(nach unten|runter)"]), ("scroll up", ["(scroll|scrolle) [bitte |mal ](nach oben|hoch|rauf)", "(nach oben|hoch)"]), ("press ctrl+c", ["kopiere das", "kopieren", "kopier mir das"]),
                  ("press ctrl+v", ["(füge es ein|einfügen)", "füg das hier ein"]), ("press ctrl+z", ["(mach das |)rückgängig[ machen]", "das war falsch zurück", "einen Schritt zurück"]), ("press ctrl+s", ["speichern[ bitte]", "speicher das[ ab]", "speichere (das|die Datei|das Dokument)"]),
                  ("press ctrl+b", ["mach (den Text|es|den Titel) fett", "fett[ bitte]"]), ("press ctrl+i", ["(mach das|den Text|) kursiv"]), ("press ctrl+u", ["unterstreiche das", "unterstreichen"]), ("press ctrl+t", ["neuer Tab", "öffne einen neuen Tab"]), ("press ctrl+w", ["schließ[e] (den|diesen) Tab", "Tab schließen"]),
                  ("press alt+f4", ["schließ[e] (das|dieses|das) (Fenster|Programm)", "Fenster schließen"]), ("press ctrl+p", ["drucke das[ aus]", "drucken", "druck mir das aus"]), ("press alt+left", ["(geh |)zurück", "eine Seite zurück"]), ("press win+d", ["zeig mir den Desktop", "alles minimieren"]),
                  ("press enter", ["drück[e] Enter", "neue Zeile", "Enter"]), ("press playpause", ["(Pause|pausieren|stopp die Musik)", "(spiel weiter|weiter abspielen)"]), ("press nexttrack", ["nächstes Lied", "nächster Song"]), ("time", ["wie spät ist es", "wie viel Uhr ist es"]), ("date", ["welcher Tag ist heute", "welches Datum haben wir"]),
                  ("dictate", ["(starte|beginne) [das ]Diktat", "ich (will|möchte) diktieren", "schreib auf was ich sage"]), ("numbers", ["(zeig|zeige) [mir ](die |)(Nummern|Zahlen)"]), ("chess choose", ["(mach|spiel) (einen|den nächsten) Zug", "du bist dran"]), ("press win+up", ["(maximieren|Fenster maximieren|mach das Fenster groß)"]),
                  ("minimize", ["(minimieren|Fenster minimieren)"]), ("selection translate german", ["übersetz[e] das (ins Deutsche|auf Deutsch)"]), ("selection translate english", ["übersetz[e] das (ins Englische|auf Englisch)"]), ("selection translate persian", ["übersetz[e] das (ins Persische|auf Persisch)"]),
                  ("selection explain", ["(erklär|erkläre) mir das", "was (bedeutet|heißt) das", "das verstehe ich nicht"]), ("selection summarize", ["fass[e] das zusammen", "(eine |)Zusammenfassung bitte"]), ("selection correct", ["(korrigiere|korrigier) (das|den Text|meine Fehler)"]), ("sleep", ["hör auf zuzuhören", "nicht mehr zuhören"]), ("quit", ["(beende dich|Freefall beenden)", "Tschüss Freefall"]),
                  ("ignore", ["(ja|nein|na ja) (genau|das weiß ich nicht|ich komme gleich|das war gestern)", "(er|sie) hat (gesagt|gemeint) (dass er kommt|es ist egal)", "Schatz (wo bist du|das Essen ist fertig)", "ich (bin|war) (gestern|heute) (beim Arzt|in der Stadt|müde)", "wir (treffen uns|sehen uns) (morgen|am Freitag)"])]),
    lambda: (lambda n, s: (say(pick(["(stell|stelle) [bitte ]einen (Timer|Wecker) (auf|für) {n}", "Timer {n}", "(weck|erinner|erinnere) mich in {n}"]), n=n), [f"timer {n}"], ANY()))(*pick([("zehn Minuten", 0), ("acht Minuten", 0), ("fünfundzwanzig Minuten", 0), ("einer Viertelstunde", 0), ("40 Minuten", 0), ("fünf Minuten", 300), ("zwanzig Minuten", 1200), ("einer Stunde", 3600), ("30 Sekunden", 30), ("15 Minuten", 900), ("einer halben Stunde", 1800), ("drei Minuten", 180), ("zwei Stunden", 7200), ("45 Minuten", 2700)])),
    lambda: (lambda a, g: (f"{pick(['öffne', 'starte'])} {a[0]} und {g}", [f"open {a[1]}", f"screen {g}"], ANY()))(*pick([(("Word", "word"), "schreib eine Bewerbung"), (("Word", "word"), "schreibe einen Brief an die Bank"), (("Excel", "excel"), "mach eine Tabelle mit meinen Ausgaben"), (("Outlook", "outlook"), "schreib eine Mail an Thomas"), (("den Rechner", "calculator"), "rechne 12 mal 14"),
                                                                                                                     (("Outlook", "outlook"), "zeig mir meine Termine"), (("PowerPoint", "powerpoint"), "mach eine Präsentation")])),
]
FA_APPS = {"کروم": "chrome", "مرورگر": "chrome", "ورد": "word", "اکسل": "excel", "ماشین حساب": "calculator", "تلگرام": "telegram", "پاورپوینت": "powerpoint", "نوت پد": "notepad", "تنظیمات": "settings", "واتساپ": "whatsapp", "فایرفاکس": "firefox", "اوتلوک": "outlook", "فایل ها": "file explorer", "اسپاتیفای": "spotify", "اس پی اس اس": "spss"}
FA_SITES = {"یوتیوب": "youtube.com", "جیمیل": "gmail.com", "گوگل": "google.com", "اینستاگرام": "instagram.com", "ویکی پدیا": "wikipedia.org", "گوگل مپ": "maps.google.com", "آمازون": "amazon.com", "چس دات کام": "chess.com", "دیجی کالا": "digikala.com", "آپارات": "aparat.com", "پابمد": "pubmed.gov", "گوگل اسکالر": "scholar.google.com"}
FA_THINGS = ["بلیط هواپیما به استانبول", "طرز تهیه قورمه سبزی", "قیمت دلار", "بهترین گوشی", "آموزش زبان آلمانی", "علائم آنفولانزا", "تاریخ ایران", "هتل در وین", "آهنگ جدید", "اخبار امروز", "معنی این کلمه", "فیلم های جدید", "خانه اجاره ای در گراتس"]
FA_THINGS = Open(FA_THINGS, words=PERSIAN, most=3)
FA = [
    lambda: (lambda a: (say(pick(["{x} (رو|را|) باز کن", "(لطفا |)باز کن {x}[ رو]", "{x} (رو |)(اجرا کن|بیار|می خوام)", "برام {x} رو باز کن", "میشه {x} رو باز کنی"]), x=a), [f"open {FA_APPS[a]}"], ANY()))(pick(list(FA_APPS))),
    lambda: (lambda a: (say(pick(["برو (به|تو|توی) {x}", "{x} رو (باز کن|بیار|نشون بده)", "می خوام برم (تو|به) {x}", "سایت {x} رو باز کن"]), x=a), [f"web {FA_SITES[a]}"], ANY()))(pick(list(FA_SITES))),
    lambda: (lambda a: (say(pick(["{x} رو (سرچ کن|جستجو کن|پیدا کن|گوگل کن)", "دنبال {x} بگرد", "(سرچ کن|جستجو کن|بگرد دنبال) {x}", "برام {x} رو پیدا کن"]), x=a), [f"search google: {a}"], ANY()))(pick(FA_THINGS)),
    lambda: (lambda a: (say(pick(["{x} (بذار|پخش کن|بزار)", "می خوام {x} (گوش کنم|ببینم)", "تو یوتیوب {x} (رو پیدا کن|بذار|سرچ کن)", "یه {x} بذار"]), x=a), [f"search youtube: {a}"], ANY()))(pick(["آهنگ شجریان", "موسیقی آرام", "آهنگ شاد", "آموزش شطرنج", "اخبار", "آهنگ گوگوش", "مستند حیوانات", "کارتون"])),
    lambda: (say(pick(["هوا (فردا|امروز) چطوره", "فردا (بارون|برف) میاد", "وضعیت آب و هوا"])), ["search google: آب و هوا"], ANY()),
    lambda: pick([("volume up", ["(صدا رو |)(زیاد|بلند|بلندتر) کن", "صدا کمه", "نمی شنوم"]), ("volume down", ["(صدا رو |)(کم|کمتر|آروم تر) کن", "خیلی بلنده", "صداشو کم کن"]), ("volume mute", ["(صدا رو |)(قطع|بی صدا) کن"]), ("scroll down", ["(برو|بیا) (پایین تر|پایین)", "پایین تر"]), ("scroll up", ["(برو|بیا) (بالا|بالاتر)"]),
                  ("press ctrl+c", ["(این رو |اینو |)کپی کن"]), ("press ctrl+v", ["(پیست کن|بچسبون|اینجا بذارش)"]), ("press ctrl+z", ["(برگردون|یه مرحله برگرد|اشتباه شد برگردون)"]), ("press ctrl+s", ["(ذخیره کن|سیو کن|اینو ذخیره کن)"]), ("press ctrl+b", ["(این رو |اینو |)(بولد|پررنگ) کن"]), ("press ctrl+t", ["یه تب جدید[ باز کن]"]), ("press ctrl+w", ["(این |)تب رو ببند"]),
                  ("press alt+f4", ["(پنجره|برنامه) رو ببند", "اینو ببند"]), ("press ctrl+p", ["(پرینت بگیر|چاپ کن|اینو پرینت کن)"]), ("press alt+left", ["(برگرد|برگرد عقب|صفحه قبل)"]), ("press enter", ["(اینتر بزن|خط بعد|برو خط بعد)"]), ("press playpause", ["(پخش کن|نگه دار|متوقفش کن|ادامه بده)"]), ("press nexttrack", ["آهنگ بعدی"]), ("time", ["ساعت (چنده|چند است)"]), ("date", ["امروز (چندمه|چه روزیه)"]),
                  ("dictate", ["(دیکته رو شروع کن|هرچی میگم بنویس)"]), ("numbers", ["شماره ها رو نشون بده"]), ("chess choose", ["(یه حرکت بکن|نوبت توئه|تو بازی کن)"]), ("selection translate persian", ["(اینو |این متن رو |)(به فارسی ترجمه کن|ترجمه کن به فارسی)"]), ("selection translate english", ["(اینو |این متن رو |)به انگلیسی ترجمه کن"]), ("selection translate german", ["(اینو |این متن رو |)به آلمانی ترجمه کن"]),
                  ("selection explain", ["(اینو توضیح بده|این یعنی چی|معنی این چیه)"]), ("selection summarize", ["(اینو |)خلاصه کن", "خلاصه ش رو بگو"]), ("sleep", ["(گوش نده|دیگه گوش نکن)"]), ("quit", ["(برنامه فریفال رو ببند|خداحافظ فریفال)"]), ("press win+d", ["دسکتاپ رو نشون بده"]),
                  ("ignore", ["(آره|نه|خب) (می دونم|بهش گفتم|درسته|بعدا میام)", "(مامان|عزیزم) (کجایی|شام حاضره|دارم میام)", "(دیروز|امروز) (رفتم دکتر|خیلی خسته بودم|با علی حرف زدم)", "بهش گفتم (نیاد|فردا بیاد)"])]),
    lambda: (lambda n, s, w: (say(pick([f"(یه |)تایمر {n} (بذار|تنظیم کن)", f"{n} دیگه (خبرم کن|صدام کن)"])), [f"timer {n}"], ANY()) if R.random() < .5 else (f"{n} دیگه یادم بنداز {w}", [f"timer {n}: {w}"], ANY()))(
        *pick([("هشت دقیقه", 0), ("چهل دقیقه", 0), ("یه ربع", 0), ("پنج دقیقه", 300), ("ده دقیقه", 600), ("یک ساعت", 3600), ("نیم ساعت", 1800), ("بیست دقیقه", 1200), ("سه دقیقه", 180), ("دو ساعت", 7200), ("۱۵ دقیقه", 900)]), pick(["قرصم رو بخورم", "به علی زنگ بزنم", "غذا رو خاموش کنم", "برم بیرون", "ایمیل رو بفرستم"])),
    lambda: (lambda a, g: (f"{a[0]} رو باز کن و {g}", [f"open {a[1]}", f"screen {g}"], ANY()))(*pick([(("ورد", "word"), "یه نامه بنویس"), (("اکسل", "excel"), "یه جدول از خرج هام درست کن"), (("تلگرام", "telegram"), "به سارا پیام بده"), (("ماشین حساب", "calculator"), "۱۲ ضربدر ۱۴ رو حساب کن"), (("اوتلوک", "outlook"), "ایمیل هام رو چک کن")])),
]


def foreign(bank):
    made = pick(bank)()
    if len(made) == 2:
        steps, phrases = made
        return say(pick(phrases)), steps.split("; "), ANY() if not steps.startswith(("selection", "press ctrl", "scroll")) else window("text", "page", "pdf")
    return made


# ---------------------------------------------------------------- putting it together the way people speak
START = ["please ", "can you ", "could you ", "could you please ", "can you please ", "hey ", "okay ", "ok ", "so ", "alright ", "now ", "um ", "uh ", "well ", "would you ", "i want you to ", "i'd like you to ", "go ahead and ", "just ", "quickly ", "hey freefall ",
         "freefall ", "computer ", "all right now ", "okay so ", "let's see ", "and ", "then ", "next ", "yes ", "good now ", "great ", "thanks now ", "be so kind and ", "do me a favor and ", "um can you ", "okay can you ", "please can you "]
END = [" please", " now", " for me", " thanks", " thank you", " right now", " quickly", " okay", " will you", " would you", " if you can", " real quick", " then", " again", " for me please"]
JOIN = [" and ", " and then ", " then ", ", then ", " after that ", ", ", " and also ", " and after that ", ". ", " and please ", " next "]
COMMAND = [(app, 11), (web, 9), (search, 17), (switch, 5), (click, 8), (write, 6), (key, 24), (small, 13), (selection, 9), (chess, 8), (screen, 13), (project, 12), (ask, 7), (chat, 5), (talk, 10), (free_screen, 11), (everyday, 22)]
FUNCTIONS, WEIGHTS = zip(*COMMAND)
CHAINABLE = [(app, 5), (web, 4), (search, 5), (switch, 2), (click, 3), (write, 3), (key, 9)]
MISHEARD = {"notepad": ["note pad", "no pad", "notebad"], "chrome": ["crome", "krome", "chrom"], "excel": ["excell", "axel", "xl"], "endnote": ["end note"], "stata": ["starter", "stadta"], "spss": ["s p s s", "spsss", "sps s"], "youtube": ["you tube", "utube", "youtub"],
            "chess.com": ["chest.com", "chess com", "chest com", "jess.com"], "pubmed": ["pub med", "pop med", "pubmet"], "outlook": ["out look", "outluk"], "word": ["world", "ward"], "gmail": ["g mail", "gee mail"], "powerpoint": ["power point", "powerpoints"],
            "knight": ["night", "nite", "9"], "pawn": ["pon", "pond", "porn", "pan"], "rook": ["brook", "ruk", "rock"], "bishop": ["bishup", "bishops"], "queen": ["quin", "queens"], "telegram": ["tele gram", "telegramm"], "spotify": ["spotifi", "spot if i"],
            "whatsapp": ["whats up", "what's app", "whats app"], "lichess": ["lee chess", "li chess", "leeches"], "wikipedia": ["wiki pedia", "vikipedia"], "google": ["googel", "goggle"], "scroll": ["scrawl", "school", "scrol"], "tab": ["tap", "tabb"], "close": ["clothes", "klose"],
            "mute": ["moot"], "undo": ["and do", "un do"], "paste": ["paced", "pased"], "calculator": ["calculater"], "firefox": ["fire fox"], "rstudio": ["r studio", "our studio"], "explorer": ["explora"], "italic": ["metallic", "italics"], "cancel": ["cancle"],
            "search": ["surge", "serch"], "write": ["right"], "open": ["opan", "oben"], "click": ["klick", "clique"], "zoom": ["soom"], "timer": ["time er"], "translate": ["trans late"], "summarize": ["summer eyes", "summarise"], "dictation": ["dick tation"], "volume": ["volum"]}


def dirty(words: str, steps: list[str]) -> str:
    """What speech recognition and real speakers do to a sentence."""
    if R.random() < 0.13:
        known = [w for w in MISHEARD if re.search(rf"(?<![\w.]){re.escape(w)}(?!\w)", words)]
        if known and not (steps[0].startswith("type") and R.random() < 0.8):
            w = pick(known)
            words = re.sub(rf"(?<![\w.]){re.escape(w)}(?!\w)", pick(MISHEARD[w]), words, count=1)
    if R.random() < 0.05:
        parts = words.split()
        i = R.randrange(len(parts))
        parts.insert(i, pick(["um", "uh", "like", parts[i], "er", "you know"]))
        words = " ".join(parts)
    if R.random() < 0.02 and len(words.split()) > 4:
        parts = words.split()
        parts.pop(pick([i for i, w in enumerate(parts) if w in ("the", "a", "to", "my", "for", "on")] or [0]))
        words = " ".join(parts)
    k = R.random()
    if k < 0.45:  # recognised with capitals and punctuation
        words = words[0].upper() + words[1:]
        words = re.sub(r"\bi\b", "I", words)
        if R.random() < 0.35:
            words = re.sub(r"\b(" + "|".join(["word", "excel", "chrome", "youtube", "google", "outlook", "gmail", "spss", "stata", "german", "english", "persian", "pubmed", "anna", "thomas"]) + r")\b", lambda m: m[1].title(), words)
        words += pick([".", ".", ".", "", "?" if words.lower().startswith(("what", "who", "how", "why", "can", "could", "is", "where", "when", "do", "would")) else "."])
    elif k < 0.55:
        words = words + pick([".", ""])
    return words


def example() -> dict:
    k = R.random()
    if k < 0.09:
        words, steps, where = foreign(DE)
    elif k < 0.17:
        words, steps, where = foreign(FA)
    elif k < 0.29:  # several commands in one breath
        fs, ws = zip(*CHAINABLE)
        parts, where, inside = [], None, None
        for f in R.choices(fs, ws, k=pick([2, 2, 2, 3])):
            w, s, at = f(inside) if f is key else f()
            parts.append((w, s))
            where = where or at
            if s[-1].startswith(("open", "web", "switch", "search")):
                inside = ("", "")  # another window is in front now: only shortcuts that work everywhere
            else:
                inside = inside or at
        if R.random() < 0.25:  # and the last one needs eyes
            w, s, _ = pick([screen, project])()
            parts.append((w, s))
        words = parts[0][0]
        for w, _ in parts[1:]:
            words += pick(JOIN) + w
        steps = [x for _, s in parts for x in s]
        steps = steps[:next((i + 1 for i, s in enumerate(steps) if s.startswith("screen")), len(steps))]
    elif k < 0.315:  # correcting only the end: "hotels in rome sorry in venice"
        two = lambda bank: R.sample(bank, 2)
        a, b, f = pick([(*two(["rome", "venice", "paris", "madrid", "graz", "london", "oslo", "vienna", "athens", "lisbon"]), pick(["hotels in", "flights to", "the weather in", "apartments in", "museums in", "trains to", "things to do in"])),
                        (*two(["monday", "friday", "sunday", "tomorrow"]), pick(["the football results from", "events on", "concerts on"])), (*two(["men", "women", "children", "dogs"]), pick(["shoes for", "vitamins for", "a gift for"]))])
        words = say(pick(["(search for|look up|google|find|find me|show me|look for) {f} {a} {o} {p}{b}"]), f=f, a=a, b=b, o=pick(["sorry", "no", "no wait", "i mean", "sorry i mean", "actually", "wait no", "or rather"]), p=pick(["", f.split()[-1] + " "]))
        steps, where = [f"search google: {f} {b}"], ANY()
    elif k < 0.345:  # changing one's mind
        f = pick([app, web, switch, chess])
        (w1, _, _), (w2, steps, where) = f(), f()
        words = w1 + pick([" no wait ", " sorry i mean ", " actually no ", " no ", " i mean ", " oh no better ", " or rather ", " wait no "]) + w2
    else:
        words, steps, where = R.choices(FUNCTIONS, WEIGHTS)[0]()
        if steps[0] not in ("ignore",) and not steps[0].startswith("ask") and R.random() < 0.4:
            words = pick(START) + words
        if steps[0] not in ("ignore",) and not steps[0].startswith(("type", "ask", "timer")) and R.random() < 0.18:
            words += pick(END)
    words = dirty(re.sub(r"\s+", " ", words).strip(), steps)
    return {"front": where[0], "title": where[1], "said": words, "plan": "\n".join(as_said(s, words) for s in steps)}


def as_said(step: str, words: str) -> str:
    """Text to type keeps the capitals it was heard with."""
    if step.startswith("type "):
        i = words.lower().find(step[5:].lower())
        if i >= 0:
            return "type " + words[i:i + len(step) - 5]
    return step


def normal(t: str) -> str:
    return " ".join(re.sub(r"[^\w\s]", " ", t.lower()).split())


def main(out: str, count: int, seed: int = 1) -> None:
    R.seed(seed)
    exam = {normal(line.split("=>")[0].split("|")[2]) for line in Path(__file__).with_name("exam.txt").read_text("utf-8").splitlines() if "=>" in line and line[0] != "#"}
    seen, kept = set(), 0
    with open(out, "w", encoding="utf-8") as f:
        while kept < count:
            e = example()
            key_ = (normal(e["said"]), e["front"])
            if key_ in seen or key_[0] in exam or not key_[0]:
                continue
            seen.add(key_)
            f.write(json.dumps(e, ensure_ascii=False) + "\n")
            kept += 1


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]), int(sys.argv[3]) if len(sys.argv) > 3 else 1)
