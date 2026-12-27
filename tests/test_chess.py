import json
import time

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFont

from freefall import chess
from freefall.chess import Move, parse

GLYPH = dict(zip("kqrbnp", "♚♛♜♝♞♟"))
START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR"
MIDDLE = "r2q1rk1/pp2bppp/2n1bn2/3p4/3N4/2N1B3/PPP1BPPP/R2Q1RK1"
THEMES = {"green": ("#ebecd0", "#739552"), "brown": ("#f0d9b5", "#b58863"), "blue": ("#dee3e6", "#8ca2ad")}


def font(size):
    for f in ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "seguisym.ttf"):
        try:
            return ImageFont.truetype(f, size)
        except OSError:
            pass
    pytest.skip("no font with chess pieces")


def draw(fen=START, size=74, at=(311, 143), theme="green", flipped=False, highlight=("e2",), page="#302e2b"):
    img = Image.new("RGB", (1920, 1080), page)
    d = ImageDraw.Draw(img)
    for i in range(14):  # things around the board, as on a real site
        d.rectangle((1050, 60 + i * 60, 1600, 100 + i * 60), fill="#45423e")
        d.text((1060, 70 + i * 60), f"{i + 1}. some move  another move", fill="white")
    rows = [list("".join("." * int(c) if c.isdigit() else c for c in r)) for r in fen.split("/")]
    if flipped:
        rows = [r[::-1] for r in rows[::-1]]
    f = font(int(size * 0.86))
    for r in range(8):
        for c in range(8):
            x, y = at[0] + c * size, at[1] + r * size
            name = f"{chr(97 + (7 - c if flipped else c))}{r + 1 if flipped else 8 - r}"
            fill = "#f5f682" if name in highlight else THEMES[theme][(r + c) % 2]
            d.rectangle((x, y, x + size - 1, y + size - 1), fill=fill)
            if c == 0:
                d.text((x + 3, y + 2), name[1], fill=THEMES[theme][(r + c + 1) % 2])
            p = rows[r][c]
            if p != ".":
                white = p.isupper()
                d.text((x + size / 2, y + size / 2), GLYPH[p.lower()], font=f, anchor="mm",
                       fill="#f9f9f9" if white else "#4b4847", stroke_width=2, stroke_fill="#555" if white else "#222")
    return np.asarray(img)


@pytest.mark.parametrize("words,move", [
    ("E2 to E4.", Move("", "e4", "e2")), ("e2e4", Move("", "e4", "e2")), ("Move my knight to F3, please.", Move("knight", "f3")),
    ("Night to f3", Move("knight", "f3")), ("Nf3", Move("knight", "f3")), ("E4", Move("pawn", "e4")), ("e 4", Move("pawn", "e4")),
    ("pawn to e four", Move("pawn", "e4")), ("Bishop takes C6", Move("bishop", "c6")), ("queen takes the pawn on d5", Move("queen", "d5")),
    ("castle kingside", Move("king", castle="short")), ("Castle", Move("king", castle="short")), ("O-O-O", Move("king", castle="long")),
    ("castle queenside", Move("king", castle="long")), ("rook from a1 to d1", Move("rook", "d1", "a1")),
    ("Pon to e4", Move("pawn", "e4")), ("Knight 2F3", Move("knight", "f3")), ("bishup to c4", Move("bishop", "c4")),
    ("9.2F3", Move("knight", "f3")), ("9-2-F3", Move("knight", "f3")), ("Night 2 F3", Move("knight", "f3")),
    ("e2 2 e4", Move("", "e4", "e2")), ("Springer nach f3", Move("knight", "f3")), ("play the queen to h5", Move("queen", "h5")),
])
def test_understands_spoken_moves(words, move):
    assert parse(words) == move


@pytest.mark.parametrize("words", ["open notepad", "write a4 on the paper", "go to the shop", "resign", "take a break",
                                   "the king is dead", "play some music", "e2 e4 e5", "knight", "", "print in a4 format"])
def test_other_requests_are_not_moves(words):
    assert parse(words) is None


