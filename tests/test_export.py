"""Round-trip tests of the exporters.

Each card is parsed back and its uniaxial stress is recomputed with the strain
energy *as written in the target code's manual* (independent of
elastocard.models), then compared with the fitted model.
"""
import re

import numpy as np
import pytest

from elastocard import SUPPORT, export_card, fit_prony, nominal_stress
from elastocard.export import UnsupportedModel

AB_C = [1 / 2, 1 / 20, 11 / 1050, 19 / 7000, 519 / 673750]
LAM = np.linspace(0.6, 4.0, 30)
I1U = LAM**2 + 2 / LAM

P = {
    "neo_hookean": {"C10": 0.3},
    "mooney_rivlin2": {"C10": 0.25, "C01": 0.05},
    "mooney_rivlin3": {"C10": 0.25, "C01": 0.05, "C11": 0.004},
    "mooney_rivlin5": {"C10": 0.25, "C01": 0.05, "C20": 0.002, "C11": 0.004, "C02": 0.0005},
    "yeoh": {"C10": 0.3, "C20": -0.01, "C30": 0.002},
    "arruda_boyce": {"mu": 0.5, "lambda_m": 3.0},
    "gent": {"mu": 0.5, "Jm": 40.0},
    "ogden1": {"mu1": 0.4, "alpha1": 2.5},
    "ogden2": {"mu1": 0.6, "alpha1": 1.8, "mu2": 0.003, "alpha2": 6.0},
    "ogden3": {"mu1": 0.63, "alpha1": 1.3, "mu2": 0.0012, "alpha2": 5.0, "mu3": -0.01, "alpha3": -2.0},
    "hyperfoam1": {"mu1": 0.05, "alpha1": 6.0, "nu": 0.2},
    "hyperfoam2": {"mu1": 0.08, "alpha1": 8.0, "mu2": 0.002, "alpha2": -4.0, "nu": 0.1},
    "hyperfoam3": {"mu1": 0.06, "alpha1": 5.0, "mu2": 0.01, "alpha2": -3.0, "mu3": 0.004, "alpha3": 12.0, "nu": 0.0},
}


def p_foam(W):
    """Uniaxial nominal stress of a compressible energy W(l1, l2, l3): lateral stretch s from
    dW/dl2 (l, s, s) = 0 by root finding, P = dW/dl1 (central differences); independent of
    the closed form used in elastocard."""
    from scipy.optimize import brentq

    h = 1e-6

    def d(i, l):
        lp, lm = list(l), list(l)
        lp[i] += h
        lm[i] -= h
        return (W(*lp) - W(*lm)) / (2 * h)

    out = []
    for lam in LAM:
        f = lambda ls: d(1, (lam, np.exp(ls), np.exp(ls)))
        s = np.exp(brentq(f, -5, 5, xtol=1e-14))
        out.append(d(0, (lam, s, s)))
    return np.array(out)


def W_hill(mus, als, betas, norm):
    def W(l1, l2, l3):
        J = l1 * l2 * l3
        w = 0.0
        for m, a, b in zip(mus, als, betas):
            vol = (J ** (-a * b) - 1) / b if b != 0 else -a * np.log(J)
            k = 2 * m / a**2 if norm == "2mu/a^2" else m / a
            w += k * (l1**a + l2**a + l3**a - 3 + vol)
        return w
    return W


def p_inv(W1, W2=0.0):
    return 2 * (LAM - LAM**-2) * (W1 + W2 / LAM)


def p_poly(c):  # sum Cij (I1-3)^i (I2-3)^j
    x, y = I1U - 3, 2 * LAM + LAM**-2 - 3
    g = lambda k: c.get(k, 0.0)
    W1 = g("C10") + 2 * g("C20") * x + g("C11") * y + 3 * g("C30") * x**2
    W2 = g("C01") + g("C11") * x + 2 * g("C02") * y
    return p_inv(W1, W2)


def p_ogden(mus, als, norm):
    out = 0
    for m, a in zip(mus, als):
        k = 2 * m / a if norm == "2mu/a^2" else m if norm == "mu/a" else m / a
        out = out + k * (LAM ** (a - 1) - LAM ** (-a / 2 - 1))
    return out


def p_ab(mu, lm2):  # lm2 = lambda_m^2 = N
    W1 = mu * sum((k + 1) * AB_C[k] * I1U**k / lm2**k for k in range(5))
    return p_inv(W1)


