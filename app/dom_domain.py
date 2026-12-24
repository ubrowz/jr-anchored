"""
dom_domain.py — AI Validation GUI page (the dom module, operating-domain guideline).

A guided workflow through the four stages of the JR Anchored Operating-domain
guideline for AI in medical devices, plus an expert view with every tool and
every parameter on one panel. Pure orchestration: the page collects choices,
builds the command line, and dispatches to the validated R scripts through
jrrun. It computes NOTHING itself; every count, bound, threshold and verdict
comes from the R layer. Reading a table's header and distinct values here only
fills the column and value pick-lists.

Stages and tools:

  1. Domain scan            jrc_dom_profile      what the data cover, and can prove
  2. Validation plan        jrc_clinical_dx_ss   sample size (--method hypothesis --exact)
                            jrc_dom_threshold    certified threshold, frozen here
  3. Data                   jrc_dom_dupcheck     test cases also in the training data
                            jrc_dom_profile      (again, on the test data)
  4. Validation and report  jrc_dom_subgroups    the frozen threshold per subgroup
                            jrc_dom_check        does the run-time check refuse the errors?

Hand-over: the threshold certificate ends with "<!-- jr-dom-threshold: T -->";
the page reads it and fills T into stages 4 (subgroups, domain check).

Reports: each dom script writes a Markdown report and prints
"Report written: <path>"; the page shows and offers it for download, with the
command that produced it (uploaded files are named by their own file name; the
run itself used a session copy).
"""

import os
import re
import shlex
import subprocess
import tempfile
import csv
import glob
import hashlib

import streamlit as st

NONE = "—"
MAX_VALUES = 200          # distinct values offered in a pick-list

DIMENSIONS = ["device", "protocol", "operator", "population", "setting", "reference", "user"]
DIMENSION_TEXT = {
    "device": "Device and settings", "protocol": "Protocol", "operator": "Operator (acquisition)",
    "population": "Population", "setting": "Setting", "reference": "Reference standard",
    "user": "User of the output",
}
DIMENSION_GUESS = {
    "device": ("device", "cart", "machine", "scanner", "model", "vendor"),
    "operator": ("operator", "reader", "technician", "sonographer"),
    "population": ("age", "sex", "gender", "ethnic", "bmi"),
    "setting": ("site", "hospital", "clinic", "centre", "center", "country"),
    "protocol": ("protocol", "sequence", "view"),
}

STAGES = {
    "1 · Domain scan": {
        "tools": ["Data profile"],
        "guide": (
            "Describe where the device will be used, along the seven dimensions: device and settings, "
            "protocol, operator, population, setting, reference standard, user of the output. Then see "
            "what your data cover: the **data profile** counts each part of the domain, finds dimensions "
            "that coincide (their effects cannot be separated), coding errors, and dimensions your data "
            "do not record. Write the result into the *Stage 1* template."),
    },
    "2 · Validation plan": {
        "tools": ["Sample size", "Threshold certificate"],
        "guide": (
            "Write the claim as an operating point (for example sensitivity at least 0.90), size the "
            "study, and fix the decision threshold **before** the validation data are opened. The "
            "**sample size** uses the exact one-sided Clopper-Pearson rule. The **threshold "
            "certificate** chooses the threshold on calibration data so the claim holds, with the stated "
            "confidence, on new cases from the same domain. The certified threshold is carried into "
            "stage 4 automatically."),
    },
    "3 · Data": {
        "tools": ["Duplicate check", "Data profile"],
        "guide": (
            "Check that the test data are independent of the training data. The **duplicate check** "
            "finds shared patient identifiers and byte-identical files. It cannot show shared sources "
            "(two frames of one video, two recordings of one patient): independence also rests on "
            "patient, source, site and date information. Profile the test data to confirm each "
            "subgroup has enough positive patients."),
    },
    "4 · Validation and report": {
        "tools": ["Subgroup report", "Domain check"],
        "guide": (
            "Judge the frozen model in every part of the domain. The **subgroup report** gives each "
            "subgroup met, not met, not shown or too few, with exact bounds and a patient-cluster bound. "
            "The **domain check** tests a run-time check (quality check, out-of-domain detector, "
            "confidence rule): does it refuse the cases on which the model is wrong? It flags silent "
            "failures. Write the result into the *Stage 4* template."),
    },
}
TOOLS = ["Data profile", "Sample size", "Threshold certificate", "Duplicate check",
         "Subgroup report", "Domain check", "Templates"]


