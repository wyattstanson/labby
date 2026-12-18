"""The sample is shown to every visitor, so it must be what the real pipeline
produces, not a hand-picked set of results.
"""
from labexplain.classify import classify
from labexplain.extract import to_observation
from labexplain.models import Tier
from labexplain.sample import SAMPLE_ROWS, sample_report


def test_every_sample_row_is_read_or_reported():
    r = sample_report()
    assert len(r.findings) + len(r.skipped) == len(SAMPLE_ROWS)


def test_sample_tiers_come_from_the_classifier():
    r = sample_report()
    by_code = {f.code: f for f in r.findings}
    for raw in SAMPLE_ROWS:
        obs, _ = to_observation(raw)
        if obs is not None:
            assert by_code[obs.code].tier is classify(obs).tier


def test_sample_shows_each_kind_of_result():
    tiers = {f.tier for f in sample_report().findings}
    assert {Tier.IN_RANGE, Tier.OUT_OF_RANGE} <= tiers
    assert any(f.band_label for f in sample_report().findings)


def test_sample_includes_a_row_we_cannot_explain():
    r = sample_report()
    assert [raw.label for raw, _ in r.skipped] == ["Reticulocyte Hb Equivalent"]


def test_sample_has_no_critical_value():
    # The landing page must never greet a visitor with an emergency banner.
    assert not sample_report().has_critical
