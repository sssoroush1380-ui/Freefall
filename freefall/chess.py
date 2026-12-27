"""Plays the chess moves you say on any 2D board on screen. The board is found by looking, so any site or app works."""
from __future__ import annotations

import difflib
import re
import time
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

# ---------- understanding the words

_PIECES = {
    "knight": "knight night nights nite 9 nine horse springer pferd اسب", "bishop": "bishop bishops läufer فیل", "rook": "rook rooks brook ruk rock castle turm رخ قلعه",
    "queen": "queen dame وزیر", "king": "king könig شاه", "pawn": "pawn pon paun pan pun pawns pond porn prawn bauer سرباز پیاده",
}
_WORD_TO_PIECE = {w: piece for piece, words in _PIECES.items() for w in words.split()}
_TAKES = {"takes", "take", "captures", "capture", "x", "schlägt", "nimmt", "میزنه", "بزن"}
_FILLER = {"please", "move", "play", "make", "a", "the", "my", "to", "from", "on", "onto", "at", "goes", "go", "put", "bring",
           "now", "piece", "in", "chess", "and", "bitte", "zieh", "ziehe", "spiel", "spiele", "von", "nach", "auf", "den",
           "die", "meinen", "meine", "به", "از", "را", "رو", "حرکت", "بده", "ببر"}
_SPOKEN = {"one": "1", "two": "2", "three": "3", "four": "4", "for": "4", "five": "5", "six": "6", "seven": "7", "eight": "8",
           "eins": "1", "zwei": "2", "drei": "3", "vier": "4", "fünf": "5", "sechs": "6", "sieben": "7", "acht": "8"}
_LETTERS = {"be": "b", "bee": "b", "see": "c", "sea": "c", "dee": "d", "ee": "e", "ef": "f", "gee": "g", "aitch": "h"}


@dataclass(frozen=True)
class Move:
    piece: str = ""       # "" when only squares were given
    to: str = ""
    start: str = ""
    castle: str = ""      # "short" or "long"


def parse(text: str) -> Move | None:
    """A chess move, or None if the words are anything else. Strict: every word must make sense in a move."""
    t = " ".join(re.sub(r"[^\w]+", " ", text.lower()).split())
    if re.fullmatch(r"(?:please )?(?:(?:short |king ?side )?(?:castles?|castling|rochade)(?: short| king ?side)?|kurze rochade|"
                    r"o o|0 0|قلعه کوچک)(?: please)?", t):
        return Move("king", castle="short")
    if re.fullmatch(r"(?:please )?(?:(?:long|queen ?side) (?:castles?|castling|rochade)|castles? (?:long|queen ?side)|"
                    r"lange rochade|o o o|0 0 0|قلعه بزرگ)(?: please)?", t):
        return Move("king", castle="long")
    words = re.sub(r"([a-h])([1-8])(?=[a-h][1-8])", r"\1\2 ", t).split()  # "e2e4"
    words = [part for w in words for part in (["2", w[1:]] if re.fullmatch(r"2[a-h][1-8]", w) else [w])]  # "9.2F3"
    piece, squares, i = "", [], 0
    while i < len(words):
        w, following = words[i], words[i + 1] if i + 1 < len(words) else ""
        letter, digit = _LETTERS.get(w, w), _SPOKEN.get(following, following)
        if re.fullmatch(r"[a-h][1-8]", w):
            squares.append(w)
        elif re.fullmatch(r"[a-h]", letter) and re.fullmatch(r"[1-8]", digit):
            squares.append(letter + digit)
            i += 1
        elif w in _WORD_TO_PIECE and not piece and not squares:
            piece = _WORD_TO_PIECE[w]
        elif m := re.fullmatch(r"([nbrqk])x?([a-h][1-8])", w):  # written notation, "Nf3"
            piece = {"n": "knight", "b": "bishop", "r": "rook", "q": "queen", "k": "king"}[m[1]]
            squares.append(m[2])
        elif w in _TAKES or w in _FILLER or (w in _WORD_TO_PIECE and piece and not squares):
            pass  # "takes the queen on d5": what is captured doesn't matter
        elif w in ("2", "two", "too") and (piece or squares) and following:
            pass  # "to"
        elif not piece and not squares and len(w) > 3 and (
                near := difflib.get_close_matches(w, ["knight", "bishop", "rook", "queen", "king", "pawn"], 1, 0.72)):
            piece = near[0]  # "bishup"
        else:
            return None
        i += 1
    if len(squares) == 1:
        return Move(piece or "pawn", squares[0])
    if len(squares) == 2 and squares[0] != squares[1]:
        return Move(piece, squares[1], squares[0])
    return None


