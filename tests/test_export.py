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
}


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
    i = next(k for k, l in enumerate(lines) if l.upper().startswith("*HYPERELASTIC"))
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
    raise AssertionError(d)


def eval_lsdyna(card, model):
    rows = [l for l in card.splitlines() if l and not l.startswith(("$", "*"))]
    data = rows[1:]  # skip title
    f = lambda l: [float(l[i:i + 10]) for i in range(0, len(l), 10) if l[i:i + 10].strip()]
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
    tol = 2e-4 if fmt == "lsdyna" else 1e-8  # LS-DYNA fixed 10-character fields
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
