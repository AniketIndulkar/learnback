"""Redaction: nothing reaches <repo>/.learn/ without passing through here."""
import json
import math
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

DEFAULT_ALLOWED_DOMAINS = frozenset({
    "developer.android.com", "source.android.com", "datatracker.ietf.org", "www.rfc-editor.org",
    "rfc-editor.org", "owasp.org", "cheatsheetseries.owasp.org", "docs.oracle.com", "kotlinlang.org",
    "docs.python.org", "developer.mozilla.org",
})

_NOT_PLACEHOLDER = r"(?!\[REDACTED)"
_PATTERNS: list[tuple[str, re.Pattern]] = [
    ("private_key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----", re.S)),
    ("aws_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("jwt", re.compile(r"\beyJ[\w-]+\.[\w-]+\.[\w-]+")),
    ("bearer", re.compile(r"\bBearer\s+" + _NOT_PLACEHOLDER + r"\S+")),
]
_SECRET_ASSIGNMENT = re.compile(
    r"(?i)\b(\w*(?:key|secret|token|password|passwd)\w*)(\s*[:=]\s*[\"']?)" + _NOT_PLACEHOLDER + r"([^\s\"']{6,})"
)
_EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b")
_URL = re.compile(r"https?://[^\s)\"'<>\]]+")
_TOKEN = re.compile(r"[A-Za-z0-9+/_=-]{32,}")
_ENTROPY_MIN = 4.0


@dataclass
class RedactConfig:
    allowed_domains: set[str]
    extra_patterns: list[str]


@dataclass
class RedactionReport:
    counts: dict[str, int] = field(default_factory=dict)

    def add(self, kind: str, n: int = 1) -> None:
        if n:
            self.counts[kind] = self.counts.get(kind, 0) + n

    def merge(self, other: "RedactionReport") -> None:
        for kind, n in other.counts.items():
            self.add(kind, n)

    def summary(self) -> str:
        if not self.counts:
            return "redacted: nothing"
        items = sorted(self.counts.items(), key=lambda kv: (-kv[1], kv[0]))
        return "redacted: " + ", ".join(f"{n} {kind}" for kind, n in items)


def load_config(root: Path) -> RedactConfig:
    allowed, extra = set(DEFAULT_ALLOWED_DOMAINS), []
    try:
        data = json.loads((Path(root) / ".learn" / "config").read_text())
        allowed |= {str(d).lower() for d in data.get("allowed_domains") or []}
        extra = [str(p) for p in data.get("extra_patterns") or []]
    except (OSError, ValueError, AttributeError):
        pass
    return RedactConfig(allowed, extra)


def _placeholder(kind: str) -> str:
    return f"[REDACTED:{kind}]"


def _entropy(s: str) -> float:
    counts = Counter(s)
    return -sum(c / len(s) * math.log2(c / len(s)) for c in counts.values())


def _host_allowed(url: str, allowed: set[str]) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return any(host == d or host.endswith("." + d) for d in allowed)


def redact_text(text: str, cfg: RedactConfig) -> tuple[str, RedactionReport]:
    report = RedactionReport()
    for kind, pattern in _PATTERNS:
        text, n = pattern.subn(_placeholder(kind), text)
        report.add(kind, n)

    text, n = _SECRET_ASSIGNMENT.subn(lambda m: m.group(1) + m.group(2) + _placeholder("secret_assignment"), text)
    report.add("secret_assignment", n)

    text, n = _EMAIL.subn(_placeholder("email"), text)
    report.add("email", n)

    def _url(m: re.Match) -> str:
        if _host_allowed(m.group(0), cfg.allowed_domains):
            return m.group(0)
        report.add("url")
        return _placeholder("url")

    text = _URL.sub(_url, text)

    for raw in cfg.extra_patterns:
        try:
            text, n = re.subn(raw, _placeholder("custom"), text)
        except re.error:
            continue
        report.add("custom", n)

    def _token(m: re.Match) -> str:
        tok = m.group(0)
        if "REDACTED" in tok or _entropy(tok) <= _ENTROPY_MIN:
            return tok
        report.add("high_entropy")
        return _placeholder("high_entropy")

    text = _TOKEN.sub(_token, text)
    return text, report


def redact_obj(obj: Any, cfg: RedactConfig) -> tuple[Any, RedactionReport]:
    report = RedactionReport()

    def walk(o: Any) -> Any:
        if isinstance(o, str):
            out, r = redact_text(o, cfg)
            report.merge(r)
            return out
        if isinstance(o, dict):
            return {k: walk(v) for k, v in o.items()}
        if isinstance(o, list):
            return [walk(v) for v in o]
        return o

    return walk(obj), report
