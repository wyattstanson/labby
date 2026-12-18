from datetime import date

import pytest

from labexplain.patient import parse_date, read_patient

TODAY = date(2026, 12, 18)


@pytest.mark.parametrize("line,age,sex", [
    ("Age/Sex: 34 Y / M", 34, "male"),
    ("Age / Gender : 45 Years / Female", 45, "female"),
    ("Patient ID 5521   28 Yrs/F", 28, "female"),
    ("Sex/Age : Female / 61 Y", 61, "female"),
    ("Age : 52 Years   Sex : Male", 52, "male"),
    ("Gender: F   Age: 7 Y", 7, "female"),
])
def test_age_and_sex(line, age, sex):
    p = read_patient([line], TODAY)
    assert (p.age, p.sex) == (age, sex)


def test_months_are_not_years():
    p = read_patient(["Age/Sex: 8 Months / F"], TODAY)
    assert p.is_minor and p.age < 1


def test_nothing_is_invented_when_the_header_is_silent():
    p = read_patient(["Sunrise Diagnostics", "COMPLETE BLOOD COUNT"], TODAY)
    assert (p.age, p.sex, p.date) == (None, None, None)
    assert p.is_minor is False


@pytest.mark.parametrize("text,want", [
    ("02/12/2026", date(2026, 12, 2)),          # day first, as India writes it
    ("03/14/2026", date(2026, 3, 14)),          # can only be month first
    ("02-Dec-2026 09:14", date(2026, 12, 2)),
    ("2 December 2026", date(2026, 12, 2)),
    ("Dec 2, 2026", date(2026, 12, 2)),
    ("2026-12-02T09:14", date(2026, 12, 2)),
    ("02/12/26", date(2026, 12, 2)),
    ("31/02/2026", None), ("01/01/2031", None), ("01/01/1970", None),
    ("no date here", None),
])
def test_dates(text, want):
    assert parse_date(text, TODAY) == want


def test_the_day_blood_was_drawn_beats_the_day_it_was_printed():
    lines = ["Reported On : 05/12/2026", "Registered On : 03/12/2026",
             "Collected On : 02/12/2026"]
    assert read_patient(lines, TODAY).date == date(2026, 12, 2)


def test_reference_tables_do_not_describe_the_patient():
    p = read_patient([""] * 40 + ["Sex: Male  Age: 5 Y"], TODAY)
    assert p.sex is None and p.age is None


def test_the_name_is_never_kept():
    p = read_patient(["Patient: A. Sharma   Age/Sex: 34 Y / M"], TODAY)
    assert "Sharma" not in repr(p)
