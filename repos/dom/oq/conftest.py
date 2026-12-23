"""
Operating-domain (dom) module OQ test suite — shared configuration and helpers.

All dom test modules import helpers from this file.

The scripts consume a wide predictions table. Fixtures live in
repos/dom/oq/data/ (made by data/generate_fixtures.py, committed) and are
resolved with data(); jrrun does not preserve the caller's working directory,
so fixture paths must be absolute.

Independent second implementation: reference/jr_domain/ is the operating-
domain prototype in Python. run_reference() runs it on the same input, and
same_report() compares the two Markdown reports after normalise() removes the
lines that differ by design (tool name, version line, bootstrap stability
range, GUI hand-over comment).
"""

import os
import re
import subprocess
import sys

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------

OQ_DIR       = os.path.dirname(os.path.abspath(__file__))
MODULE_ROOT  = os.path.dirname(OQ_DIR)                        # repos/dom/
PROJECT_ROOT = os.path.dirname(os.path.dirname(MODULE_ROOT))  # project root
JRRUN        = os.path.join(PROJECT_ROOT, "bin", "jrrun")
DATA_DIR     = os.path.join(OQ_DIR, "data")


def data(name):
    """
    Absolute path to an OQ fixture in repos/dom/oq/data/.

    Always absolute: jrrun does not run the script in the caller's working
    directory, so a relative fixture path would not resolve. Fails loudly
    rather than letting a test assert against a "file not found" error and
    appear to pass for the wrong reason.
    """
    p = os.path.join(DATA_DIR, name)
    if not os.path.exists(p):
        raise FileNotFoundError(f"OQ fixture missing: {p}")
    return p


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

BASH_PREFIX = ["bash"] if sys.platform == "win32" else []

if sys.platform == "win32":
    import glob as _glob
    _candidates = sorted(_glob.glob(r"C:\Program Files\R\R-*\bin\Rscript.exe"))
    RSCRIPT_BIN = _candidates[-1] if _candidates else "Rscript"
else:
    RSCRIPT_BIN = "Rscript"


def run(script, *args, cwd=None):
    """
    Invoke a script via jrrun and return subprocess.CompletedProcess.
    stdout and stderr are both captured as text.
    """
    cmd = BASH_PREFIX + [JRRUN, script] + [str(a) for a in args]
    result = subprocess.run(
        cmd,
        capture_output=True,
        encoding="utf-8",
        stdin=subprocess.DEVNULL,
        cwd=cwd or OQ_DIR,
    )
    # Print invocation and output for OQ evidence (visible with pytest -s)
    args_str = " ".join(str(a) for a in args)
    print(f"\n  CMD : {script} {args_str}")
    out = (result.stdout or "") + (result.stderr or "")
    for line in out.rstrip().splitlines():
        print(f"  OUT : {line}")
    print(f"  EXIT: {result.returncode}")
    return result


def combined(result):
    """Return stdout + stderr as a single string for pattern matching."""
    return (result.stdout or "") + (result.stderr or "")


def report_int(result, label):
    """
    Extract the integer that follows 'label ... :' in a report line, e.g.
    report_int(r, "n TOTAL") reads '   n TOTAL        : 126  (...)' -> 126.
    Returns int, or None if the line is not found.
    """
    m = re.search(rf"{re.escape(label)}\s*:\s*(-?\d+)", combined(result))
    return int(m.group(1)) if m else None


def report_float(result, label):
    """
    Extract the float that follows 'label ... :' in a report line, e.g.
    report_float(r, "AUC") reads '   AUC            : 0.8268' -> 0.8268.
    Returns float, or None if the line is not found.
    """
    m = re.search(rf"{re.escape(label)}\s*:\s*(-?\d+\.\d+)", combined(result))
    return float(m.group(1)) if m else None


