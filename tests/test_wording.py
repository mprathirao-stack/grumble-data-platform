"""The site and the docs stay neutral, as in a news report (docs/decisions.md, D63): no sentence
states as fact what a complaint or an action only claims."""

import re

import pytest

from grumble import patterns, themes
from grumble.sample import ROOT

LOADED = re.compile(
    r"wrongdoing|treats? \w+ badly|breaks? the law|laws broken|did (any|some)thing wrong"
    r"|worst (compan|bank|lender)|most complained|illegal fees|scammers?\b|bad actors?"
    r"|almost never answer|falsely good|law was broken|misconduct|lending schemes"
    r"|complaints against (a|the|any) compan|how (well )?(a|the) company treats",
    re.IGNORECASE,
)
# records that keep the words they were written with
RECORDS = {"decisions.md"}
PAGES = [
    ROOT / "README.md",
    ROOT / "notebooks" / "findings.py",
    ROOT / "src" / "grumble" / "quality.py",
    *(p for p in sorted((ROOT / "docs").glob("*.md")) if p.name not in RECORDS),
    *sorted((ROOT / "web" / "src").rglob("*.tsx")),
    *sorted((ROOT / "web" / "src" / "lib").glob("*.ts")),
]


@pytest.mark.parametrize("path", PAGES, ids=lambda p: str(p.relative_to(ROOT)))
def test_no_page_states_fault_as_fact(path):
    text = " ".join(path.read_text().split())  # a phrase can run over a line break
    assert not LOADED.findall(text), [m.group() for m in LOADED.finditer(text)]


def test_labels_name_the_subject_and_not_the_fault():
    labels = [*patterns.NAMES.values(), *themes.CODEBOOK]
    assert [x for x in labels if re.search(r"illegal|abuse|scams|deceptive|wrongly", x, re.I)] == []
