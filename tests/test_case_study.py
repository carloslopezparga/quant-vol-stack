"""The figures of docs/CASE_STUDY.md are the ones in the reports it sums up."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read(name: str) -> str:
    """With the figures written one way: 1.234,5 and 1 234,5 as 1234.5, and a plain minus."""
    text = (ROOT / name).read_text(encoding="utf-8").replace("−", "-").replace("\u00a0", " ").replace("**", "")
    text = re.sub(r"(?<=\d)[ ,](?=\d{3}\b)", "", text)
    return re.sub(r"(?<=\d),(?=\d)", ".", text)


def test_the_figures_are_in_the_reports():
    story, study, check, side = (read(n) for n in ("docs/CASE_STUDY.md", "reports/edge_study.md", "reports/holdout.md",
                                                   "reports/holdout_15m.md"))
    for figure in ("21428", "89-90 %", "3.7 %", "5.1 %", "99 %"):
        assert figure in story.replace("–", "-") and figure in study.replace("–", "-").replace("%/$", " %").replace("  ", " "), figure
    for figure in ("10752", "+10.2 %", "-0.0 %", "[-10, +8]", "+26 %", "0.4716", "0.4757", "+19.3 %", "118"):
        assert figure in story and figure in check, figure
    for figure in ("+24.8 %", "+5.1 %"):
        assert figure in story and figure in side, figure