def p_gent(mu, Jm):
    return p_inv(0.5 * mu * Jm / (Jm - (I1U - 3)))


def nums(s):
    return [float(v) for v in re.findall(r"[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?", s)]


# ----------------------------------------------------------------- parsers
def eval_abaqus(card, model):
    lines = [l for l in card.splitlines() if l and not l.startswith("**")]
    i = next(k for k, l in enumerate(lines) if l.upper().startswith(("*HYPERELASTIC", "*HYPERFOAM")))
    kw = lines[i].upper()
    v = []
    for l in lines[i + 1:]:
        if l.startswith("*"):
            break
        v += [float(x) for x in l.split(",")]
    if "NEO HOOKE" in kw:
        return p_poly({"C10": v[0]})
    if "MOONEY" in kw:
        return p_poly({"C10": v[0], "C01": v[1]})
    if "POLYNOMIAL" in kw:
        return p_poly(dict(zip(["C10", "C01", "C20", "C11", "C02"], v[:5])))
    if "YEOH" in kw:
        return p_poly({"C10": v[0], "C20": v[1], "C30": v[2]})
    if "OGDEN" in kw:
        N = int(kw.split("N=")[1])
        return p_ogden(v[0:2 * N:2], v[1:2 * N:2], "2mu/a^2")
    if "ARRUDA" in kw:
        return p_ab(v[0], v[1] ** 2)
    if "HYPERFOAM" in kw:  # mu1, alpha1, ..., muN, alphaN, nu1..nuN; beta = nu/(1-2nu)
        N = int(kw.split("N=")[1])
        nus = v[2 * N:3 * N]
        return p_foam(W_hill(v[0:2 * N:2], v[1:2 * N:2], [n / (1 - 2 * n) for n in nus], "2mu/a^2"))
    raise AssertionError(kw)


def eval_ansys(card, model):
    head = next(l for l in card.splitlines() if l.startswith("TB,HYPER"))
    opt = head.split(",")[-1]
    npts = int(head.split(",")[4])
    v = []
    for l in card.splitlines():
        if l.startswith("TBDATA"):
            v += [float(x) for x in l.split(",")[2:]]
        if l.startswith("TB,PRONY"):
            break
    if opt == "NEO":
        return p_inv(v[0] / 2)  # W = mu/2 (I1-3)
    if opt == "MOONEY":
        names = {2: ["C10", "C01"], 3: ["C10", "C01", "C11"], 5: ["C10", "C01", "C20", "C11", "C02"]}[npts]
        return p_poly(dict(zip(names, v)))
    if opt == "YEOH":
        return p_poly({"C10": v[0], "C20": v[1], "C30": v[2]})
    if opt == "OGDEN":
        return p_ogden(v[0:2 * npts:2], v[1:2 * npts:2], "mu/a")
    if opt == "BOYCE":
        return p_ab(v[0], v[1] ** 2)
    if opt == "GENT":
        return p_gent(v[0], v[1])
    if opt == "FOAM":  # eq. 4-167: W = sum mu/a (...-3) + sum mu/(a b) (J^-ab - 1)
        N = npts
        return p_foam(W_hill(v[0:2 * N:2], v[1:2 * N:2], v[2 * N:3 * N], "mu/a"))
    raise AssertionError(opt)


def eval_comsol(card, model):
    d = {}
    for l in card.splitlines():
        if l.startswith("#") or not l.strip():
            continue
        name, rest = l.split(" ", 1)
        d[name] = float(re.match(r"[-+0-9.eE]+", rest).group())
    if "mu_nh" in d:
        return p_inv(d["mu_nh"] / 2)
    if "C10" in d:
        return p_poly({k: d[k] for k in ("C10", "C01", "C20", "C11", "C02") if k in d})
    if "c1" in d:
        return p_poly({"C10": d["c1"], "C20": d["c2"], "C30": d["c3"]})
    if "mu_og1" in d:
        n = sum(1 for k in d if k.startswith("mu_og"))
        return p_ogden([d[f"mu_og{i}"] for i in range(1, n + 1)], [d[f"alpha_og{i}"] for i in range(1, n + 1)], "mu/a")
    if "mu0_ab" in d:
        return p_ab(d["mu0_ab"], d["N_ab"])
    if "mu_gent" in d:
        return p_gent(d["mu_gent"], d["jm_gent"])
    if "mu_st1" in d:
        n = sum(1 for k in d if k.startswith("mu_st"))
        g = lambda k: [d[f"{k}{i}"] for i in range(1, n + 1)]
        return p_foam(W_hill(g("mu_st"), g("alpha_st"), g("beta_st"), "2mu/a^2"))
    raise AssertionError(d)


