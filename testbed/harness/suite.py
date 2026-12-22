"""Select the testbed: RB_SUITE=base (default, testbed/), ext (testbed/ext/) or holdout.

holdout: scenarios written blind (without access to the detection methods) on the extended
application; it uses the ext app and its fixed inputs, with its own build and results folders.
"""
import os
from pathlib import Path

SUITE = os.environ.get("RB_SUITE", "base")
ROOT = Path(__file__).resolve().parent.parent
BUILD_NAME, RESULTS_NAME = "build", "results"

if SUITE == "ext":
    from ext_scenarios import DESCRIPTION, FIXED_INPUTS, SCENARIOS, WITNESS  # noqa: F401
    APP_ROOT = ROOT / "ext"
elif SUITE == "holdout":
    from holdout_scenarios import DESCRIPTION, FIXED_INPUTS, SCENARIOS, WITNESS  # noqa: F401
    APP_ROOT = ROOT / "ext"
    BUILD_NAME, RESULTS_NAME = "build_holdout", "results_holdout"
else:
    from scenarios import DESCRIPTION, FIXED_INPUTS, SCENARIOS, WITNESS  # noqa: F401
    APP_ROOT = ROOT
