"""AllocSpec: compile a restricted English allocation policy into a verified IR and weights."""

from allocspec.api import compile_ir, compile_policy
from allocspec.models import CompileResult, ConstraintIR
from allocspec.universe import Universe, load_universe

__version__ = "1.0.0"

__all__ = [
    "CompileResult",
    "ConstraintIR",
    "Universe",
    "compile_ir",
    "compile_policy",
    "load_universe",
    "__version__",
]