def eval_lsdyna(card, model):
    rows = [l for l in card.splitlines() if l and not l.startswith(("$", "*"))]
    data = rows[1:]  # skip title
    def f(l):
        if "," in l:
            return [float(x) for x in l.split(",") if x.strip()]
        return [float(l[i:i + 10]) for i in range(0, len(l), 10) if l[i:i + 10].strip()]
    if "*MAT_OGDEN_RUBBER_TITLE" in card:
        mus, als = f(data[1]), f(data[2])
        n = sum(1 for a in als if a != 0)
        return p_ogden(mus[:n], als[:n], "mu/a")
    c = f(data[1])
    return p_poly(dict(zip(["C10", "C01", "C11", "C20", "C02", "C30"], c)))


def eval_febio(card, model):
    tags = {k: float(v) for k, v in re.findall(r"<(\w+)>([^<]+)</\1>", card)}
    typ = re.findall(r'type="([^"]+)"', card)[-1]
    if typ == "Mooney-Rivlin":
        return p_poly({"C10": tags["c1"], "C01": tags["c2"]})
    if typ == "Ogden":
        n = sum(1 for k in tags if re.fullmatch(r"c\d", k))
        return p_ogden([tags[f"c{i}"] for i in range(1, n + 1)], [tags[f"m{i}"] for i in range(1, n + 1)], "c/m^2")
    if typ == "Arruda-Boyce":
        return p_ab(tags["mu"], tags["N"])
    raise AssertionError(typ)


EVAL = {"abaqus": eval_abaqus, "calculix": eval_abaqus, "ansys": eval_ansys, "comsol": eval_comsol,
        "lsdyna": eval_lsdyna, "febio": eval_febio}


def p_ogden_cm(mus, als):  # FEBio W = sum c/m^2 (...)
    return p_ogden([m / 2 for m in mus], als, "2mu/a^2")


@pytest.mark.parametrize("fmt", sorted(EVAL))
@pytest.mark.parametrize("model", sorted(P))
def test_roundtrip_uniaxial(fmt, model):
    if model not in SUPPORT[fmt]:
        with pytest.raises(UnsupportedModel):
            export_card(model, fmt, P[model])
        return
    card = export_card(model, fmt, P[model], name="TEST", units="MPa, mm, s")
    ref = nominal_stress(model, list(P[model].values()), "uniaxial", LAM)
    if fmt == "febio" and model.startswith("ogden"):
        tags = {k: float(v) for k, v in re.findall(r"<(\w+)>([^<]+)</\1>", card)}
        n = len(P[model]) // 2
        got = p_ogden_cm([tags[f"c{i}"] for i in range(1, n + 1)], [tags[f"m{i}"] for i in range(1, n + 1)])
    else:
        got = EVAL[fmt](card, model)
    tol = 1e-6 if model.startswith("hyperfoam") else 1e-8
    if model.startswith("hyperfoam") and fmt == "ansys" and P[model]["nu"] == 0.0:
        tol = 1e-5  # beta = 0 is written as 1e-6 (Ansys divides by beta)
    np.testing.assert_allclose(got, ref, rtol=tol, atol=tol * np.max(np.abs(ref)))
    assert "format reference:" in card and "units: MPa, mm, s" in card


def test_prony_cards():
    t = np.logspace(-2, 2, 40)
    G = 1.0 * (0.5 + 0.3 * np.exp(-t / 0.1) + 0.2 * np.exp(-t / 10))
    pr = fit_prony(t, G)
    for fmt in ("abaqus", "ansys", "comsol", "lsdyna", "febio"):
        card = export_card("mooney_rivlin2", fmt, P["mooney_rivlin2"], prony=pr, basis="long_term")
        assert card
    ab = export_card("mooney_rivlin2", "abaqus", P["mooney_rivlin2"], prony=pr, basis="long_term")
    assert "*VISCOELASTIC, TIME=PRONY" in ab
    # instantaneous moduli = long-term / g_inf
    c10 = float(ab.split("*HYPERELASTIC, MOONEY-RIVLIN\n")[1].split(",")[0])
    assert c10 == pytest.approx(0.25 / pr.g_inf, rel=1e-8)
    with pytest.raises(UnsupportedModel):
        export_card("mooney_rivlin2", "calculix", P["mooney_rivlin2"], prony=pr)