def almost(text: str) -> bool:
    """Short and names a square: surely meant as a move, but not understood."""
    t = " ".join(re.sub(r"[^\w]+", " ", text.lower()).split())
    return len(t.split()) <= 6 and bool(re.search(r"\b[a-h] ?[1-8]\b", t))


CHOOSE = re.compile(r"(?:please )?(?:(?:make|play|do|choose|find|pick) (?:a|the|your|my|the best|a good|the next|your best|my next|any) ?(?:best |good |next )?"
                    r"(?:chess )?move(?: for me)?(?: please)?|play for me|your (?:turn|move)|it s (?:my|your) (?:turn|move)|"
                    r"make (?:a|the) (?:best )?move in (?:the|this|my) (?:chess )?game|what should i play)")


def wants_choice(text: str) -> bool:
    return bool(CHOOSE.fullmatch(" ".join(re.sub(r"[^\w]+", " ", text.lower()).split())))


# ---------- seeing the board

CELL = 40  # pieces are compared at this size


def _shrink(p: np.ndarray, n: int) -> np.ndarray:
    ys, xs = (np.minimum((np.arange(n) + 0.5) * m / n, m - 1).astype(int) for m in p.shape[:2])
    return p[np.ix_(ys, xs)]


def _central(n: int) -> np.ndarray:
    y, x = np.mgrid[:n, :n]
    corner = max(1, round(n * 0.24))
    keep = np.ones((n, n), bool)
    for ys in (y < corner, y >= n - corner):
        for xs in (x < corner * 0.75, x >= n - corner * 0.75):
            keep &= ~(ys & xs)
    return keep


def outline(solid: np.ndarray) -> np.ndarray:
    ys, xs = np.flatnonzero(solid.any(1)), np.flatnonzero(solid.any(0))
    cut = solid[ys[0]:ys[-1] + 1, xs[0]:xs[-1] + 1]
    h, w = cut.shape
    width = max(1, min(CELL, round(w * CELL / h)))  # full height, true proportions
    big = cut[((np.arange(CELL) + 0.5) * h / CELL).astype(int)][:, ((np.arange(width) + 0.5) * w / width).astype(int)]
    out = np.zeros((CELL, CELL), bool)
    left = (CELL - width) // 2
    out[:, left:left + width] = big
    return out

