"""elastocard: fit hyperelastic and viscoelastic material models to test data
and export checked material cards for FE codes."""

__version__ = "0.1.0"

from .models import MODELS, MODES, get_model, mode_stretches, nominal_stress  # noqa: E402
from .fit import FitResult, Selection, TestCurve, fit, fit_all, fit_and_select, select_model  # noqa: E402
from .spread import ModeSpread, mode_spread  # noqa: E402
from .prony import PronyResult, fit_prony  # noqa: E402
from .stability import check_stability  # noqa: E402
from .export import FORMATS, SUPPORT, export_card  # noqa: E402

__all__ = [
    "MODELS", "MODES", "get_model", "mode_stretches", "nominal_stress",
    "FitResult", "Selection", "TestCurve", "fit", "fit_all", "fit_and_select", "select_model",
    "ModeSpread", "mode_spread",
    "PronyResult", "fit_prony", "check_stability",
    "FORMATS", "SUPPORT", "export_card", "__version__",
]
