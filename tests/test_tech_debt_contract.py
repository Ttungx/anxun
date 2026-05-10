from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def _section(text: str, title: str) -> str:
    start = text.index(title)
    next_heading = text.find("\n## ", start + len(title))
    return text[start:] if next_heading == -1 else text[start:next_heading]


def test_td_015_final_risk_consistency_debt_is_closed():
    text = (ROOT / "docs/exec-plans/tech-debt.md").read_text(encoding="utf-8")

    pending = _section(text, "## 待处理债务")
    resolved = _section(text, "## 已解决债务")

    assert "TD-015" not in pending
    assert "TD-015" in resolved
    assert "latest report" in resolved.lower()