@pytest.mark.parametrize("theme", THEMES)
@pytest.mark.parametrize("size,at", [(74, (311, 143)), (100, (237, 120)), (53, (700, 401)), (45, (20, 30))])
def test_finds_the_board_exactly(theme, size, at):
    start = time.perf_counter()
    b = chess.find(draw(MIDDLE, size, at, theme))
    took = time.perf_counter() - start
    assert b and abs(b.left - at[0]) <= 2 and abs(b.top - at[1]) <= 2 and abs(b.size - size) < 0.3
    assert took < 3, took
    white = {b.name(*rc) for rc, s in b.pieces.items() if s == "white"}
    black = {b.name(*rc) for rc, s in b.pieces.items() if s == "black"}
    assert white == {"d4", "c3", "e3", "a2", "b2", "c2", "e2", "f2", "g2", "h2", "a1", "d1", "f1", "g1"}
    assert black == {"a8", "d8", "f8", "g8", "a7", "b7", "e7", "f7", "g7", "h7", "c6", "e6", "f6", "d5"}
    assert b.orientation() is True


def test_light_page_and_flipped_board():
    b = chess.find(draw(MIDDLE, flipped=True, page="#ffffff"))
    assert b.orientation() is False
    b.white_below = False
    assert b.at("d5") == "black" and b.at("d4") == "white" and b.at("e4") == ""
    assert b.centre("h1") == (311 + 37, 143 + 37)


def test_no_board_where_there_is_none():
    img = Image.new("RGB", (1920, 1080), "white")
    d = ImageDraw.Draw(img)
    for r in range(30):  # a spreadsheet
        for c in range(14):
            d.rectangle((c * 130, r * 34, c * 130 + 130, r * 34 + 34), outline="#ccc", fill="#fff" if r % 2 else "#eef")
            d.text((c * 130 + 5, r * 34 + 8), "12.5", fill="black")
    assert chess.find(np.asarray(img)) is None
    assert chess.find(np.random.default_rng(0).integers(0, 255, (540, 960, 3), dtype=np.uint8)) is None


def placement(fen):
    """square -> (kind, side), from the first part of a FEN."""
    import chess as rules
    return {rules.square_name(q): (rules.piece_name(p.piece_type), "white" if p.color else "black")
            for q, p in rules.Board(fen + " w - - 0 1").piece_map().items()}


@pytest.mark.parametrize("name,fen", [("lich_start_1", START), ("lich_mid_1.25", MIDDLE), ("lich_black_1", MIDDLE), ("lich_wood_1", MIDDLE),
                                      ("lich_end_1", "8/5pk1/6p1/8/3K4/4P3/6PP/8")])
def test_reads_every_piece_on_real_boards(name, fen):
    """Pictures of Lichess's own board, at normal and laptop scaling, flipped, and with a wood pattern."""
    from pathlib import Path
    b = chess.find(np.asarray(Image.open(Path(__file__).parent / "boards" / f"{name}.png").convert("RGB")))
    assert b.orientation() is ("black" not in name)
    b.white_below = "black" not in name
    assert {q: (k, b.at(q)) for q, k in chess.Memory().kinds(b).items()} == placement(fen)


def test_candidates_and_memory(tmp_path):
    start = chess.find(draw())
    assert start.at_start()
    assert chess.candidates(start, Move("pawn", "e4")) == ["e2"]
    assert set(chess.candidates(start, Move("knight", "f3"))) == {"g1", "e1", "d2", "h2"}
    b = chess.find(draw(MIDDLE))
    assert chess.candidates(b, Move("bishop", "g5")) == ["e3"]
    chess.Memory(tmp_path / "own.npz").learn_start(start)
    again = chess.Memory(tmp_path / "own.npz")  # remembered after a restart
    assert again._own and {q: (k, b.at(q)) for q, k in again.kinds(b).items()} == placement(MIDDLE)


def test_near_the_start_still_teaches_the_design():
    assert chess.find(draw("rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR", highlight=("e2", "e4"))).at_start()
    assert not chess.find(draw(MIDDLE)).at_start()


def test_chooses_sensible_moves():
    import chess as rules
    play = lambda fen: chess.best_move(rules.Board(fen), 0.8).uci()
    assert play("6k1/5ppp/8/8/8/8/5PPP/3R2K1 w - - 0 1") == "d1d8"  # mate
    assert play("4k3/8/8/3q4/4P3/8/8/4K3 w - - 0 1") == "e4d5"      # a free queen
    assert chess.wants_choice("Make a move for me") and not chess.wants_choice("make a cake")


