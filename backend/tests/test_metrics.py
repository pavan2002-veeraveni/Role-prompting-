from app.domain.metrics import JARGON_LIST_VERSION, compute_text_metrics, count_syllables


def test_count_syllables_edge_cases():
    assert count_syllables("") == 0
    assert count_syllables("123!") == 0
    assert count_syllables("cat") == 1
    assert count_syllables("the") == 1
    assert count_syllables("cake") == 1  # trailing silent e
    assert count_syllables("make") == 1
    assert count_syllables("table") == 1
    assert count_syllables("telemetry") >= 3
    assert count_syllables("orchestration") >= 3


def test_compute_text_metrics_short_text():
    metrics = compute_text_metrics("Too short.")
    assert metrics["word_count"] == 2
    assert metrics["sentence_count"] == 1
    assert metrics["reading_level_fk"] is None
    assert "too short" in metrics["reading_level_note"].lower()
    assert metrics["jargon_list_version"] == JARGON_LIST_VERSION
    assert metrics["jargon_count"] == 0
    assert metrics["jargon_terms_found"] == {}


def test_compute_text_metrics_standard_text_and_jargon_hits():
    text = (
        "Telemetry and schema checks validate orchestration reliability. "
        "Telemetry also captures latency and SLA compliance with clear mitigation steps. "
        "This sentence ensures we exceed ten words easily."
    )
    metrics = compute_text_metrics(text)
    assert metrics["word_count"] >= 20
    assert metrics["sentence_count"] == 3
    assert isinstance(metrics["reading_level_fk"], float)
    assert metrics["jargon_list_version"] == "1.0"
    assert metrics["jargon_terms_found"]["telemetry"] == 2
    assert metrics["jargon_terms_found"]["schema"] == 1
    assert metrics["jargon_terms_found"]["orchestration"] == 1
    assert metrics["jargon_terms_found"]["latency"] == 1
    assert metrics["jargon_terms_found"]["sla"] == 1
    assert metrics["jargon_terms_found"]["mitigation"] == 1
    assert metrics["jargon_count"] == sum(metrics["jargon_terms_found"].values())


def test_jargon_matching_respects_word_boundaries():
    text = "The island is calm and clear with no technical terms present here at all."
    metrics = compute_text_metrics(text)
    # "island" contains "sla" as a substring — must NOT match
    assert "sla" not in metrics["jargon_terms_found"]
    assert metrics["jargon_count"] == 0