# ---------------------------------------------------------------------------
# Inputs (pick-lists only; no statistics)
# ---------------------------------------------------------------------------

def _workdir():
    d = st.session_state.get("dom_tmp")
    if not d or not os.path.isdir(d):
        d = st.session_state["dom_tmp"] = tempfile.mkdtemp(prefix="jr_dom_")
    return d


@st.cache_data(show_spinner=False)
def _table_info(path, mtime):
    """Columns, row count, and per column the distinct values (for pick-lists) and
    whether it looks numeric (to offer band edges). Delimiter from the header line."""
    with open(path, newline="", encoding="utf-8-sig") as fh:
        head = fh.readline()
        delim = max([",", ";", "\t", "|"], key=head.count)
        fh.seek(0)
        rows = list(csv.reader(fh, delimiter=delim))
    if not rows:
        return [], 0, {}
    cols = [c.strip() for c in rows[0]]
    body = [r for r in rows[1:] if any(x.strip() for x in r)]
    info = {}
    for j, c in enumerate(cols):
        vals, num, filled = {}, 0, 0
        for r in body:
            v = r[j].strip() if j < len(r) else ""
            if v == "" or v.lower() in ("na", "nan"):
                continue
            filled += 1
            if len(vals) <= MAX_VALUES:
                vals[v] = vals.get(v, 0) + 1
            try:
                float(v)
                num += 1
            except ValueError:
                pass
        many = len(vals) > MAX_VALUES
        info[c] = {"values": [] if many else sorted(vals, key=lambda v: (-vals[v], v)),
                   "numeric": filled > 0 and num / filled > 0.95, "many": many}
    return cols, len(body), info


def _sample(name):
    return os.path.join(st.session_state["dom_root"], "repos", "dom", "sample_data", name)


def _table_input(key, label="Table (one row per case)", demo="demo_ecg_predictions.csv"):
    """Upload or demo -> dict(path, name, cols, n, info) or None."""
    options = ["Open a file"] + (["Use the demo data"] if demo else [])
    src = st.radio(label, options, horizontal=True, key=f"{key}_src")
    if src == "Use the demo data":
        path, name = _sample(demo), demo
        if demo == "demo_ecg_predictions.csv":
            st.caption("Made-up ECG atrial-fibrillation data with planted problems: cart model C only at "
                       "site 3, shifted scores on cart model B, a domain check that passes cart model B, "
                       "6 test patients also in the training ids.")
    else:
        up = st.file_uploader("CSV, TSV or semicolon-separated", type=["csv", "tsv", "txt"],
                              key=f"{key}_up", label_visibility="collapsed")
        if up is None:
            return None
        data = up.getvalue()
        d = os.path.join(_workdir(), f"{key}_{hashlib.sha256(data).hexdigest()[:12]}")
        os.makedirs(d, exist_ok=True)
        name = os.path.basename(up.name)
        path = os.path.join(d, name)
        if not os.path.exists(path):
            with open(path, "wb") as fh:
                fh.write(data)
    try:
        cols, n, info = _table_info(path, os.path.getmtime(path))
    except (OSError, UnicodeDecodeError, csv.Error) as e:
        st.error(f"Cannot read {name}: {e}")
        return None
    if not cols:
        st.error(f"{name} is empty.")
        return None
    st.caption(f"{name}: {n:,} rows, {len(cols)} columns.")
    return {"path": path, "name": name, "cols": cols, "n": n, "info": info}


def _guess(cols, words):
    for w in words:
        for i, c in enumerate(cols):
            if w in c.lower():
                return i
    return None


def _col(label, cols, key, words=(), optional=False, help=None):
    opts = ([NONE] if optional else []) + cols
    i = _guess(cols, words)
    idx = 0 if i is None else i + (1 if optional else 0)
    v = st.selectbox(label, opts, index=idx, key=key, help=help)
    return None if v == NONE else v


def _values(label, info, col, key, defaults=("1", "true", "yes"), help=None):
    vals = info[col]["values"] if col else []
    pre = [v for v in vals if v.lower() in defaults][:1]
    return st.multiselect(label, vals, default=pre, key=key, help=help)


