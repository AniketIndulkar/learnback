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
_SECRETISH = r"(?=[^\s\"']*[0-9A-Z])"  # value has a digit or capital: plain lowercase words are prose
_PATTERNS: list[tuple[str, re.Pattern]] = [
    ("private_key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----", re.S)),
    ("aws_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("jwt", re.compile(r"\beyJ[\w-]+\.[\w-]+\.[\w-]+")),
    ("bearer", re.compile(r"\bBearer\s+" + _NOT_PLACEHOLDER + r"(?=[\w.~+/=-]*[\d.~+/=-])[\w.~+/=-]{16,}")),
]
_CREDENTIAL_URL = re.compile(r"\b([a-zA-Z][a-zA-Z0-9+.-]*://)[^/\s:@]+:[^@\s/]+@")
_VALUE_AFTER: list[tuple[str, re.Pattern]] = [
    ("secret_assignment", re.compile(
        r"\b(\w*(?i:key|secret|token|password|passwd)\w*)(\s*[:=]\s*[\"']?)" + _NOT_PLACEHOLDER + _SECRETISH
        + r"([^\s\"']{6,})")),
    ("password", re.compile(r"\b((?i:password|passwd|pwd))(\s+)" + _NOT_PLACEHOLDER + _SECRETISH + r"([^\s\"']{4,})")),
    ("password", re.compile(r"(\s)(-p)" + _SECRETISH + r"(\S{4,})")),
    ("dob", re.compile(r"\b((?i:dob|d\.o\.b\.|date of birth|born(?: on)?))([:\s]+)(\d{1,4}[-/.]\d{1,2}[-/.]\d{1,4})")),
    ("passport", re.compile(r"\b((?i:passport)(?:\s*(?i:no|number|#))?)([:\s#.]+)([A-Z0-9]{6,9})\b")),
]
_CARD = re.compile(r"\b(?:\d[ -]?){12,18}\d\b")
_IBAN = re.compile(r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){2,7}(?: ?[A-Z0-9]{1,4})?\b")
_NI = re.compile(r"\b[A-Z]{2} ?\d{2} ?\d{2} ?\d{2} ?[A-D]\b")
_PHONE = re.compile(r"\+\d{1,3}(?:[\s-]?\d){8,12}\b")
_EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)*\.[A-Za-z]{2,}\b")
_URL = re.compile(r"\b[a-zA-Z][a-zA-Z0-9+.-]*://[^\s)\"'<>\]]+")
_HEX = re.compile(r"\b[0-9a-fA-F]{32,}\b")
_GIT_SHA_LEN = 40
_TOKEN = re.compile(r"[A-Za-z0-9+/_=-]{32,}")
_ENTROPY_MIN = 4.0
_SEGMENT_MIN = 20


_PATH_END = r"(?![\w-]|\.\w)"  # so /repo does not match inside /repo-other or /repo.bak
# Any user's home folder. http(s) URLs are matched first and left alone: /home/ is common in web paths.
_ANY_HOME = re.compile(
    r"(?P<keep>https?://\S+)"
    r"|(?<![\w.~/-])(?:/Users/[^/\s\"'`:;,)]+|/home/[^/\s\"'`:;,)]+(?=/))"
    r"|\b[A-Za-z]:\\+Users\\+[^\\\s\"'`:;,)]+"
)


def _luhn_ok(digits: str) -> bool:
    total = 0
    for i, ch in enumerate(reversed(digits)):
        d = int(ch)
        if i % 2:
            d = d * 2 - 9 if d > 4 else d * 2
        total += d
    return total % 10 == 0


def _iban_ok(raw: str) -> bool:
    s = raw.replace(" ", "")
    if not 15 <= len(s) <= 34:
        return False
    rearranged = s[4:] + s[:4]
    try:
        return int("".join(str(int(c, 36)) for c in rearranged)) % 97 == 1
    except ValueError:
        return False


