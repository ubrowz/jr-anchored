"""
Shared check: a script stops at an extra value and at a misspelled option.

Before v5.1.4 many scripts ignored them and continued with the default, so the
user got another analysis than they asked for without a warning.
"""


def check_unknown_arguments(run, script, args):
    r = run(script, *args)
    out = (r.stdout or "") + (r.stderr or "")
    assert r.returncode == 0, f"{script}: the correct command must work:\n{out}"
    for extra in (["zzextra"], ["--zzoption", "5"]):
        r = run(script, *args, *extra)
        out = (r.stdout or "") + (r.stderr or "")
        assert r.returncode != 0, f"{script}: {extra} was ignored:\n{out}"
        assert "Unknown argument" in out and extra[0] in out, \
            f"{script}: expected 'Unknown argument ... {extra[0]}':\n{out}"