def _where(key, t, label, default_values=(), words=("role", "split", "set", "partition")):
    """Row filter -> ["COL=V1,V2"]; [] when not wanted; None when wanted but no
    value is chosen (the caller must not run: the script would use all rows)."""
    cols, info = t["cols"], t["info"]
    hit = _guess(cols, words) is not None
    if not st.checkbox(label, value=hit and bool(default_values), key=f"{key}_use"):
        return []
    a, b = st.columns(2)
    with a:
        col = _col("Column", cols, f"{key}_col", words)
    with b:
        if info[col]["many"]:
            chosen = st.text_input("Rows with these values, separated by commas", key=f"{key}_text").strip()
        else:
            vals = info[col]["values"]
            chosen = _join(st.multiselect("Rows with these values", vals,
                                          default=[v for v in vals if v.lower() in default_values],
                                          key=f"{key}_vals_{col}"))
    if not chosen:
        st.error(f"Choose the rows to use in '{col}', or clear the box \u201c{label}\u201d to use all rows.")
        return None
    return [f"{col}={chosen}"]


def _join(vals):
    """Values as the scripts read them: comma-separated, quoted when a value has a comma or quote."""
    return ",".join('"' + v.replace('"', '""') + '"' if "," in v or v.startswith('"') else v for v in vals)


def _dims(key, t, exclude=()):
    """Domain columns -> ["COL[=DIM][:EDGES]", ...]."""
    cols, info = t["cols"], t["info"]
    st.markdown("**Parts of the operating domain**: the columns to break the results down by")
    cand = [c for c in cols if c not in exclude]
    picked = st.multiselect("Domain columns", cand, key=f"{key}_dims", label_visibility="collapsed",
                            placeholder="Choose columns: device, site, operator, age, ...")
    specs = []
    for c in picked:
        guess = next((d for d, ws in DIMENSION_GUESS.items() if any(w in c.lower() for w in ws)), None)
        opts = [NONE] + DIMENSIONS
        a, b = st.columns(2)
        with a:
            dim = st.selectbox(f"{c}: dimension", opts, index=opts.index(guess) if guess else 0,
                               key=f"{key}_dim_{c}",
                               format_func=lambda d: d if d == NONE else
                               f"{DIMENSIONS.index(d) + 1}. {DIMENSION_TEXT[d]}")
        edges = ""
        if info[c]["numeric"] and (info[c]["many"] or len(info[c]["values"]) > 12):
            with b:
                edges = st.text_input(f"{c}: band edges", key=f"{key}_edges_{c}",
                                      placeholder="e.g. 50,70 gives <50, 50 to <70, >=70")
        specs.append(c + ("" if dim == NONE else f"={dim}") +
                     (f":{edges.replace(' ', '')}" if edges.strip() else ""))
    return specs


def _claim(label, key, default=0.90):
    if not st.checkbox(label, value=True, key=f"{key}_on"):
        return None
    return st.number_input(f"{label}: limit", 0.5, 0.999, default, 0.01, format="%.3f", key=key,
                           label_visibility="collapsed")


def _threshold_input(label, key):
    """The frozen threshold: filled in from the certificate, empty (None) without one."""
    if st.session_state.get(key) is None and "dom_frozen_threshold" in st.session_state:
        st.session_state[key] = st.session_state["dom_frozen_threshold"]
    return st.number_input(label, value=None, format="%.15g", key=key, placeholder="from the certificate",
                           help="Filled in when a threshold was certified in this session.")


def _add(argv, *pairs):
    """Append --flag value for every pair whose value is set (lists repeat the flag)."""
    for f, v in pairs:
        if v is None or v == "" or v is False or v == []:
            continue
        if v is True:
            argv.append(f)
        elif isinstance(v, list):
            for x in v:
                argv += [f, str(x)]
        else:
            argv += [f, str(v)]
    return argv


def _more(expert):
    """Advanced settings: inline in the expert view, folded in the guided view."""
    return st.container() if expert else st.expander("More settings")


# ---------------------------------------------------------------------------
# Dispatch through jrrun
# ---------------------------------------------------------------------------

def _run(key, script, argv, shown):
    """Run SCRIPT via jrrun; store report text, output and display command."""
    cfg = st.session_state["dom_cfg"]
    cmd = cfg["BASH_PREFIX"] + [cfg["JRRUN"], script] + [str(a) for a in argv]
    with st.spinner(f"Running {script} via jrrun..."):
        r = subprocess.run(cmd, capture_output=True, encoding="utf-8", errors="replace",
                           cwd=cfg["PROJECT_ROOT"], stdin=subprocess.DEVNULL)
    out = (r.stdout or "") + (r.stderr or "")
    m = re.findall(r"Report written: (.+?\.md)", out)
    text = None
    if r.returncode == 0 and m and os.path.isfile(m[-1]):
        with open(m[-1], encoding="utf-8") as fh:
            text = fh.read()
    display = " ".join([os.path.splitext(script)[0]] +
                       [shlex.quote(shown.get(str(a), str(a))) for a in argv])
    res = {"ok": r.returncode == 0, "code": r.returncode, "output": out, "text": text,
           "path": m[-1] if m else None, "command": display, "script": script}
    st.session_state[key] = res
    return res


