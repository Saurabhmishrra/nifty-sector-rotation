from config import defaults


def test_sector_map_shape():
    assert len(defaults.SECTORS) == 16
    for name, (ysym, slug) in defaults.SECTORS.items():
        assert isinstance(ysym, str) and ysym
        assert slug.startswith("ind_")
    assert defaults.BENCHMARK_SYMBOL == "^CRSLDX"


def test_weights_sum_to_one():
    assert abs(sum(defaults.WEIGHTS.values()) - 1.0) < 1e-9


def test_windows():
    assert defaults.RRG_WINDOWS == {"short": 10, "medium": 21, "long": 63}
    assert defaults.RANK_WINDOW in defaults.RRG_WINDOWS
