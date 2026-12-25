"""
Core OQ: the fields of the app give the scripts what they expect.

Up to v5.1.3 the app asked for the Arrhenius activation energy in kJ/mol while
the script expects kcal/mol, and selected the first column (often the row
numbers) when a file had no column with the usual name. No test of a script can
see that.
"""

import math
import os
import sys

import pytest

from conftest import PROJECT_ROOT, combined, run

sys.path.insert(0, os.path.join(PROJECT_ROOT, "oq", "shared"))
import app_panel  # noqa: E402
from round_trip import printed  # noqa: E402


@pytest.fixture(scope="module")
def panel():
    saved = {k: v for k, v in sys.modules.items() if k.split(".")[0] == "streamlit"}
    app, ctl = app_panel.load()

    def ask(script, values=None, samples=()):
        return app_panel.command(app, ctl, script, values, samples)
    ask.app = app
    yield ask
    for k in [k for k in sys.modules if k.split(".")[0] == "streamlit"]:
        del sys.modules[k]
    sys.modules.update(saved)


def test_tc_app_001_activation_energy_unit(panel):
    """TC-APP-001: the Arrhenius field asks for kcal/mol and its default gives the closed-form factor"""
    args, fields, _ = panel("jrc_shelf_life_arrhenius.R")
    label = next(k for k in fields if "Activation energy" in k)
    assert "kcal/mol" in label and "kJ" not in label
    r = run("jrc_shelf_life_arrhenius.R", *args)
    assert r.returncode == 0 and "outside the typical range" not in combined(r), combined(r)
    hot, cold, ea = (float(x) for x in args[:3])
    # Independent of the script: Ea in joules, R = 8.314462618 J/(mol K)
    want = math.exp(ea * 4184 / 8.314462618 * (1 / (cold + 273.15) - 1 / (hot + 273.15)))
    assert float(printed(combined(r), r"Acceleration factor \(AF\):")) == pytest.approx(want, rel=2e-3)


def test_tc_app_002_kilojoules_refused(panel):
    """TC-APP-002: a value that can only be kJ/mol does not run, and the message gives the converted value"""
    label = next(k for k in panel("jrc_shelf_life_arrhenius.R")[1] if "Activation energy" in k)
    for kj, kcal in (("71", "16.97"), ("83.0", "19.84"), ("50", "11.95")):
        args, _, messages = panel("jrc_shelf_life_arrhenius.R", {label: kj})
        assert args is None and any(kcal in m for m in messages), (kj, args, messages)
    assert panel("jrc_shelf_life_arrhenius.R", {label: "25"})[0] is not None


def test_tc_app_003_no_column_chosen_for_the_user(panel):
    """TC-APP-003: without a column of the usual name the user must choose; the first column is not taken"""
    sample = ["weibull_n20_seed42.csv"]            # columns: id, cycles, status
    args, fields, messages = panel("jrc_weibull.R", samples=sample)
    assert args is None and fields["Time column"] is None and any("Time column" in m for m in messages)
    args, _, _ = panel("jrc_weibull.R", {"Time column": "cycles"}, samples=sample)
    assert args is not None and args[1:] == ["cycles", "status"]


def test_tc_app_004_usual_column_is_chosen(panel):
    """TC-APP-004: a column with the usual name is still selected"""
    args, _, _ = panel("jrc_descriptive.R", samples=["normal_n30_mean10_sd1_seed42.csv"])
    assert args is not None and args[1] == "value"


def test_tc_app_007_example_data(panel):
    """TC-APP-007: the example file for non-normal capability is offered"""
    args, _, _ = panel("jrc_cap_nonnormal.R", samples=["cap_nonnormal.csv"])
    assert args is not None and args[0].endswith("cap_nonnormal.csv")


def test_tc_app_005_acceleration_factor_at_verification(panel):
    """TC-APP-005: the stress acceleration factor of a plan can be entered when the results are evaluated"""
    label = "Stress accel factor (default 1.0)"
    sample = ["rdt_verify_zero_failures.csv"]
    args, fields, _ = panel("jrc_rdt_verify.R", {label: "2.0"}, samples=sample)
    assert label in fields and args[args.index("--accel_factor") + 1] == "2.0"
    assert "--accel_factor" not in panel("jrc_rdt_verify.R", samples=sample)[0]


def test_tc_app_008_curve_config_with_windows_path(panel):
    """TC-APP-008: an uploaded curve config accepts a data file with a Windows path"""
    path = r"C:\Users\Name\AppData\Local\Temp\tmp1.csv"
    text = "[data]\nfile   = old.csv\nx_col = x\n[output]\nplot_file = p.pdf\n"
    assert panel.app._set_curve_data_file(text, path) == text.replace("old.csv", path)


@pytest.mark.parametrize("script", [
    "jrc_ss_discrete.R", "jrc_ss_discrete_ci.R", "jrc_ss_paired.R", "jrc_ss_equivalence.R", "jrc_ss_fatigue.R",
    "jrc_msa_grr_design.R", "jrc_verify_discrete.R", "jrc_as_attributes.R", "jrc_as_variables.R",
    "jrc_as_oc_curve.R", "jrc_shelf_life_q10.R", "jrc_shelf_life_arrhenius.R", "jrc_rdt_plan.R"])
def test_tc_app_006_defaults_run(panel, script):
    """TC-APP-006: the values filled in by the app run, and none is outside the range the script calls typical"""
    args, _, _ = panel(script)
    r = run(script, *args)
    assert r.returncode == 0 and "typical range" not in combined(r), combined(r)