def _show(key):
    r = st.session_state.get(key)
    if not r:
        return
    st.markdown("---")
    if not r["ok"]:
        st.error(f"{r['script']} stopped (exit {r['code']}).")
        st.code(r["output"].strip() or "(no output)", language="text")
        st.caption("Command:")
        st.code(r["command"], language="bash", wrap_lines=True)
        return
    a, b = st.columns([3, 1])
    with a:
        st.caption("The same run from the command line (for the traceability section of the report):")
        st.code(r["command"], language="bash", wrap_lines=True)
    with b:
        if r["text"]:
            st.download_button("Download report (.md)", r["text"], key=f"{key}_dl",
                               file_name=os.path.basename(r["path"]), mime="text/markdown",
                               use_container_width=True)
    if r["path"]:
        st.caption(f"Report written to `{r['path']}`. Computed by the validated R layer through jrrun; "
                   "nothing is calculated in this interface.")
    if r["text"]:
        with st.container(border=True):
            st.markdown(r["text"])
    else:
        st.code(r["output"], language="text")


# ---------------------------------------------------------------------------
# Tools
# ---------------------------------------------------------------------------

def _score_label(key, t):
    cols, info = t["cols"], t["info"]
    a, b, c = st.columns(3)
    with a:
        score = _col("Score column", cols, f"{key}_score", ("score", "prob", "conf"))
    with b:
        label = _col("Reference label column", cols, f"{key}_label", ("label", "af", "truth", "target"))
    with c:
        pos = _values("Label values that mean positive", info, label, f"{key}_pos")
    a, b = st.columns(2)
    with a:
        patient = _col("Patient column", cols, f"{key}_pat", ("patient", "subject"), optional=True,
                       help="Records of one patient are not independent; they are counted once.")
    with b:
        lower = st.checkbox("A lower score means positive", key=f"{key}_lower")
    return score, label, pos, patient, lower


def tool_profile(expert):
    st.markdown("#### Data profile")
    st.caption("What a data set covers per domain dimension: counts, positives per subgroup, dimensions "
               "that coincide, clean contrasts, coding errors and dimensions that were not recorded. "
               "Reads the metadata table only.")
    t = _table_input("dpr")
    if not t:
        return
    cols, info = t["cols"], t["info"]
    a, b, c = st.columns(3)
    with a:
        patient = _col("Patient column (the independent unit)", cols, "dpr_pat", ("patient", "subject"),
                       optional=True)
    with b:
        label = _col("Reference label column", cols, "dpr_lab", ("label", "af", "class", "diagnos"),
                     optional=True)
    pos, contains = [], None
    with c:
        if label:
            how = st.radio("Positive class", ["is one of these values", "contains this text"],
                           horizontal=True, key="dpr_how")
            if how.startswith("is"):
                pos = _values("Positive values", info, label, "dpr_pos")
            else:
                contains = st.text_input("Text", key="dpr_cont") or None
    dims = _dims("dpr", t, exclude=[x for x in (patient, label) if x])
    claim = lim = exp = None
    conf, power = 0.95, 0.80
    with _more(expert):
        st.markdown("**Claim** (optional): marks each subgroup *enough*, *underpowered* or *cannot prove*")
        claim = st.radio("Claim", ["none", "a rate of at least", "a failure rate of at most"],
                         horizontal=True, key="dpr_ck", disabled=not label)
        if claim != "none" and label:
            least = claim == "a rate of at least"
            a, b, c, d = st.columns(4)
            lim = a.number_input("Limit", 0.001, 0.999, 0.90 if least else 0.10, 0.01, format="%.3f",
                                 key=f"dpr_lim_{least}")
            exp = b.number_input("Expected true rate", 0.0, 1.0, 0.95 if least else 0.05, 0.01,
                                 format="%.3f", key=f"dpr_exp_{least}")
            conf = c.number_input("Confidence (one-sided)", 0.80, 0.999, 0.95, 0.005, format="%.3f",
                                  key="dpr_conf")
            power = d.number_input("Probability of success", 0.5, 0.99, 0.80, 0.05, key="dpr_pow")
    if not dims:
        st.warning("Choose at least one domain column.")
    if st.button("▶  Make the profile", type="primary", key="dpr_go", disabled=not dims):
        argv = _add([t["path"]], ("--patient", patient), ("--label", label),
                    ("--positive", _join(pos) if pos else None), ("--positive-contains", contains),
                    ("--dim", dims))
        if lim is not None:
            _add(argv, ("--claim-at-least" if claim == "a rate of at least" else "--claim-at-most", lim),
                 ("--expected", exp), ("--confidence", conf), ("--power", power))
        _run("dpr_res", "jrc_dom_profile.R", argv, {t["path"]: t["name"]})
    _show("dpr_res")


