import re
from html import escape
from typing import Any


def _inline(value: object) -> str:
    text = escape(" ".join(str(value).split()), quote=False)
    return re.sub(r"([\\`*_\[\]()#!|~])", r"\\\1", text)


def render_markdown(filename: str, audit: dict[str, Any]) -> str:
    value = audit["contract_value"]
    contract_value = (
        f"{value['amount']:,.2f} {value['currency']}" if value else "Unknown"
    )
    parties = ", ".join(map(_inline, audit["parties"])) or "Unknown"
    lines = [
        "# Contract audit",
        "",
        f"- **Document**: {_inline(filename)}",
        f"- **Contract type**: {_inline(audit['contract_type'])}",
        f"- **Parties**: {parties}",
        f"- **Expiration date**: {_inline(audit['expiration_date'] or 'Unknown')}",
        f"- **Contract value**: {_inline(contract_value)}",
        f"- **Health score**: {audit['health_score']}/100",
        f"- **Risk level**: {_inline(audit['risk_level'])}",
        "",
        "## Risky clauses",
        "",
    ]
    clauses = audit["risky_clauses"]
    if not clauses:
        lines.append("No risky clauses identified.")
    for clause in clauses:
        lines.extend(
            [
                f"### {_inline(clause['title'])} ({_inline(clause['risk_level'])})",
                "",
                f"> {_inline(clause['quote'])}",
                "",
                f"**Impact**: {_inline(clause['impact'])}",
                "",
                f"**Suggested wording**: {_inline(clause['suggested_wording'])}",
                "",
            ]
        )
    return "\n".join(lines).rstrip() + "\n"
