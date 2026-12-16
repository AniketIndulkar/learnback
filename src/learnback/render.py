"""Deterministic packet.json -> packet.md. Never renders question answers."""


def _cell(s: str) -> str:
    return str(s).replace("|", "\\|").replace("\n", " ")


def _resource(r: dict) -> str:
    title = r.get("title", "")
    if r.get("url"):
        return f"[{title}]({r['url']})"
    if r.get("pointer"):
        return f"{title} (`{r['pointer']}`)"
    return title


def render_markdown(packet: dict) -> str:
    meta = packet.get("meta", {})
    out = [f"# {meta.get('slug', 'packet')}", ""]
    out.append(f"branch `{meta.get('branch', '')}` · commit `{str(meta.get('commit_sha', ''))[:7]}` · "
               f"generated {str(meta.get('generated_at', ''))[:10]}")
    out += ["", "## Concepts", ""]
    for c in packet.get("concepts", []):
        out.append(f"### {c.get('name', '')}")
        out += ["", c.get("explanation", ""), "", f"**Why this change needs it:** {c.get('why_needed', '')}"]
        res = c.get("resources", [])
        if res:
            out += ["", "Resources:"] + [f"- {_resource(r)}" for r in res]
        out.append("")
    out += ["## End-to-end path", ""]
    for i, s in enumerate(packet.get("codebase_path", []), 1):
        files = ", ".join(f"`{f}`" for f in s.get("files", []))
        out.append(f"{i}. **{s.get('step', '')}** — {s.get('role', '')}" + (f" ({files})" if files else ""))
    out += ["", "## Decisions", ""]
    for d in packet.get("decisions", []):
        out += [f"### {d.get('choice', '')}", "", d.get("why", ""), "", "| Alternative | Cost |", "|---|---|"]
        out += [f"| {_cell(a.get('option', ''))} | {_cell(a.get('cost', ''))} |" for a in d.get("alternatives", [])]
        out.append("")
    n = len(packet.get("questions", []))
    out += ["## Walkthrough", "", f"{n} questions — run `/learn-walk` to test your understanding.", ""]
    return "\n".join(out)