def report_est_ci(result, label):
    """
    Parse an estimate-with-interval report line, e.g.
      '   Sensitivity    : 0.8316  (0.7410, 0.9006)   [79/95]'
    -> (0.8316, 0.7410, 0.9006). Returns None if the line is not found or
    the interval is not estimable (printed as n/a).
    """
    m = re.search(
        rf"{re.escape(label)}\s*:\s*(-?\d+\.\d+)\s*\(\s*(-?\d+\.\d+),\s*"
        rf"(-?\d+\.\d+)\s*\)",
        combined(result),
    )
    if not m:
        return None
    return float(m.group(1)), float(m.group(2)), float(m.group(3))


def run_direct_rscript(script_relpath, *args):
    """
    Invoke the R script DIRECTLY via Rscript, bypassing jrrun, with
    RENV_PATHS_ROOT removed from the environment — for the bypass-guardrail
    test. Returns subprocess.CompletedProcess.
    """
    env = {k: v for k, v in os.environ.items() if k != "RENV_PATHS_ROOT"}
    script_path = os.path.join(PROJECT_ROOT, script_relpath)
    result = subprocess.run(
        [RSCRIPT_BIN, "--vanilla", script_path] + [str(a) for a in args],
        capture_output=True,
        encoding="utf-8",
        stdin=subprocess.DEVNULL,
        env=env,
        cwd=OQ_DIR,
    )
    print(f"\n  CMD : Rscript --vanilla {script_relpath} (no RENV_PATHS_ROOT)")
    out = (result.stdout or "") + (result.stderr or "")
    for line in out.rstrip().splitlines():
        print(f"  OUT : {line}")
    print(f"  EXIT: {result.returncode}")
    return result


# ---------------------------------------------------------------------------
# dom: Markdown reports and the reference implementation
# ---------------------------------------------------------------------------

REFERENCE_DIR = os.path.join(OQ_DIR, "reference")
REPORT_RE = re.compile(r"Report written: (\S+\.md)")


def report_path(result):
    """Path of the Markdown report a dom script wrote, from its stdout."""
    m = REPORT_RE.search(combined(result))
    return m.group(1) if m else None


def report_text(result):
    """Content of the Markdown report a dom script wrote."""
    p = report_path(result)
    assert p and os.path.isfile(p), combined(result)
    with open(p, encoding="utf-8") as fh:
        return fh.read()


def run_reference(tool, *args):
    """Run the Python reference (jr_domain.<tool>) and return its Markdown report."""
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, "ref.md")
        r = subprocess.run([sys.executable, "-m", f"jr_domain.{tool}"] + [str(a) for a in args]
                           + ["--out", out], capture_output=True, encoding="utf-8",
                           stdin=subprocess.DEVNULL, cwd=REFERENCE_DIR)
        assert r.returncode == 0, r.stdout + r.stderr
        with open(out, encoding="utf-8") as fh:
            return fh.read()


def normalise(md):
    """Drop the lines that differ by design between the R script and the reference."""
    keep = []
    for line in md.splitlines():
        if line.startswith("Generated by") or line.startswith("Stability:") \
                or line.startswith("<!-- jr-dom"):
            continue
        line = line.replace("`python -m jr_domain.subgroups`", "`SUBGROUPS`")
        line = line.replace("`jrc_dom_subgroups`", "`SUBGROUPS`")
        keep.append(line)
    while keep and not keep[-1].strip():
        keep.pop()
    return "\n".join(keep)


def same_report(result, tool, *args):
    """Assert the R report equals the reference report on the same arguments."""
    r_md = normalise(report_text(result))
    py_md = normalise(run_reference(tool, *args))
    if r_md != py_md:
        import difflib
        diff = "\n".join(difflib.unified_diff(py_md.splitlines(), r_md.splitlines(),
                                               "reference", "R", lineterm=""))
        raise AssertionError("R report differs from the reference:\n" + diff)


def reference_module(name):
    """Import a reference module in-process (jr_domain.<name>)."""
    import importlib
    if REFERENCE_DIR not in sys.path:
        sys.path.insert(0, REFERENCE_DIR)
    return importlib.import_module(f"jr_domain.{name}")