def test_basis_conversion_consistent():
    """Abaqus (instantaneous moduli) and COMSOL (long-term moduli) cards agree for both bases."""
    t = np.logspace(-2, 2, 40)
    pr = fit_prony(t, 0.5 + 0.3 * np.exp(-t / 0.1) + 0.2 * np.exp(-t / 10))
    for basis, lt in (("long_term", 0.25), ("instantaneous", 0.25 * pr.g_inf)):
        ab = export_card("mooney_rivlin2", "abaqus", P["mooney_rivlin2"], prony=pr, basis=basis)
        co = export_card("mooney_rivlin2", "comsol", P["mooney_rivlin2"], prony=pr, basis=basis)
        c10_ab = float(ab.split("*HYPERELASTIC, MOONEY-RIVLIN\n")[1].split(",")[0])
        c10_co = float(re.search(r"^C10 ([-+0-9.eE]+)", co, re.M).group(1))
        assert c10_co == pytest.approx(lt, rel=1e-8)
        assert c10_ab == pytest.approx(lt / pr.g_inf, rel=1e-8)


def test_comsol_viscoelastic_energy_factors():
    """COMSOL large-strain viscoelasticity: parent = long-term branch, beta_m = G_m/G_inf = g_m/g_inf."""
    t = np.logspace(-2, 2, 40)
    pr = fit_prony(t, 0.5 + 0.3 * np.exp(-t / 0.1) + 0.2 * np.exp(-t / 10))
    co = export_card("mooney_rivlin2", "comsol", P["mooney_rivlin2"], prony=pr, basis="long_term")
    for i, (g, tau) in enumerate(zip(pr.g, pr.tau), 1):
        b = float(re.search(rf"^beta_ve{i} ([-+0-9.eE]+)", co, re.M).group(1))
        assert b == pytest.approx(g / pr.g_inf, rel=1e-8)
        assert float(re.search(rf"^tau_ve{i} ([-+0-9.eE]+)", co, re.M).group(1)) == pytest.approx(tau, rel=1e-8)
    # instantaneous shear modulus G_inf (1 + sum beta) = G_inf / g_inf
    assert "G_ve" not in co


def test_foam_not_exported_where_unsupported():
    for fmt in ("lsdyna", "febio"):
        with pytest.raises(UnsupportedModel):
            export_card("hyperfoam1", fmt, P["hyperfoam1"])


def _comsol_tags(card):
    return {l.split(" ", 1)[0]: re.match(r"\S+ [-+0-9.eE]+(\[[^\]]*\])?", l).group(1)
            for l in card.splitlines() if l and not l.startswith("#")}


def test_comsol_unit_tags_follow_stress_unit():
    """Review C1: MPa data must not be tagged [Pa]."""
    card = export_card("ogden2", "comsol", P["ogden2"], units="MPa (stress), mm, s")
    tags = _comsol_tags(card)
    assert tags["mu_og1"] == "[MPa]" and tags["kappa"] == "[MPa]" and tags["alpha_og1"] is None
    card = export_card("ogden2", "comsol", P["ogden2"], units="kPa")
    assert _comsol_tags(card)["mu_og1"] == "[kPa]"
    # unknown unit: no tag is guessed, and the header says so
    card = export_card("ogden2", "comsol", P["ogden2"])
    assert all(t is None for t in _comsol_tags(card).values())
    assert "NO unit tags" in card


def test_comsol_library_card_is_tagged_mpa():
    pytest.importorskip("yaml")
    from elastocard.library import get_card

    tags = _comsol_tags(get_card("natural-rubber-treloar-1944", "comsol"))
    assert "[Pa]" not in tags.values() and "[MPa]" in tags.values()


# ------------------------------------------------ review H1/H3: every stored library model
def _library_models():
    yaml = pytest.importorskip("yaml")  # noqa: F841
    from elastocard.library import list_entries, load_entry

    out = []
    for eid in list_entries():
        c = load_entry(eid).get("cards") or {}
        blocks = {None: c} if not c.get("subsets") else c["subsets"]
        for sub, b in blocks.items():
            for m, mb in (b.get("models") or {}).items():
                if "params" in mb:
                    out.append((eid, sub, m))
    return out