class BoardDesktop:
    """A screen with a board that moves pieces by two clicks, or only by dragging. Offset like a second monitor."""
    L, T = 1920, 0

    def __init__(self, fen=START, by="click", flipped=False, frozen=False):
        self.rows = [list("".join("." * int(c) if c.isdigit() else c for c in r)) for r in fen.split("/")]
        self.by, self.flipped, self.frozen, self.picked, self.log = by, flipped, frozen, None, []

    def context(self):
        from freefall.desktop import Context
        return Context(7, "Play chess", "chrome.exe")

    def observe(self):
        from freefall.desktop import Observation
        return Observation(self.context(), screen=(self.L, self.T, self.L + 1920, self.T + 1080))

    def pixels(self, screen):
        return draw("/".join("".join(r) for r in self.rows), flipped=self.flipped)

    def _cell(self, x, y):
        r, c = (y - self.T - 143) // 74, (x - self.L - 311) // 74
        return (7 - r, 7 - c) if self.flipped else (r, c)

    def _move(self, a, b):
        self.log.append((a, b))
        if not self.frozen:
            self.rows[b[0]][b[1]], self.rows[a[0]][a[1]] = self.rows[a[0]][a[1]], "."

    def click(self, x, y, button="left", count=1):
        cell = self._cell(x, y)
        if self.by != "click":
            return
        if self.picked:
            self._move(self.picked, cell)
            self.picked = None
        else:
            self.picked = cell

    def drag(self, x, y, x2, y2):
        if self.by == "drag":
            self._move(self._cell(x, y), self._cell(x2, y2))


class Eyes:
    """The model: must not be needed for chess."""
    asked = 0

    def stream(self, *a, **k):
        self.asked += 1
        yield ""


def play(words, desktop, eyes=None, memory=None, reply=None):
    from freefall.agent import Agent
    from freefall.config import Config
    from freefall.session import Session
    s, said, eyes = Session(), [], eyes or Eyes()

    def say(text):
        said.append(text)
        if reply and text.endswith("?"):
            s.hear(reply)
    result = Agent(Config(), desktop, eyes, s, say, memory=memory).run(words)
    return result, said, eyes


def test_plays_spoken_moves_without_the_model():
    memory, d = chess.Memory(), BoardDesktop()
    result, said, eyes = play("Knight to f3", d, memory=memory)
    assert result == "Knight g1 to f3." and d.rows[5][5] == "N" and d.rows[7][6] == "." and said == []
    assert play("e4", d, memory=memory)[0] == "Pawn e2 to e4." and d.rows[4][4] == "P"
    assert play("bishop to c4", d, memory=memory)[0] == "Bishop f1 to c4."
    assert play("castle", d, memory=memory)[0] == "Castled: e1 to g1." and d.log[-1] == ((7, 4), (7, 6))
    assert eyes.asked == 0


def test_black_at_the_bottom_and_drag_only_boards():
    d, memory = BoardDesktop(by="drag", flipped=True), chess.Memory()
    assert play("d7 to d5", d, memory=memory)[0] == "Pawn d7 to d5." and d.rows[3][3] == "p"
    assert play("night to c6", d, memory=memory)[0] == "Knight b8 to c6." and d.rows[2][2] == "n"


def test_makes_its_own_move_only_against_the_computer():
    d, memory = BoardDesktop("4k3/8/8/3q4/4P3/8/PPP5/4K3"), chess.Memory()
    result, said, _ = play("make a move", d, memory=memory, reply="yes")
    assert result == "I play e4 to d5." and d.rows[3][3] == "P" and "against the computer" in said[0]
    d2 = BoardDesktop("4k3/8/8/3q4/4P3/8/PPP5/4K3")
    assert "leave the choice to you" in play("make a move", d2, reply="no, a friend")[0] and d2.log == []


def test_two_possible_knights_asks_and_bad_moves_are_reported():
    memory = chess.Memory(); play("a3", BoardDesktop(), memory=memory)
    d = BoardDesktop("4k3/8/8/8/8/8/3P1P2/1N2KN2".replace("3P1P2", "5P2"))
    result, said, _ = play("knight to d2", d, memory=memory, reply="b1")
    assert result == "Knight b1 to d2." and "knight" in said[0] and "b1" in said[0]
    assert "don't see" in play("rook to a5", BoardDesktop(), memory=memory)[0]
    assert "didn't accept" in play("e2 e4", BoardDesktop(frozen=True))[0]


def test_says_so_when_there_is_no_board():
    class Blank(BoardDesktop):
        def pixels(self, screen): return np.full((1080, 1920, 3), 255, np.uint8)
    result, _, eyes = play("knight to f3", Blank())
    assert "can't see a chessboard" in result and eyes.asked == 0


def test_a_misheard_move_is_repeated_back_instead_of_guessed():
    result, _, eyes = play("nightly f3 thing", BoardDesktop())
    assert 'I heard "nightly f3 thing"' in result and eyes.asked == 0