def tool_samplesize(expert):
    st.markdown("#### Sample size")
    st.caption("How many reference-positive and reference-negative patients a claim on sensitivity and "
               "specificity needs: exact one-sided Clopper-Pearson rule (jrc_clinical_dx_ss --exact). A "
               "failure-rate claim of at most 10 % is entered as a goal of 0.90.")
    a, b = st.columns(2)
    sens_goal = a.number_input("Sensitivity goal (at least)", 0.50, 0.999, 0.90, 0.01, format="%.3f",
                               key="dss_sg")
    sens_exp = b.number_input("Expected sensitivity", 0.50, 1.0, 0.95, 0.01, format="%.3f", key="dss_se",
                              help="From earlier results. An optimistic value gives a study that fails.")
    a, b = st.columns(2)
    spec_goal = a.number_input("Specificity goal (at least)", 0.50, 0.999, 0.90, 0.01, format="%.3f",
                               key="dss_pg")
    spec_exp = b.number_input("Expected specificity", 0.50, 1.0, 0.95, 0.01, format="%.3f", key="dss_pe")
    prev = st.number_input("Prevalence in the intended-use population", 0.001, 0.999, 0.20, 0.01,
                           format="%.3f", key="dss_prev", help="Converts the per-arm sizes into a total.")
    conf, power = 0.95, 0.80
    with _more(expert):
        a, b = st.columns(2)
        conf = a.number_input("Confidence (one-sided)", 0.80, 0.999, 0.95, 0.005, format="%.3f",
                              key="dss_conf")
        power = b.number_input("Probability of success (power)", 0.5, 0.99, 0.80, 0.05, key="dss_pow")
    if st.button("▶  Compute sample size", type="primary", key="dss_go"):
        argv = ["--method", "hypothesis", "--exact", "--sens-expected", sens_exp, "--spec-expected", spec_exp,
                "--sens-goal", sens_goal, "--spec-goal", spec_goal, "--prevalence", prev,
                "--alpha", round(1 - conf, 6), "--sides", 1, "--power", power]
        _run("dss_res", "jrc_clinical_dx_ss.R", argv, {})
    _show("dss_res")


def tool_threshold(expert):
    st.markdown("#### Threshold certificate")
    st.caption("Choose the decision threshold on calibration data so the claim holds, with the stated "
               "confidence, on new cases from the same domain. Freeze it before the validation data are "
               "opened; it is carried into the subgroup report and the domain check.")
    t = _table_input("dth")
    if not t:
        return
    score, label, pos, patient, lower = _score_label("dth", t)
    where = _where("dth_where", t, "Use only the calibration rows", ("calibration",))
    a, b = st.columns(2)
    with a:
        sens = _claim("Sensitivity at least", "dth_sens")
    with b:
        spec = _claim("Specificity at least", "dth_spec")
    conf, boot = 0.95, 1000
    with _more(expert):
        a, b = st.columns(2)
        conf = a.number_input("Confidence (one-sided)", 0.80, 0.999, 0.95, 0.005, format="%.3f",
                              key="dth_conf")
        boot = b.number_input("Patient resamples for the stability range (0 skips it)", 0, 20000, 1000,
                              100, key="dth_boot")
    if st.button("▶  Certify", type="primary", key="dth_go", disabled=not (sens or spec) or where is None):
        argv = _add([t["path"], "--score", score, "--label", label], ("--positive", pos),
                    ("--patient", patient), ("--lower-is-positive", lower), ("--where", where),
                    ("--sensitivity-at-least", sens), ("--specificity-at-least", spec),
                    ("--confidence", conf), ("--boot", int(boot)))
        r = _run("dth_res", "jrc_dom_threshold.R", argv, {t["path"]: t["name"]})
        m = re.search(r"<!-- jr-dom-threshold: ([-+0-9.eE]+) -->", r["text"] or "")
        if m:
            st.session_state["dom_frozen_threshold"] = float(m.group(1))
            for k in ("dsg_thr", "dck_thr"):
                st.session_state[k] = float(m.group(1))
        else:                                # an earlier threshold belongs to another claim or table
            for k in ("dom_frozen_threshold", "dsg_thr", "dck_thr"):
                st.session_state.pop(k, None)
            st.warning("This run certified no threshold, so none is frozen for stage 4.")
    if "dom_frozen_threshold" in st.session_state:
        st.success(f"Frozen threshold for stage 4: **{st.session_state['dom_frozen_threshold']!r}**")
    _show("dth_res")


