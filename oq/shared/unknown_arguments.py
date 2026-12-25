"""
Shared check: a script stops at an extra value and at a misspelled option.

Before v5.1.4 many scripts ignored them and continued with the default, so the
user got another analysis than they asked for without a warning.
"""

# These read their required values first and refuse an option in that place with a message about the value.
VALUE_CHECKED_FIRST = {
    "jrc_cap_normal.R", "jrc_cap_nonnormal.R", "jrc_cap_sixpack.R", "jrc_convert_csv.py", "jrc_convert_txt.py",
    "jrc_rdt_verify.R", "jrc_shelf_life_arrhenius.R", "jrc_shelf_life_extrapolate.R", "jrc_shelf_life_linear.R",
    "jrc_shelf_life_q10.R"}


def check_unknown_arguments(run, script, args):
    r = run(script, *args)
    out = (r.stdout or "") + (r.stderr or "")
    assert r.returncode == 0, f"{script}: the correct command must work:\n{out}"
    calls = [(args, ["zzextra"]), (args, ["--zzoption", "5"])]
    # In the place of the last value: the number of arguments is then allowed, only the "--" gives it away.
    values = list(args)
    while len(values) > 1 and values[-2].startswith("--"):
        values = values[:-2]
    if values:
        calls.append((values[:-1], ["--zzoption"]))
    for before, extra in calls:
        r = run(script, *before, *extra)
        out = (r.stdout or "") + (r.stderr or "")
        assert r.returncode != 0, f"{script}: {extra} was ignored:\n{out}"
        if before != args and script in VALUE_CHECKED_FIRST:
            continue
        assert "Unknown argument" in out and extra[0] in out, \
            f"{script}: expected 'Unknown argument ... {extra[0]}':\n{out}"