@dataclass
class Board:
    left: float
    top: float
    size: float                    # of one square
    image: np.ndarray = field(repr=False)  # RGB, float
    white_below: bool = True

    def __post_init__(self):
        self._light, self._dark = self._colours()
        self._inspect()

    def _patch(self, row: int, col: int, inset: float = 0.0) -> np.ndarray:
        s, i = self.size, self.size * inset
        y, x = self.top + row * s, self.left + col * s
        return self.image[round(y + i):round(y + s - i), round(x + i):round(x + s - i)]

    def _corner(self, row: int, col: int) -> np.ndarray:
        """The square's own colour: near its corners, where no piece reaches."""
        p, k = self._patch(row, col, 0.05), max(2, int(self.size * 0.07))
        spots = [p[:k, :k], p[:k, -k:], p[-k:, :k], p[-k:, -k:]]
        return np.median(np.concatenate([s.reshape(-1, 3) for s in spots]), axis=0)

    def _colours(self):
        c = np.array([[self._corner(r, k) for k in range(8)] for r in range(8)])
        odd = np.indices((8, 8)).sum(0) % 2 == 1
        return np.median(c[~odd], axis=0), np.median(c[odd], axis=0)

    def fit(self) -> int:
        """How many of the 64 squares have the colour they should. Highlighted ones don't, so a few may differ."""
        contrast = np.abs(self._light - self._dark).sum()
        if contrast < 40:
            return 0
        near = 0
        for row in range(8):
            for col in range(8):
                own = self._dark if (row + col) % 2 else self._light
                near += np.abs(self._corner(row, col) - own).sum() < max(36, contrast * 0.42)  # wood has a grain
        return near

    def _inspect(self) -> None:
        """Find the pieces: cut each square's content out along its outline, then tell white from black by the filling."""
        n = CELL
        grid = np.stack([_shrink(self._patch(r, c, 0.04), n) for r in range(8) for c in range(8)])
        corners = np.stack([self._corner(r, c) for r in range(8) for c in range(8)])
        differs = np.abs(grid - corners[:, None, None]).sum(3) > 62
        # Everything the background can't reach from the edge belongs to the piece, even a filling as pale as the square.
        outside = np.zeros_like(differs)
        outside[:, 0], outside[:, -1], outside[:, :, 0], outside[:, :, -1] = (~differs[:, 0], ~differs[:, -1],
                                                                              ~differs[:, :, 0], ~differs[:, :, -1])
        for _ in range(3 * n):
            grown = outside.copy()
            grown[:, 1:] |= outside[:, :-1]; grown[:, :-1] |= outside[:, 1:]
            grown[:, :, 1:] |= outside[:, :, :-1]; grown[:, :, :-1] |= outside[:, :, 1:]
            grown &= ~differs
            if (grown == outside).all():
                break
            outside = grown
        solid = ~outside
        solid[:, :, :] &= _central(n)  # coordinates printed in the corners are not part of a piece
        light = grid.mean(3)
        self.pieces: dict[tuple[int, int], str] = {}  # (row, column) from the top left -> "white" or "black"
        self._solid: dict[tuple[int, int], np.ndarray] = {}
        paleness = {}
        for i in range(64):
            if solid[i].mean() < 0.12 or solid[i].any(1).sum() < 0.45 * n:  # empty, or only a move hint
                continue
            inside = light[i][solid[i]]
            pale, dark = (inside > 185).mean(), (inside < 110).mean()
            paleness[divmod(i, 8)] = pale / (pale + dark + 1e-6)
            self._solid[divmod(i, 8)] = solid[i]
        values = np.sort(np.array(list(paleness.values())))
        limit = 0.35
        if len(values) > 1:  # the two sides form two clear groups: split at the widest gap between them
            gaps = np.diff(values)
            k = int(gaps.argmax())
            if gaps[k] > 0.15:
                limit = (values[k] + values[k + 1]) / 2
        for cell, value in paleness.items():
            self.pieces[cell] = "white" if value > limit else "black"

    def shape(self, row: int, col: int) -> np.ndarray:
        """The piece's outline, cropped and scaled, so that size and style matter little."""
        return outline(self._solid[row, col])

    def height(self, row: int, col: int) -> float:
        """Compared with the tallest piece: kings are tall in every design, pawns short."""
        tallest = max(s.any(1).sum() for s in self._solid.values())
        return float(self._solid[row, col].any(1).sum() / tallest)

    # names and places

    def cell(self, square: str) -> tuple[int, int]:
        col, rank = ord(square[0]) - 97, int(square[1])
        return (8 - rank, col) if self.white_below else (rank - 1, 7 - col)

    def name(self, row: int, col: int) -> str:
        return f"{chr(97 + col)}{8 - row}" if self.white_below else f"{chr(97 + 7 - col)}{row + 1}"

    def centre(self, square: str) -> tuple[int, int]:
        row, col = self.cell(square)
        return round(self.left + (col + 0.5) * self.size), round(self.top + (row + 0.5) * self.size)

    def at(self, square: str) -> str:
        return self.pieces.get(self.cell(square), "")

    @property
    def mine(self) -> str:
        return "white" if self.white_below else "black"

    def orientation(self) -> bool | None:
        """Is White at the bottom? None if the pieces don't make it clear."""
        rows = {side: [r for (r, _), s in self.pieces.items() if s == side] for side in ("white", "black")}
        if not rows["white"] or not rows["black"]:
            return None
        gap = np.mean(rows["white"]) - np.mean(rows["black"])
        return None if abs(gap) < 1.5 else bool(gap > 0)

    def at_start(self) -> bool:
        """The starting position, give or take the first moves."""
        home = {(r, c) for r in (0, 1, 6, 7) for c in range(8)}
        return len(self.pieces) >= 31 and len(home & set(self.pieces)) >= 29 and \
            len({self.pieces[r, c] for r in (0, 1) for c in range(8) if (r, c) in self.pieces}) == 1