def tool_dupcheck(expert):
    st.markdown("#### Duplicate check")
    st.caption("Whether test cases also occur in the training data: shared patient identifiers, or "
               "byte-identical files. It finds copies, not shared sources: also compare sources, sites "
               "and dates.")
    kind = st.radio("Check", ["ids", "files"], horizontal=True, key="ddc_kind",
                    format_func={"ids": "Patient identifiers", "files": "Identical files"}.get)
    shown, argv = {}, None
    review, pairs = 10, False
    if kind == "ids":
        st.markdown("**Training data**")
        ref = _table_input("ddc_ref", "Training table", demo="demo_train_ids.csv")
        st.markdown("**Test data**")
        test = _table_input("ddc_test", "Test table")
        if not (ref and test):
            return
        common = [c for c in ref["cols"] if c in test["cols"]]
        if not common:
            st.error("The two tables share no column name; rename the identifier column so they match.")
            return
        column = _col("Identifier column (in both tables)", common, "ddc_col", ("patient", "subject", "id"))
        tname = os.path.splitext(test["name"])[0]
        argv = ["ids", "--reference", ref["path"], "--test", f"{tname}={test['path']}", "--column", column]
        shown = {ref["path"]: ref["name"], f"{tname}={test['path']}": f"{tname}={test['name']}"}
    else:
        st.caption("Folders on this computer (searched recursively), a single file, or a `.lst` file "
                   "listing one path per line. They are read in place, not copied.")
        reference = st.text_input("Training folder", key="ddc_refdir", placeholder="/path/to/train").strip()
        lines = st.text_area("Test folders, one per line, as NAME=PATH", key="ddc_tests",
                             placeholder="siteB=/path/to/siteB\nsiteC=/path/to/siteC")
        tests = [x.strip() for x in lines.splitlines() if x.strip()]
        bad = [p for p in [reference] + [x.split("=", 1)[-1] for x in tests] if p and not os.path.exists(p)]
        if bad:
            st.error("Not found: " + ", ".join(bad))
            return
        if not (reference and tests):
            return
        argv = ["files", "--reference", reference]
        for x in tests:
            argv += ["--test", x]
    with _more(expert):
        a, b = st.columns(2)
        review = a.number_input("Rows listed per set", 0, 1000, 10, key="ddc_review")
        pairs = b.checkbox("Also write every matched pair to a CSV", key="ddc_pairs")
    if st.button("▶  Run the check", type="primary", key="ddc_go"):
        _add(argv, ("--review", int(review)), ("--pairs", pairs))
        _run("ddc_res", "jrc_dom_dupcheck.R", argv, shown)
    _show("ddc_res")


def tool_subgroups(expert):
    st.markdown("#### Subgroup report")
    st.caption("Judge one frozen threshold in every part of the operating domain: met, not met, not "
               "shown or too few, with exact bounds and a patient-cluster bound.")
    t = _table_input("dsg")
    if not t:
        return
    score, label, pos, patient, lower = _score_label("dsg", t)
    where = _where("dsg_where", t, "Use only the validation rows", ("test", "validation"))
    a, b, c = st.columns(3)
    with a:
        thr = _threshold_input("Frozen threshold (from the certificate)", "dsg_thr")
    with b:
        sens = _claim("Sensitivity at least", "dsg_sens")
    with c:
        spec = _claim("Specificity at least", "dsg_spec")
    dims = _dims("dsg", t, exclude=[x for x in (score, label, patient) if x])
    if not dims:
        st.warning("Choose the columns that describe the domain; without them only the whole set is judged.")
    conf, boot = 0.95, 2000
    with _more(expert):
        a, b = st.columns(2)
        conf = a.number_input("Confidence (one-sided)", 0.80, 0.999, 0.95, 0.005, format="%.3f",
                              key="dsg_conf")
        boot = b.number_input("Cluster bootstrap resamples (0: skip)", 0, 20000, 2000, 100,
                              key="dsg_boot")
    if st.button("▶  Make the report", type="primary", key="dsg_go",
                 disabled=thr is None or where is None):
        argv = _add([t["path"], "--score", score, "--label", label, "--threshold", repr(float(thr))],
                    ("--positive", pos), ("--patient", patient), ("--lower-is-positive", lower),
                    ("--where", where), ("--sensitivity-at-least", sens), ("--specificity-at-least", spec),
                    ("--dim", dims), ("--confidence", conf), ("--boot", int(boot)))
        _run("dsg_res", "jrc_dom_subgroups.R", argv, {t["path"]: t["name"]})
    _show("dsg_res")


