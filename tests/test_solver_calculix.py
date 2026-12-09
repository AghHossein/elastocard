"""One-element CalculiX runs of exported cards (skipped if ccx is not installed)."""
import pytest

from elastocard import SUPPORT
from elastocard.check import check_card, find_ccx

pytestmark = [pytest.mark.solver,
              pytest.mark.skipif(find_ccx() is None, reason="CalculiX (ccx) not installed")]

PARAMS = {
    "neo_hookean": {"C10": 0.3},
    "mooney_rivlin2": {"C10": 0.25, "C01": 0.05},
    "mooney_rivlin3": {"C10": 0.25, "C01": 0.05, "C11": 0.004},
    "mooney_rivlin5": {"C10": 0.25, "C01": 0.05, "C20": 0.002, "C11": 0.004, "C02": 0.0005},
    "yeoh": {"C10": 0.3, "C20": -0.01, "C30": 0.002},
    "arruda_boyce": {"mu": 0.5, "lambda_m": 3.0},
    "ogden1": {"mu1": 0.4, "alpha1": 2.5},
    "ogden2": {"mu1": 0.6, "alpha1": 1.8, "mu2": 0.003, "alpha2": 6.0},
    "ogden3": {"mu1": 0.63, "alpha1": 1.3, "mu2": 0.0012, "alpha2": 5.0, "mu3": -0.01, "alpha3": -2.0},
    "hyperfoam1": {"mu1": 0.05, "alpha1": 6.0, "nu": 0.2},
    "hyperfoam2": {"mu1": 0.08, "alpha1": 8.0, "mu2": 0.002, "alpha2": -4.0, "nu": 0.1},
    "hyperfoam3": {"mu1": 0.06, "alpha1": 5.0, "mu2": 0.01, "alpha2": -3.0, "mu3": 0.004, "alpha3": 12.0, "nu": 0.0},
}


@pytest.mark.parametrize("model", sorted(SUPPORT["calculix"]))
def test_calculix_one_element(model):
    res = check_card(model, PARAMS[model])
    bad = [(r.mode, r.stretch[-1], r.rel_err) for r in res if not r.passed]
    assert not bad, bad


def test_calculix_library_cards():
    yaml = pytest.importorskip("yaml")  # noqa: F841
    from elastocard.library import list_entries, load_entry

    for eid in list_entries():
        c = load_entry(eid)["cards"]
        blocks = [c] if not c.get("subsets") else list(c["subsets"].values())
        for b in blocks:
            rec = b.get("recommended")
            if not rec or rec not in SUPPORT["calculix"]:
                continue
            res = check_card(rec, b["models"][rec]["params"])
            bad = [(r.mode, r.stretch[-1], r.rel_err) for r in res if not r.passed]
            assert not bad, (eid, rec, bad)