def find(image: np.ndarray) -> Board | None:
    """Look for eight by eight alternating squares: seven evenly spaced full-length lines each way."""
    img = image.astype(np.float32)
    grey = img.mean(2)
    dx = np.abs(np.diff(grey, axis=1)) > 12
    dy = np.abs(np.diff(grey, axis=0)) > 12
    best, best_fit = None, 53
    height, width = grey.shape
    tried, deadline = set(), time.monotonic() + 2.5
    for size, left in _combs(dx.sum(0), width):
        if time.monotonic() > deadline:
            break
        rows = dy[:, max(0, round(left)):round(left + 8 * size)].sum(1)
        for _, top in _combs(rows, height, size):
            # The outer edge is a strong line too, so the true board may be one square away.
            for x in (left, left - size, left + size):
                for y in (top, top - size, top + size):
                    key = (round(x / 2), round(y / 2), round(size * 4))
                    if key in tried or x < -1 or y < -1 or x + 8 * size > width + 1 or y + 8 * size > height + 1:
                        continue
                    tried.add(key)
                    board = Board(max(0.0, x), max(0.0, y), size, img)
                    fit = board.fit()
                    if fit > best_fit and 2 <= len(board.pieces) <= 32:
                        best, best_fit = board, fit
        if best_fit >= 60:
            break
    return best


def _combs(strength: np.ndarray, length: int, size: float | None = None):
    """Seven equally spaced strong lines, as (square size, outer edge), strongest first."""
    s = strength.astype(np.float32)
    wide = np.maximum(np.maximum(s, np.roll(s, 1)), np.roll(s, -1))  # allow a pixel of rounding
    found = []
    sizes = np.arange(28, length / 8 + 0.01, 0.125) if size is None else np.arange(size - 0.375, size + 0.4, 0.125)
    for d in sizes:
        offsets = np.arange(0, length - 8 * d)
        if len(offsets) == 0:
            continue
        at = [(offsets + i * d).round().astype(int) - 1 for i in range(1, 8)]
        lines, exact = np.stack([wide[p] for p in at]), np.stack([s[p] for p in at]).mean(0)
        weakest = lines.min(0)
        k = int((weakest + exact).argmax())
        need = 8 * d * 0.45
        if weakest[k] >= need:
            found.append((float((weakest[k] + exact[k]) / d), float(d), float(offsets[k])))
    found.sort(reverse=True)
    return [(d, o) for _, d, o in found[:12]]


# ---------- which piece can make the move

_HOME = ["rook", "knight", "bishop", "queen", "king", "bishop", "knight", "rook"]
KINDS = ["pawn", "knight", "bishop", "rook", "queen", "king"]


def candidates(b: Board, m: Move) -> list[str]:
    """Squares holding one of my pieces that this kind of piece could make the move from."""
    row, col = b.cell(m.to)
    free = lambda r, c: (r, c) not in b.pieces
    own = lambda r, c: b.pieces.get((r, c)) == b.mine
    out: list[tuple[int, int]] = []
    if m.piece == "pawn":
        if free(row, col):
            if own(row + 1, col):
                out.append((row + 1, col))
            elif row == 4 and free(5, col) and own(6, col):
                out.append((6, col))
        if not free(row, col) or not out:  # a capture, perhaps en passant
            out += [(row + 1, c) for c in (col - 1, col + 1) if own(row + 1, c)]
    elif m.piece in ("knight", "king"):
        steps = [(1, 2), (2, 1), (-1, 2), (-2, 1), (1, -2), (2, -1), (-1, -2), (-2, -1)] if m.piece == "knight" else \
            [(r, c) for r in (-1, 0, 1) for c in (-1, 0, 1) if r or c]
        out = [(row + r, col + c) for r, c in steps if own(row + r, col + c)]
    else:
        straight, slant = [(0, 1), (1, 0), (0, -1), (-1, 0)], [(1, 1), (1, -1), (-1, 1), (-1, -1)]
        for dr, dc in {"rook": straight, "bishop": slant}.get(m.piece, straight + slant):
            r, c = row + dr, col + dc
            while 0 <= r < 8 and 0 <= c < 8 and free(r, c):
                r, c = r + dr, c + dc
            if own(r, c):
                out.append((r, c))
    return [b.name(r, c) for r, c in out]