def tool_check(expert):
    st.markdown("#### Domain check")
    st.caption("Does a run-time check (quality check, out-of-domain detector, confidence rule) refuse "
               "the cases on which the model is wrong? Flags silent failures: parts of the domain the "
               "check lets through while the model fails there.")
    t = _table_input("dck")
    if not t:
        return
    cols, info = t["cols"], t["info"]
    argv = [t["path"]]
    ready = True
    st.markdown("**When is the model wrong?**")
    how = st.radio("From", ["a score, a label and the frozen threshold", "the model's output and the label",
                            "a right/wrong column"], horizontal=True, key="dck_how",
                   label_visibility="collapsed")
    if how.startswith("a score"):
        a, b, c, d = st.columns(4)
        with a:
            sc = _col("Score column", cols, "dck_score", ("score", "prob"))
        with b:
            lb = _col("Label column", cols, "dck_label", ("label", "af", "truth"))
        with c:
            pos = _values("Positive values", info, lb, "dck_pos")
        with d:
            thr = _threshold_input("Frozen threshold", "dck_thr")
        lower = st.checkbox("A lower score means positive", key="dck_lower")
        _add(argv, ("--score", sc), ("--label", lb), ("--positive", pos), ("--threshold", None if thr is None else repr(float(thr))),
             ("--lower-is-positive", lower))
        ready = thr is not None
    elif how.startswith("the model"):
        a, b = st.columns(2)
        with a:
            pr = _col("Output column", cols, "dck_pred", ("pred", "output"))
        with b:
            lb = _col("Label column", cols, "dck_label2", ("label", "truth"))
        _add(argv, ("--pred", pr), ("--label", lb))
    else:
        a, b = st.columns(2)
        with a:
            cc = _col("Right/wrong column", cols, "dck_corr", ("correct", "right"))
        with b:
            ok = _values("Values that mean right", info, cc, "dck_okv")
        _add(argv, ("--correct", cc), ("--correct-value", ok))
    st.markdown("**The check**")
    a, b = st.columns(2)
    with a:
        chk = _col("Check column", cols, "dck_check", ("distance", "domain", "quality", "conf"))
    with b:
        kind = st.radio("It is", ["a number with a cut", "a pass/fail verdict"], horizontal=True,
                        key="dck_kind")
    if kind == "a pass/fail verdict":
        acc = _values("Values that mean pass", info, chk, "dck_acc", ("pass", "ok", "1", "true", "yes"))
        ready = ready and bool(acc)
        _add(argv, ("--check", chk), ("--accept-values", acc))
    else:
        a, b, c = st.columns(3)
        with a:
            ind = st.radio("Passes when the value is", ["low (a distance)", "high (a confidence)"],
                           key="dck_ind")
        with b:
            cutmode = st.radio("Cut", ["set on some rows", "a fixed value"], key="dck_cutmode")
        _add(argv, ("--check", chk), ("--in-domain", "low" if ind.startswith("low") else "high"))
        with c:
            if cutmode == "a fixed value":
                cut = st.number_input("Cut", value=1.0, format="%.15g", key="dck_cut")
                _add(argv, ("--cut", repr(float(cut))))
            else:
                share = st.number_input("Share of those rows that passes", 0.5, 1.0, 0.95, 0.01,
                                        key="dck_share")
        if cutmode == "set on some rows":
            cw = _where("dck_cuton", t, "Rows the cut is set on (e.g. the calibration rows)",
                        ("calibration",))
            if not cw:
                st.caption("Choose the rows the cut is set on.")
            ready = ready and bool(cw)
            _add(argv, ("--cut-on", cw[0] if cw else None), ("--pass-share", share))
    st.markdown("**What to evaluate**")
    a, b = st.columns(2)
    with a:
        patient = _col("Patient column", cols, "dck_pat", ("patient", "subject"), optional=True)
    with b:
        lim = st.number_input("Claim: error among passed cases at most (0 = no claim)", 0.0, 0.5, 0.05, 0.01,
                              key="dck_lim")
    where = _where("dck_where", t, "Evaluate only some rows (e.g. the validation rows)",
                   ("test", "validation", "external"))
    ref = _where("dck_ref", t, "Compare subgroups with a familiar part of the domain", (),
                 words=("device", "cart", "model", "site"))
    if where is None or ref is None:
        ready = False
    if ref and len(next(csv.reader([ref[0].split("=", 1)[1]]))) > 1:
        st.error("The familiar part of the domain is one value; choose one.")
        ready = False
    dims = _dims("dck", t)
    if not dims:
        st.warning("Choose the columns that describe the domain. A silent failure shows only per subgroup.")
    conf, boot = 0.95, 2000
    with _more(expert):
        a, b = st.columns(2)
        conf = a.number_input("Confidence (one-sided)", 0.80, 0.999, 0.95, 0.005, format="%.3f",
                              key="dck_conf")
        boot = b.number_input("Cluster bootstrap resamples (0: skip)", 0, 20000, 2000, 100,
                              key="dck_boot")
    if st.button("▶  Evaluate the check", type="primary", key="dck_go", disabled=not ready):
        _add(argv, ("--patient", patient), ("--where", where), ("--reference", ref[0] if ref else None),
             ("--error-at-most", lim or None), ("--dim", dims), ("--confidence", conf),
             ("--boot", int(boot)))
        _run("dck_res", "jrc_dom_check.R", argv, {t["path"]: t["name"]})
    _show("dck_res")


