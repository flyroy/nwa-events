from nwa.geo import lookup


def test_geo():
    assert lookup("Rogers") == ("nwa", 0)
    assert lookup("Fayetteville, AR")[0] == "nwa"
    assert lookup("Tulsa")[0] == "far"
    assert lookup("Little Rock") is None
    assert lookup(None) is None


def test_geo_case_and_punctuation():
    assert lookup("  bentonville ")[0] == "nwa"
    assert lookup("Eureka Springs, Arkansas")[0] == "far"


def test_geo_common_misspellings():
    # Rogers-Lowell Chamber listings spell it this way (29 Dec 2026)
    assert lookup("Benonville") == lookup("Bentonville")
