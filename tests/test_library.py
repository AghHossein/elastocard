import pytest

yaml = pytest.importorskip("yaml")

from elastocard import SUPPORT  # noqa: E402
from elastocard.library import curves, get_card, list_entries, load_entry, search  # noqa: E402


def test_entries_load_and_have_cards():
    ids = list_entries()
    assert len(ids) >= 10
    for eid in ids:
        e = load_entry(eid)
        assert e["id"] == eid
        assert e["source"]["licence"]["spdx"]
        c = e["cards"]
        assert "status" in c
        if e.get("compressible"):
            assert c["recommended"] is None or c["recommended"].startswith("hyperfoam")
        elif c.get("subsets"):
            assert c["recommended"] is None
            for sub in c["subsets"].values():
                assert sub["recommended"] in sub["models"] or (
                    sub["recommended"] is None and "no model meets the selection rule" in sub["status"])
        else:
            assert c["recommended"] in c["models"] or (
                c["recommended"] is None and "no model meets the selection rule" in c["status"])


def test_search():
    hits = search("silicone")
    assert hits and all(h["material_class"].startswith("silicone") for h in hits)
    assert [h["id"] for h in search("treloar")] == ["natural-rubber-treloar-1944"]
    assert all(h["grade"] == "A" for h in search(min_grade="A"))


@pytest.mark.parametrize("eid", ["natural-rubber-treloar-1944", "pva-hydrogel-schelkow2026"])
def test_get_card_all_formats(eid):
    e = load_entry(eid)
    rec = e["cards"]["recommended"]
    for fmt, models in SUPPORT.items():
        if rec not in models:
            continue
        if fmt == "calculix" and e["cards"].get("prony"):
            continue
        card = get_card(eid, fmt)
        assert "format reference:" in card


def test_stored_params_reproduce_errors():
    """The stored parameters reproduce the stored error of the recommended fit."""
    import numpy as np
    from elastocard import nominal_stress

    e = load_entry("natural-rubber-treloar-1944")
    c = e["cards"]
    d = c["models"][c["recommended"]]
    for cv, err in zip(curves(e), d["errors"]):
        pm = nominal_stress(c["recommended"], list(d["params"].values()), cv.mode, cv.stretch)
        rms = np.sqrt(np.mean(((pm - cv.stress) / np.max(np.abs(cv.stress))) ** 2))
        assert rms == pytest.approx(err["rms_rel"], rel=1e-3)


def test_inconsistent_entry_has_no_joint_card():
    with pytest.raises(ValueError):
        get_card("ecoflex-00-10-clemente2024", "abaqus")
    assert get_card("ecoflex-00-10-clemente2024", "abaqus", subset="compression")
