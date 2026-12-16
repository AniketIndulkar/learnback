from learnback import paths
from learnback.progress import MASTERED_THRESHOLD, ProgressStore, normalize, update_strength


def test_normalize():
    assert normalize("  Certificate Pinning! ") == "certificate-pinning"


def test_alias_dedupe(tmp_path):
    s = ProgressStore(tmp_path / "p.db")
    a = s.upsert_concept("cert-pinning", "Certificate pinning", ["cert pinning"])
    assert s.upsert_concept("certificate-pinning", "Certificate Pinning", []) == a
    assert s.upsert_concept("x", "something else", ["Cert Pinning"]) == a
    assert s.upsert_concept("ocsp", "OCSP", []) == "ocsp"


def test_mastery_progression(tmp_path):
    s = ProgressStore(tmp_path / "p.db")
    s.upsert_concept("ocsp", "OCSP", [])
    s.record_attempt("r", "main", "q1", "ocsp", "correct")
    assert not s.is_mastered("ocsp")
    s.record_attempt("r", "main", "q1", "ocsp", "correct")
    assert s.is_mastered("ocsp")
    s.record_attempt("r", "main", "q1", "ocsp", "missed")
    assert not s.is_mastered("ocsp")


def test_update_strength_rule():
    assert update_strength(0.0, "correct") == 1.0
    assert update_strength(1.0, "partial") == 1.5
    assert update_strength(3.0, "missed") == 0.0
    assert MASTERED_THRESHOLD == 2.0


def test_last_result_and_lazy_home(learn_home):
    s = ProgressStore()
    assert paths.progress_db_path().exists()
    s.record_attempt("r", "main", "q9", None, "partial")
    s.record_attempt("r", "main", "q9", None, "correct")
    assert s.last_result("r", "main", "q9") == "correct" and s.has_attempts("r", "main")
    assert s.last_result("r", "main", "nope") is None and not s.has_attempts("r", "other")


def test_unknown_concept_not_mastered(tmp_path):
    assert ProgressStore(tmp_path / "p.db").is_mastered("never-seen") is False
