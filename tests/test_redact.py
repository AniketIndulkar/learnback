from learnback.redact import DEFAULT_ALLOWED_DOMAINS, RedactConfig, load_config, redact_obj, redact_text

CFG = RedactConfig(set(DEFAULT_ALLOWED_DOMAINS), [])


def test_private_key_block():
    t, r = redact_text("x\n-----BEGIN RSA PRIVATE KEY-----\nMIIabc\n-----END RSA PRIVATE KEY-----\ny", CFG)
    assert "[REDACTED:private_key]" in t and "MIIabc" not in t and r.counts["private_key"] == 1


def test_aws_jwt_bearer_email():
    t, _ = redact_text(
        "AKIAABCDEFGHIJKLMNOP eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.abc Bearer abc.def-1234567890xyz a.b@corp.com", CFG
    )
    for k in ["aws_key", "jwt", "bearer", "email"]:
        assert f"[REDACTED:{k}]" in t


def test_secret_assignment_keeps_name():
    t, _ = redact_text('api_key = "s3cr3tvalue123"', CFG)
    assert t.startswith("api_key") and "s3cr3tvalue123" not in t


def test_high_entropy_token():
    t, _ = redact_text("token Zx9Qp2Lm8Rt4Vb7Nc1Kd5Hf3Jg6Ws0Ye", CFG)
    assert "[REDACTED:high_entropy]" in t


def test_urls_allowlist():
    t, _ = redact_text("see https://developer.android.com/x and https://jira.internal.corp/T-1", CFG)
    assert "developer.android.com/x" in t and "internal.corp" not in t


def test_extra_patterns_and_obj():
    cfg = RedactConfig(set(DEFAULT_ALLOWED_DOMAINS), [r"CUST-\d+"])
    o, r = redact_obj({"a": ["id CUST-991"], "n": 3}, cfg)
    assert o == {"a": ["id [REDACTED:custom]"], "n": 3} and r.counts["custom"] == 1


def test_plain_prose_untouched():
    s = "Pin the intermediate CA because leaf certs rotate every 90 days."
    assert redact_text(s, CFG)[0] == s


def test_load_config_merges_and_tolerates_bad_file(tmp_path):
    (tmp_path / ".learn").mkdir()
    (tmp_path / ".learn" / "config").write_text('{"allowed_domains": ["docs.corp.dev"], "extra_patterns": ["X-\\\\d+"]}')
    cfg = load_config(tmp_path)
    assert "docs.corp.dev" in cfg.allowed_domains and "developer.android.com" in cfg.allowed_domains
    assert cfg.extra_patterns == [r"X-\d+"]
    (tmp_path / ".learn" / "config").write_text("not json")
    assert load_config(tmp_path).allowed_domains == set(DEFAULT_ALLOWED_DOMAINS)


def test_report_summary():
    _, r = redact_text("a.b@corp.com c.d@corp.com", CFG)
    assert r.summary() == "redacted: 2 email"
    assert redact_text("hello", CFG)[1].summary() == "redacted: nothing"
