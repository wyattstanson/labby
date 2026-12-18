from datetime import date

import pytest

from labexplain.chart import chart, nice_ticks
from labexplain.models import RawResult
from labexplain.patient import Patient
from labexplain.pipeline import build_report
from labexplain.sample import sample_history
from labexplain.trends import compare


def rep(when, *rows, age=34, sex="male"):
    return build_report(f"r{when}", [RawResult(*r) for r in rows],
                        patient=Patient(age, sex, when))


def hb(v):
    return ("Haemoglobin", str(v), "g/dL", "13.0 - 17.0")


JAN, JUN, DEC = date(2026, 1, 5), date(2026, 6, 5), date(2026, 12, 5)


def test_reports_are_put_in_date_order_not_upload_order():
    c = compare([rep(DEC, hb(12)), rep(JAN, hb(14))])
    assert [p.value for p in c.series[0].points] == [14, 12]


@pytest.mark.parametrize("a,b,verdict", [
    (14.0, 14.6, "normal"), (14.0, 12.6, "more"), (14.0, 14.0, "normal")])
def test_ordinary_wobble_is_not_called_a_change(a, b, verdict):
    assert compare([rep(JAN, hb(a)), rep(DEC, hb(b))]).series[0].verdict == verdict


def test_small_steps_that_add_up_are_noticed():
    c = compare([rep(JAN, hb(15.0)), rep(JUN, hb(14.2)), rep(DEC, hb(13.4))])
    s = c.series[0]
    assert s.verdict == "more" and "Across all 3 reports" in s.text


def test_a_test_without_published_variation_is_not_judged():
    rows = lambda v: ("Neutrophils", str(v), "%", "40 - 75")
    s = compare([rep(JAN, rows(50)), rep(DEC, rows(70))]).series[0]
    assert s.verdict == "unknown" and "no published figure" in s.text


def test_units_are_lined_up_before_comparing():
    c = compare([rep(JAN, ("Platelet Count", "2.5", "lakhs/cumm", "1.5 - 4.1")),
                 rep(DEC, ("Platelet Count", "250", "10^3/uL", "150 - 410"))])
    assert c.series[0].change == pytest.approx(0)


def test_two_different_people_raise_a_warning():
    a = rep(JAN, hb(14), age=34, sex="male")
    assert compare([a, rep(DEC, hb(12), age=61, sex="male")]).warnings
    assert compare([a, rep(DEC, hb(12), age=34, sex="female")]).warnings
    assert compare([a, rep(DEC, hb(12), age=35, sex="male")]).warnings == []


def test_missing_and_repeated_dates_are_said_out_loud():
    assert "no date" in compare([rep(None, hb(14)), rep(DEC, hb(12))]).warnings[0]
    assert "same date" in compare([rep(DEC, hb(14)), rep(DEC, hb(12))]).warnings[0]


def test_the_sample_history_has_both_kinds_of_change():
    c = compare(sample_history())
    assert {"more", "normal"} <= {s.verdict for s in c.series}
    assert "Vitamin B12" in c.once


class TestChart:
    @pytest.mark.parametrize("width", [560, 320])
    def test_everything_stays_inside_the_plot(self, width):
        for s in compare(sample_history()).series:
            ch = chart(s, width)
            assert ch.width == width
            for d in ch.dots:
                assert ch.left <= d.x <= ch.right and ch.top <= d.y <= ch.bottom
            for lim in ch.limits:
                assert ch.top <= lim.y <= ch.bottom
            if ch.band_top is not None:
                assert ch.top <= ch.band_top
                assert ch.band_top + ch.band_height <= ch.bottom + 0.1

    def test_distance_on_the_axis_follows_the_calendar(self):
        s = compare([rep(JAN, hb(14)), rep(date(2026, 2, 5), hb(13.5)), rep(DEC, hb(13))]).series[0]
        a, b, c = chart(s).dots
        assert (b.x - a.x) * 5 < (c.x - b.x)

    def test_ordinary_variation_never_fills_the_plot(self):
        """The picture must not shout what the sentence denies."""
        for s in compare(sample_history()).series:
            if s.verdict == "normal":
                ys = [d.y for d in chart(s).dots]
                assert max(ys) - min(ys) <= 0.75 * (chart(s).bottom - chart(s).top), s.code

    @pytest.mark.parametrize("width", [560, 320])
    def test_limit_labels_stay_off_the_line(self, width):
        for s in compare(sample_history()).series:
            ch = chart(s, width)
            for lim in ch.limits:
                x0 = lim.label_x if lim.anchor == "start" else lim.label_x - 100
                for d in ch.dots:
                    on = x0 - 6 <= d.x <= x0 + 106 and abs(d.y - (lim.label_y - 4)) < 11
                    assert not on, (s.code, lim.label)

    def test_a_flat_series_still_draws(self):
        assert chart(compare([rep(JAN, hb(14)), rep(DEC, hb(14))]).series[0]).dots

    @pytest.mark.parametrize("lo,hi", [(0.001, 0.004), (3, 3), (12, 17), (0, 240000)])
    def test_ticks_cover_the_data_and_stay_few(self, lo, hi):
        t = nice_ticks(lo, hi)
        assert t[0] <= lo and t[-1] >= hi and 2 <= len(t) <= 8