class Memory:
    """Knows the pieces by their outline: common designs from the start, and the user's own from the first new game on."""

    def __init__(self, file: Path | None = None):
        self._file = file
        known = np.load(Path(__file__).with_name("pieces.npz"))
        self._general = [(KINDS[k], h, o) for k, h, o in zip(known["kinds"], known["heights"], np.unpackbits(
            known["outlines"], axis=1).reshape(-1, CELL, CELL).astype(bool))]
        self._own: list[tuple[str, float, np.ndarray]] = []
        self.white_below: bool | None = None
        self.used = -1e9  # when a move was last played
        self.against_computer: bool | None = None
        try:
            if file:
                own = np.load(file)
                self._own = [(KINDS[k], h, o.astype(bool)) for k, h, o in zip(own["kinds"], own["heights"], own["outlines"])]
        except (OSError, ValueError, KeyError):
            pass

    def learn_start(self, b: Board) -> None:
        """The starting position shows every piece of a design at a known place."""
        home = {cell: k for cell, k in _start(b).items() if cell in b.pieces}
        if self._own and all(self.kinds(b, own_only=True)[b.name(*cell)] == k for cell, k in home.items()):
            return
        new = [(k, b.height(*cell), b.shape(*cell)) for cell, k in home.items() if k != "pawn" or cell[1] in (1, 2)]
        self._own = (new + self._own)[:120]  # the last few designs
        if self._file:
            self._file.parent.mkdir(parents=True, exist_ok=True)
            np.savez_compressed(self._file, kinds=[KINDS.index(k) for k, *_ in self._own],
                                heights=[h for _, h, _ in self._own], outlines=[o for *_, o in self._own])

    def scores(self, b: Board, square: str, own_only: bool = False) -> dict[str, float]:
        shape, height, best = b.shape(*b.cell(square)), b.height(*b.cell(square)), dict.fromkeys(KINDS, 0.0)
        for bonus, known in ((0.06, self._own), (0.0, [] if own_only else self._general)):
            for kind, h, o in known:
                alike = (shape & o).sum() / max(1, (shape | o).sum())
                best[kind] = max(best[kind], alike - 0.8 * abs(height - h) + bonus)
        return best

    def kinds(self, b: Board, own_only: bool = False) -> dict[str, str]:
        """What stands on every occupied square."""
        home = _start(b)
        if not own_only and set(b.pieces) == set(home) and b.at_start():
            return {b.name(*cell): kind for cell, kind in home.items()}  # a new game: no need to look closely
        table = {b.name(r, c): self.scores(b, b.name(r, c), own_only) for r, c in b.pieces}
        found = {square: max(s, key=s.get) for square, s in table.items()}
        for side in ("white", "black"):  # exactly one king each: the likeliest
            mine = [q for q in found if b.at(q) == side]
            if mine:
                lead = lambda q: table[q]["king"] - max(v for k, v in table[q].items() if k != "king")
                king = max(mine, key=lead)
                for q in mine:
                    if q == king:
                        found[q] = "king"
                    elif found[q] == "king":
                        found[q] = max((k for k in KINDS if k != "king"), key=table[q].get)
            # No more than two rooks, one queen and so on, except for promoted pawns: change the least certain ones.
            spare = 8 - sum(found[q] == "pawn" for q in mine)
            for kind, most in (("queen", 1), ("rook", 2), ("knight", 2), ("bishop", 2)):
                doubt = lambda q: table[q][kind] - max(v for k, v in table[q].items() if k not in (kind, "king"))
                those = sorted((q for q in mine if found[q] == kind), key=doubt)
                while len(those) > most + max(0, spare):
                    q = those.pop(0)
                    found[q] = max((k for k in KINDS if k not in (kind, "king")), key=table[q].get)
        return found


