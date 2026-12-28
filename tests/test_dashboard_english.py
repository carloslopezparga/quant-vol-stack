"""The dashboard is written in Spanish and carries its English inside: nothing may be left without it."""
import ast
import json
import re
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "volstack" / "dashboard.html").read_text(encoding="utf-8")
START = HTML.index('"use strict";')
SCRIPT = HTML[START:HTML.index("</script>", START)]
EN = json.loads(re.search(r'<script type="application/json" id="en">(.*?)</script>', HTML, re.S)[1])
PANEL, SIMULATOR = EN["panel"], EN["simulator"]
# Written the same in both languages, or not words.
SAME = {"PAPER · HAR + STUDENT-T · UP ↔ DOWN", "volstack", "VS", "SPOT", "FAIR UP", "LIVE FEED", "PAPER", "Payoff · Up / Down", "Live",
        "Edge UP", "Edge DOWN", "FAIR-P TORUS", "SPIN —", "p", "UP", "= 1 − T", "( ln(K / S) / s )", "s = c · σ · √((ν − 2) / ν)",
        "x1", "x2", "x3", "x4", "ν · c", "p UP", "p DOWN", "Ask", "Fair", "Edge", "━ EMA 9", "━ EMA 21", "▒ BB 20-2", "┄ K", "■ P&L",
        "k=σ/2 · h=5σ", "PSR", "P(SR≤0)", "SE", "EN"}


def texts(js: str):
    """Every text of a script: (its quote, where it starts, what it says, with {} for each ${…})."""
    inside, found, i = [], [], 0            # inside: the templates and the braces that are open, innermost last
    while i < len(js):
        c = js[i]
        if inside and inside[-1][0] == "`":
            if c == "`":
                found.append(tuple(inside.pop()))
            elif js.startswith("${", i):
                inside[-1][2] += "{}"
                inside.append(["{", i, ""])
                i += 1
            else:
                inside[-1][2] += js[i:i + 2] if c == "\\" else c
                i += c == "\\"
        elif js.startswith("/*", i):
            i = js.index("*/", i) + 1
        elif js.startswith("//", i):
            i = js.index("\n", i)
        elif c in "\"'" or c == "/" and js[i - 1] in "(,=:!&|?[":        # a text, or a regular expression
            j, group = i + 1, False
            while js[j] != c or group:
                group = c == "/" and {"[": True, "]": False}.get(js[j], group)
                j += 1 + (js[j] == "\\")
            if c != "/":
                found.append((c, i, js[i + 1:j]))
            i = j
        elif c in "`{":
            inside.append([c, i, ""])
        elif c == "}":
            inside.pop()
        i += 1
    assert not inside
    return found


TEXTS = texts(SCRIPT)
CALL = re.compile(r"(?<![\w$])_\($"), re.compile(r"(?<![\w$])_$")        # _("…") and _`…`
CALLED = {text for quote, start, text in TEXTS if CALL[quote == "`"].search(SCRIPT, max(0, start - 3), start)}


class Written(HTMLParser):
    """The words the page has before the script runs."""
    def __init__(self):
        super().__init__()
        self.inside, self.words = [], set()

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.inside.append(tag)
        self.words |= {v for k, v in attrs if k in ("aria-label", "title")}

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.inside.pop()

    def handle_data(self, data):
        text = re.sub(r"\s+", " ", data).strip()
        if not self.inside and re.search(r"[A-Za-z]", text):
            self.words.add(text)


page = Written()
page.feed(HTML)


def test_every_text_has_its_english():
    missing = (page.words | CALLED) - set(PANEL) - SAME
    assert not missing, "\n".join(sorted(missing))


def test_no_translation_is_left_over():
    assert not set(PANEL) - page.words - CALLED
    assert not SAME - page.words - CALLED


def test_the_translation_has_the_same_places_for_the_data():
    for es, en in [*PANEL.items(), *SIMULATOR.items()]:
        assert es.count("{}") == en.count("{}"), es


def test_no_text_of_the_script_goes_without_translation():
    """A text that is not passed to _() and has a word that only the Spanish side of the dictionary uses."""
    def words(some):
        return {w for t in some for w in re.findall(r"[a-záéíóúñ]{4,}", re.sub(r"<[^>]*>?", " ", t.lower()))}
    spanish = words(PANEL) - words(PANEL.values())
    names = {"azul", "ambar", "Ver el panel en español"}           # a theme, its saved name, and the way back to Spanish
    found = {t: w for _, _, t in TEXTS if t not in CALLED | names and (w := words([t]) & spanish)}
    assert len(spanish) > 150 and not found, found


def said_by(path: Path):
    """What the simulator writes for the panel: its statuses and its log, with {} where a value goes."""
    def text(node):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return node.value
        if isinstance(node, ast.JoinedStr):
            return "".join(v.value if isinstance(v, ast.Constant) else "{}" for v in node.values)
        if isinstance(node, ast.BinOp):
            left = text(node.left)
            return None if left is None else left + (text(node.right) or "{}")
        if isinstance(node, ast.IfExp):
            return text(node.body)
        return None

    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "say":
            yield text(node.args[0])
        elif isinstance(node, ast.Dict):
            yield from (text(v) for k, v in zip(node.keys, node.values) if isinstance(k, ast.Constant) and k.value == "status")
        elif isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Subscript) and ast.unparse(node.targets[0].slice) == "'status'":
            yield text(node.value)
        elif isinstance(node, ast.Return) and isinstance(node.value, ast.Tuple) and ast.unparse(node.value.elts[0]) == "False":
            yield text(node.value.elts[1])


def test_what_the_simulator_says_has_its_english():
    said = {re.sub(r"^\[\{\}\] ", "", m) for f in ("paper.py", "demo.py") for m in said_by(ROOT / "volstack" / f) if m}
    # The panel writes these three again from their values; an error is already in English.
    own = {m for m in said if re.match(r"COMPRA |LIQUIDADO |nuevo mercado |error: ", m)}
    assert len(own) >= 4 and said - own == {k for k in SIMULATOR if not k.startswith("estimación propia")}
    src = (ROOT / "volstack" / "paper.py").read_text(encoding="utf-8")
    assert set(re.findall(r'"(estimación propia) \(\w+\)"', src)) == {"estimación propia"}