def _looks_secret(tok: str) -> bool:
    return (len(tok) >= _SEGMENT_MIN and any(c.isdigit() for c in tok) and any(c.isupper() for c in tok)
            and any(c.islower() for c in tok) and _entropy(tok) > _ENTROPY_MIN)


@dataclass
class RedactConfig:
    allowed_domains: set[str]
    extra_patterns: list[str]
    root: Path | None = None  # repo root: absolute paths inside it are made relative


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
    return RedactConfig(allowed, extra, Path(root).resolve())


def _placeholder(kind: str) -> str:
    return f"[REDACTED:{kind}]"


def _entropy(s: str) -> float:
    counts = Counter(s)
    return -sum(c / len(s) * math.log2(c / len(s)) for c in counts.values())


def _host_allowed(url: str, allowed: set[str]) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return any(host == d or host.endswith("." + d) for d in allowed)


def _strip_local_paths(text: str, root: Path | None, report: RedactionReport) -> str:
    """Repo paths become relative; home folders become ~. Both would reveal the username."""
    if root:
        prefix = re.escape(str(root))
        text = re.sub(prefix + r"/(?=[\w.@-])", "", text)
        text = re.sub(prefix + _PATH_END, ".", text)

    home = Path.home()
    if len(home.parts) > 2:  # skip /root and /, which name nobody and would over-match
        text, n = re.subn(re.escape(str(home)) + _PATH_END, "~", text)
        report.add("home_path", n)

    def to_tilde(m: re.Match) -> str:
        if m.group("keep"):
            return m.group(0)
        report.add("home_path")
        return "~"

    return _ANY_HOME.sub(to_tilde, text)


def redact_text(text: str, cfg: RedactConfig) -> tuple[str, RedactionReport]:
    report = RedactionReport()
    text = _strip_local_paths(text, cfg.root, report)

    def sub(kind: str, pattern: re.Pattern, repl, t: str) -> str:
        t, n = pattern.subn(repl, t)
        report.add(kind, n)
        return t

    for kind, pattern in _PATTERNS:
        text = sub(kind, pattern, _placeholder(kind), text)
    for kind, pattern in _VALUE_AFTER:
        text = sub(kind, pattern, lambda m, k=kind: m.group(1) + m.group(2) + _placeholder(k), text)

    def _checked(kind: str, ok):
        def repl(m: re.Match) -> str:
            if not ok(m.group(0)):
                return m.group(0)
            report.add(kind)
            return _placeholder(kind)
        return repl

    text = _CARD.sub(_checked("card", lambda v: 13 <= len(re.sub(r"\D", "", v)) <= 19
                              and _luhn_ok(re.sub(r"\D", "", v))), text)
    text = _IBAN.sub(_checked("iban", _iban_ok), text)
    text = sub("national_insurance", _NI, _placeholder("national_insurance"), text)
    text = sub("phone", _PHONE, _placeholder("phone"), text)
    text = sub("email", _EMAIL, _placeholder("email"), text)

    def _url_allowed(url: str) -> bool:
        return url.lower().startswith(("http://", "https://")) and _host_allowed(url, cfg.allowed_domains)

    text = _URL.sub(_checked("url", lambda u: not _url_allowed(u)), text)
    text = sub("credentials", _CREDENTIAL_URL, lambda m: m.group(1) + _placeholder("credentials") + "@", text)

    for raw in cfg.extra_patterns:
        try:
            text, n = re.subn(raw, _placeholder("custom"), text)
        except re.error:
            continue
        report.add("custom", n)

    text = _HEX.sub(_checked("hex_secret", lambda h: len(h) != _GIT_SHA_LEN), text)

    def _token_secret(tok: str) -> bool:
        if "REDACTED" in tok:
            return False
        return any(_looks_secret(seg) for seg in tok.split("/")) if "/" in tok else _looks_secret(tok)

    text = _TOKEN.sub(_checked("high_entropy", _token_secret), text)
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
