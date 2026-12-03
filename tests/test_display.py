"""The range-position bar is the main thing the results page shows, so its
geometry is tested like anything else. A marker that falls off the end of the
track, or a band squeezed into a sliver, misinforms as effectively as wrong
prose.
"""
import pytest

from labexplain.classify import classify
from labexplain.display import gauge
from labexplain.extract import extract_raw_results, to_observation
from labexplain.models import (Finding, Observation, RangeSource, RawResult,
                               RefRange, Tier)
from tests.conftest import FIXTURES, NAMES


def make(value, low, high, unit="g/dL"):
    ref = RefRange(low, high, RangeSource.REPORT) if (low, high) != (None, None) else None
    raw = RawResult("Thing", str(value), unit, "")
    obs = Observation("thing", "Thing", "Panel", value, unit, ref, raw)
    return Finding(observation=obs, tier=Tier.IN_RANGE, reason="")


class TestGauge:
    def test_no_range_means_no_bar(self):
        assert gauge(make(11.4, None, None)) is None

    def test_value_inside_sits_between_the_band_edges(self):
        g = gauge(make(14.2, 13.0, 17.0))
        assert g.band_start < g.marker < g.band_end

    def test_value_below_the_floor_sits_left_of_the_band(self):
        g = gauge(make(11.4, 13.0, 17.0))
        assert g.marker < g.band_start

    def test_value_above_the_ceiling_sits_right_of_the_band(self):
        g = gauge(make(5.6, 3.5, 5.1, unit="mmol/L"))
        assert g.marker > g.band_end

    def test_the_band_is_a_readable_width_not_a_sliver(self):
        # A track where the reference range occupies 4% is useless to look at.
        for low, high, value in [(13.0, 17.0, 14.0), (0.4, 4.0, 2.1),
                                 (150.0, 410.0, 244.0), (70.0, 100.0, 92.0)]:
            g = gauge(make(value, low, high))
            assert g.band_width > 25, f"{low}-{high}: band only {g.band_width}% wide"

    @pytest.mark.parametrize("value", [0.1, 6.2, 11.4, 14.0, 17.0, 29.0, 480.0])
    def test_the_marker_is_always_on_the_track(self, value):
        g = gauge(make(value, 13.0, 17.0))
        assert 0 < g.marker < 100, f"{value} -> {g.marker}%"

    def test_an_upper_bound_only_range_starts_at_the_left_edge(self):
        g = gauge(make(214.0, None, 200.0, unit="mg/dL"))
        assert g.band_start == 0 and g.open_low is True and g.open_high is False
        assert g.marker > g.band_end

    def test_a_lower_bound_only_range_runs_off_the_right_edge(self):
        g = gauge(make(38.0, 40.0, None, unit="mg/dL"))
        assert g.band_end == 100 and g.open_high is True and g.open_low is False
        assert g.marker < g.band_start

    def test_the_track_never_starts_below_zero(self):
        # A value close to zero must not imply the scale has negative room.
        g = gauge(make(0.2, 0.4, 1.2, unit="mg/dL"))
        assert g.marker >= 0 and g.band_start > g.marker

    def test_a_single_point_range_does_not_divide_by_zero(self):
        g = gauge(make(5.0, 5.0, 5.0))
        assert 0 <= g.marker <= 100


class TestAgainstRealFixtures:
    def test_every_finding_with_a_range_gets_a_usable_bar(self):
        seen = 0
        for name in NAMES:
            for raw in extract_raw_results(FIXTURES / f"{name}.pdf"):
                obs, err = to_observation(raw)
                if obs is None or obs.ref is None:
                    continue
                g = gauge(classify(obs))
                assert g is not None
                assert 0 <= g.band_start <= g.band_end <= 100
                assert 0 < g.marker < 100, f"{obs.display}: {g.marker}%"
                seen += 1
        assert seen > 15, f"only checked {seen} findings"

    def test_the_bar_agrees_with_the_tier_it_is_drawn_next_to(self):
        # If the classifier says "high" the marker must be right of the band.
        # A disagreement here would be a UI that contradicts its own verdict.
        for name in NAMES:
            for raw in extract_raw_results(FIXTURES / f"{name}.pdf"):
                obs, err = to_observation(raw)
                if obs is None or obs.ref is None:
                    continue
                f = classify(obs)
                g = gauge(f)
                if f.direction == "high":
                    assert g.marker > g.band_end, f.display
                elif f.direction == "low":
                    assert g.marker < g.band_start, f.display
