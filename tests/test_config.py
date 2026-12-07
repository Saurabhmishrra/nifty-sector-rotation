from config import defaults


def test_sector_map_shape():
    assert len(defaults.SECTORS) == 16
    for name, (ysym, slug) in defaults.SECTORS.items():
        assert isinstance(ysym, str) and ysym
        assert slug.startswith("ind_")
    assert defaults.BENCHMARK_SYMBOL == "^CRSLDX"


def test_registry_keeps_validated_core_separate_from_themes():
    assert tuple(defaults.SECTORS) == defaults.UNIVERSE_KEYS["core"]
    assert tuple(defaults.THEMES) == defaults.UNIVERSE_KEYS["themes"]
    assert set(defaults.THEMES) == {"DEFENCE", "ENERGY", "INFRA"}
    assert set(defaults.INDICES) == set(defaults.INDEX_REGISTRY)

    defence = defaults.INDEX_REGISTRY["DEFENCE"]
    assert defence.official_name == "Nifty India Defence"
    assert defence.constituents_slug == "ind_niftyindiadefence_list"
    assert defence.category == "theme"


def test_unknown_universe_is_refused():
    import pytest

    with pytest.raises(ValueError, match="unknown universe"):
        defaults.universe_indices("everything")


def test_weights_sum_to_one():
    assert abs(sum(defaults.WEIGHTS.values()) - 1.0) < 1e-9


def test_windows():
    assert defaults.RRG_WINDOWS == {"short": 10, "medium": 21, "long": 63}
    assert defaults.RANK_WINDOW in defaults.RRG_WINDOWS