def _start(b: Board) -> dict[tuple[int, int], str]:
    return {b.cell(f"{chr(97 + f)}{rank}"): (_HOME[f] if rank in (1, 8) else "pawn") for f in range(8) for rank in (1, 2, 7, 8)}


# ---------- choosing a move (against the computer)

def position(b: Board, kinds: dict[str, str]):
    """The board as a python-chess position with the user to move."""
    import chess as rules
    p = rules.Board.empty()
    p.turn = rules.WHITE if b.white_below else rules.BLACK
    for square, kind in kinds.items():
        p.set_piece_at(rules.parse_square(square), rules.Piece(KINDS.index(kind) + 1, b.at(square) == "white"))
    p.set_castling_fen("".join(c for c, king, rook in (("K", "e1", "h1"), ("Q", "e1", "a1"), ("k", "e8", "h8"), ("q", "e8", "a8"))
                               if kinds.get(king) == "king" and kinds.get(rook) == "rook"
                               and b.at(king) == b.at(rook) == ("white" if c.isupper() else "black")) or "-")
    return p


_WORTH = [0, 100, 320, 330, 500, 900, 0]


def best_move(p, seconds: float = 2.0):
    """A small searcher: a decent club-level opponent for the computer, not a strong engine. None if there is no legal move."""
    import chess as rules
    end = time.monotonic() + seconds

    class Late(Exception):
        pass

    def value() -> int:
        total = 0
        for square, piece in p.piece_map().items():
            f, r = rules.square_file(square), rules.square_rank(square)
            r = r if piece.color else 7 - r
            centre = 3.5 - max(abs(f - 3.5), abs(r - 3.5))
            bonus = {1: r * 6 + (centre * 6 if 2 <= f <= 5 else 0), 2: centre * 14, 3: centre * 8, 4: 12 if r == 6 else 0,
                     5: centre * 2, 6: -centre * 12 if len(p.piece_map()) > 12 else centre * 12}[piece.piece_type]
            if piece.piece_type == 6 and r == 0 and f in (1, 2, 6):
                bonus += 25
            total += (_WORTH[piece.piece_type] + bonus) * (1 if piece.color == p.turn else -1)
        return int(total)

    def order(m):
        taken = p.piece_type_at(m.to_square)
        return -(10 * _WORTH[taken] - _WORTH[p.piece_type_at(m.from_square)] if taken else 0) - (900 if m.promotion else 0)

    def search(depth: int, alpha: int, beta: int) -> int:
        if time.monotonic() > end:
            raise Late
        if p.is_checkmate():
            return -100000 - depth
        if p.is_stalemate() or p.is_insufficient_material():
            return 0
        if depth <= 0:
            alpha = max(alpha, value())
            if alpha >= beta or depth < -5:
                return alpha
            moves = [m for m in p.legal_moves if p.is_capture(m)]
        else:
            moves = list(p.legal_moves)
        for m in sorted(moves, key=order):
            p.push(m)
            try:
                alpha = max(alpha, -search(depth - 1, -beta, -alpha))
            finally:
                p.pop()
            if alpha >= beta:
                break
        return alpha

    moves = sorted(p.legal_moves, key=order)
    best = moves[0] if moves else None
    try:
        for depth in range(0, 8):
            scored, alpha = [], -10 ** 6
            for m in moves:
                p.push(m)
                try:
                    v = -search(depth, -10 ** 6, -alpha)
                finally:
                    p.pop()
                scored.append((v, m))
                alpha = max(alpha, v)
            best = max(scored, key=lambda t: t[0])[1]
            moves.sort(key=lambda m: m != best)
    except Late:
        pass
    return best
