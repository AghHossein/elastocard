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
                    sub["recommended"] is None and sub["status"].startswith("no recommended card: every fit fails"))
        else:
            assert c["recommended"] in c["models"] or (
                c["recommended"] is None and "no recommended card: every fit fails" in c["status"])
        for b in [c] + list((c.get("subsets") or {}).values()):
            st = b.get("status") or ""
            if "no recommended card" in st:  # one sentence, no repeated status fragments
                assert st.count("fitted") <= 1 and st.count("no recommended card") == 1, st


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


def test_density_and_failure_notes():
    from elastocard.library import density_of, stretch_limit

    e = load_entry("dragon-skin-30-roels2025")
    assert density_of(e)[0] == pytest.approx(1.08)
    v, txt = stretch_limit(e)
    assert v == pytest.approx(min(i.get("min", i["value"]) for i in e["properties"]["stretch_at_break"]))
    ab = get_card("dragon-skin-30-roels2025", "abaqus")
    assert "*DENSITY\n1.08e-09\n" in ab and "** FAILURE: smallest stretch at break" in ab
    assert "MP,DENS,1,1.08e-09" in get_card("dragon-skin-30-roels2025", "ansys")
    ls = get_card("dragon-skin-30-roels2025", "lsdyna")
    assert "1.08e-9" in ls and "RO = 0" not in ls
    # other unit systems: no silent mismatch, the density is left out
    assert "*DENSITY" not in get_card("dragon-skin-30-roels2025", "abaqus", units="Pa, m, s")
    # no density known: none written, the LS-DYNA RO note stays
    assert density_of(load_entry("natural-rubber-treloar-1944"))[0] is None
    assert "RO = 0" in get_card("natural-rubber-treloar-1944", "lsdyna")
    # no specimen failed: reported as a lower bound
    assert "no specimen failed up to stretch" in get_card("filaflex-60a-roels2025", "abaqus")


def test_calculix_card_for_entry_with_prony():
    """CalculiX has no Prony series: the library writes the long-term card instead of failing."""
    t = get_card("filaflex-60a-roels2025", "calculix")
    assert "*VISCOELASTIC" not in t and "g_inf" in t