def test_every_stored_library_model_round_trips_in_every_format():
    """Review H1: the printed card must reproduce the stored fit (LS-DYNA once lost 580 % on a cancelling Ogden)."""
    from elastocard.library import get_card, load_entry

    n = 0
    for eid, sub, m in _library_models():
        c = load_entry(eid)["cards"]
        b = c if sub is None else c["subsets"][sub]
        params = b["models"][m]["params"]
        ref = nominal_stress(m, list(params.values()), "uniaxial", LAM)
        ok = np.isfinite(ref)
        for fmt in EVAL:
            if m not in SUPPORT[fmt]:
                continue
            card = get_card(eid, fmt, model=m, subset=sub, prony=None)
            if fmt == "febio" and m.startswith("ogden"):
                tags = {k: float(v) for k, v in re.findall(r"<(\w+)>([^<]+)</\1>", card)}
                k = len(params) // 2
                got = p_ogden_cm([tags[f"c{i}"] for i in range(1, k + 1)], [tags[f"m{i}"] for i in range(1, k + 1)])
            else:
                got = EVAL[fmt](card, m)
            # LS-DYNA: 10-character fields keep 6-9 digits (was 4-5: up to 580 % error on cancelling Ogden fits);
            # where even that is not enough, the card must say so
            tol = 1e-4 if fmt == "lsdyna" else 1e-5 if m.startswith("hyperfoam") else 1e-7
            if fmt == "ansys" and m.startswith("hyperfoam") and params["nu"] == 0.0:
                tol = 1e-4  # beta = 0 is written as 1e-6 (Ansys divides by beta)
            if fmt == "lsdyna" and "PRECISION WARNING" in card:
                continue
            np.testing.assert_allclose(got[ok], ref[ok], rtol=tol, atol=tol * np.max(np.abs(ref[ok])),
                                       err_msg=f"{eid} {sub} {m} {fmt}")
            n += 1
    assert n > 50


def test_fit_warnings_reach_the_card_header():
    """Review H3: stored fit warnings are printed in the card."""
    from elastocard.library import get_card, load_entry

    for eid, sub, m in _library_models():
        c = load_entry(eid)["cards"]
        b = c if sub is None else c["subsets"][sub]
        ws = b["models"][m].get("warnings") or []
        if not ws or m not in SUPPORT["abaqus"]:
            continue
        card = get_card(eid, "abaqus", model=m, subset=sub)
        for w in ws:
            assert w[:60] in card, (eid, m, w)


def test_fitresult_warnings_in_card():
    from elastocard.fit import TestCurve, fit

    lam = np.linspace(1.1, 3.0, 12)
    r = fit(TestCurve("uniaxial", lam, nominal_stress("ogden1", [0.4, 2.5], "uniaxial", lam)), "ogden1")
    card = export_card(r, "lsdyna")
    assert "fitted to uniaxial data only" in card


def test_lsdyna_keeps_digits_of_cancelling_moduli():
    p = {"mu1": 924.123456789, "alpha1": 2.0012345, "mu2": -924.0987654321, "alpha2": 2.0, "mu3": 0.3, "alpha3": -2.0}
    card = export_card("ogden3", "lsdyna", p)
    ref = nominal_stress("ogden3", list(p.values()), "uniaxial", LAM)
    np.testing.assert_allclose(eval_lsdyna(card, "ogden3"), ref, rtol=1e-4, atol=1e-4 * np.max(np.abs(ref)))


def test_lsdyna_precision_warning_when_fields_are_too_narrow():
    p = {"mu1": 5e4 + 0.123456789, "alpha1": 9.87654321, "mu2": -5e4, "alpha2": 9.8765, "mu3": 0.3, "alpha3": 2.0}
    assert "PRECISION WARNING" in export_card("ogden3", "lsdyna", p)
    assert "PRECISION WARNING" not in export_card("ogden2", "lsdyna", P["ogden2"])


def test_long_term_conversion_is_labelled():
    """Re-check N7: converted (g_inf-scaled) values are not labelled as the fit."""
    pytest.importorskip("yaml")
    from elastocard.library import get_card

    for fmt in ("comsol", "lsdyna", "febio", "calculix"):
        head = get_card("filaflex-60a-roels2025", fmt)[:3000]
        assert "instantaneous basis): C10=0.68264227" in head, fmt
        assert "long-term (g_inf-scaled) parameters, as written in this card: C10=0.5151" in head, fmt
