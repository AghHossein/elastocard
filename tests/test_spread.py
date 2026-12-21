"""Single-mode data: spread of comparable models in the untested modes (Treloar's natural rubber)."""
import json

import numpy as np
import pytest

from elastocard import fit_and_select, mode_spread
from elastocard.fit import TestCurve
from elastocard.library import load_entry
from elastocard.spread import COMPARE_MODELS, _range_at


def treloar(*modes):
    return [TestCurve(t["mode"], t["stretch"], t["stress"], stress_unit="MPa")
            for t in load_entry("natural-rubber-treloar-1944")["tests"] if t["mode"] in modes]


def test_uniaxial_only_shows_a_large_spread():
    s = mode_spread(treloar("uniaxial"))
    eb = next(r for r in s.headline if r.mode == "equibiaxial")
    assert eb.stretch == 1.5 and eb.low < 0.40 and eb.high > 5.0
    measured = np.interp(1.5, *[getattr(treloar("equibiaxial")[0], k) for k in ("stretch", "stress")])
    assert eb.low < measured < eb.high
    assert s.extra_test == "equibiaxial"
    text = s.lines()
    assert text[1].startswith("equibiaxial at stretch 1.5: 0.36 to 5.3 MPa depending on the model")
    assert text[2].startswith("pure shear at stretch 1.5:") and "compression to stretch 0.44" in text[3]


def test_only_models_that_fit_and_are_stable_count():
    s = mode_spread(treloar("uniaxial"))
    best = min(s.models.values())
    assert all(e <= max(2 * best, best + 0.02) for e in s.models.values())
    assert "mooney_rivlin2" not in s.models and "neo_hookean" not in s.models  # 9 % and 12 % error


def test_an_unstable_comparable_model_is_named_and_decides_the_extra_test():
    from elastocard.io import load_csv
    from pathlib import Path

    s = mode_spread(load_csv(Path(__file__).parents[1] / "examples/data/dragon_skin_30_tension.csv", "uniaxial"))
    eb = next(r for r in s.headline if r.mode == "equibiaxial")
    assert "ogden2" in eb.unstable and s.extra_test == "equibiaxial"
    assert "unstable there" in s.lines()[1]


def test_a_mode_where_too_few_models_are_stable_is_still_reported():
    from elastocard import fit
    from elastocard.spread import ModeSpread

    r = _range_at([fit(treloar("uniaxial"), "mooney_rivlin3")], "equibiaxial", 1.5)
    assert r.low is None and r.ratio == float("inf") and r.unstable == ["mooney_rivlin3"]
    s = ModeSpread("uniaxial", {"mooney_rivlin3": 0.03, "yeoh": 0.02}, [r], [], "equibiaxial")
    assert "no range, mooney_rivlin3 unstable there" in s.lines()[1]
    json.dumps(s.to_dict(), allow_nan=False)


def test_equibiaxial_data_leave_little_open():
    s = mode_spread(treloar("equibiaxial"))
    assert max(r.ratio for r in s.headline) < 1.3


@pytest.mark.parametrize("modes", [("uniaxial", "equibiaxial"), ("uniaxial", "equibiaxial", "pure_shear")])
def test_no_warning_with_more_than_one_mode(modes):
    assert mode_spread(treloar(*modes)) is None


def test_all_three_modes_no_spread_in_the_selection():
    sel = fit_and_select(treloar("uniaxial", "equibiaxial", "pure_shear"), ["yeoh", "ogden1", "ogden2"])
    assert sel.mode_spread is None and sel.to_dict()["mode_spread"] is None


def test_the_suggested_test_narrows_the_spread():
    before = {r.mode: r.ratio for r in mode_spread(treloar("uniaxial")).headline}
    res = fit_and_select(treloar("uniaxial", "equibiaxial"), COMPARE_MODELS).results
    from elastocard.fit import mean_rms

    best = mean_rms(res[0])
    ok = [r for r in res if mean_rms(r) <= max(2 * best, best + 0.02)]
    for mode in before:
        assert _range_at(ok, mode, 1.5).ratio < 1.5 < before[mode]


def test_compression_data_are_compared_in_compression():
    lam = np.linspace(0.95, 0.5, 12)
    s = mode_spread(TestCurve("uniaxial", lam, 0.4 * (lam - lam**-2)))
    assert s.headline and all(r.stretch == pytest.approx(2 / 3) and r.high < 0 for r in s.headline)


def test_same_numbers_in_library_cli_and_mcp(tmp_path, capsys):
    from elastocard import cli, mcp_server as S

    c = treloar("uniaxial")[0]
    want = mode_spread([c]).to_dict()["headline"]
    f = tmp_path / "u.csv"
    f.write_text("stretch,nominal_stress_MPa\n" + "\n".join(f"{float(x)!r},{float(y)!r}" for x, y in zip(c.stretch, c.stress)), encoding="utf-8")
    cli._main(["fit", f"uniaxial:{f}", "-m", "yeoh", "--json"])
    got = [json.loads(capsys.readouterr().out)[0]["mode_spread"]["headline"]]
    cli._main(["fit", f"uniaxial:{f}"])
    assert "equibiaxial at stretch 1.5: 0.36 to 5.3 MPa" in capsys.readouterr().out
    d = [{"mode": "uniaxial", "stretch": c.stretch.tolist(), "stress": c.stress.tolist(), "stress_unit": "MPa"}]
    for model in ("auto", "yeoh"):
        out = S.fit_curves(d, model=model)
        assert any("equibiaxial at stretch 1.5" in w for w in out["warnings"])
        json.dumps(out, allow_nan=False)
        got.append(out["mode_spread"]["headline"])
    from elastocard.hosted import HOSTED_AUTO_MODELS

    got.append(S._fit_curves_impl(d, candidates=HOSTED_AUTO_MODELS)["mode_spread"]["headline"])
    for g in got:
        for a, b in zip(g, want):
            assert a["mode"] == b["mode"] and a["low"] == pytest.approx(b["low"], rel=1e-6) and a["high"] == pytest.approx(b["high"], rel=1e-6)


def test_foam_has_no_spread():
    lam = np.linspace(0.95, 0.4, 15)
    sel = fit_and_select(TestCurve("uniaxial", lam, 0.01 * (lam - lam**-3)), ["hyperfoam1"])
    assert sel.mode_spread is None