def tool_templates(expert):
    st.markdown("#### Templates")
    root = st.session_state["dom_root"]
    files = sorted(glob.glob(os.path.join(root, "repos", "dom", "templates", "*.md")))
    if not files:
        st.info("The stage templates (domain scan, validation plan, validation report) are not installed.")
        return
    f = st.selectbox("Template", files, key="dtp_file",
                     format_func=lambda p: os.path.splitext(os.path.basename(p))[0].replace("_", " "))
    with open(f, encoding="utf-8") as fh:
        text = fh.read()
    st.download_button(f"Download {os.path.basename(f)}", text, file_name=os.path.basename(f),
                       mime="text/markdown", key="dtp_dl")
    with st.container(border=True):
        st.markdown(text)


TOOL_FN = {
    "Data profile": tool_profile, "Sample size": tool_samplesize,
    "Threshold certificate": tool_threshold, "Duplicate check": tool_dupcheck,
    "Subgroup report": tool_subgroups, "Domain check": tool_check, "Templates": tool_templates,
}


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def render_dom_domain(*, JRRUN, BASH_PREFIX, PROJECT_ROOT):
    """Entry point called from jr_app.py when the AI Validation page is active."""
    st.session_state["dom_cfg"] = {"JRRUN": JRRUN, "BASH_PREFIX": list(BASH_PREFIX),
                                   "PROJECT_ROOT": PROJECT_ROOT}
    st.session_state["dom_root"] = PROJECT_ROOT
    st.markdown("## AI validation in the use domain")
    st.markdown("Does the AI component perform where it will be used, not only on the data it was "
                "tested on?")
    st.caption("Follows the JR Anchored Operating-domain guideline for AI in medical devices. Every result "
               "comes from the validated R scripts through jrrun. Uploaded files are copied to a temporary "
               "folder on this computer.")
    mode = st.radio("Mode", ["Guided workflow (stages 1 to 4)", "Expert (all tools, all parameters)"],
                    horizontal=True, key="dom_mode", label_visibility="collapsed")
    st.markdown("---")
    if mode.startswith("Guided"):
        stage = st.radio("Stage", list(STAGES), horizontal=True, key="dom_stage")
        st.info(STAGES[stage]["guide"])
        tools = STAGES[stage]["tools"] + ["Templates"]
        tool = st.radio("Tool", tools, horizontal=True, key=f"dom_tool_{stage[0]}")
        st.markdown("---")
        TOOL_FN[tool](False)
    else:
        tool = st.selectbox("Tool", TOOLS, key="dom_tool_expert")
        TOOL_FN[tool](True)
