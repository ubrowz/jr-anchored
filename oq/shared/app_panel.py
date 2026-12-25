"""
Runs the analysis panels of app/jr_app.py without a browser.

A stand-in for Streamlit returns the default of every field (or the value given
in `values`), and `command` returns the jrrun command that the Run button would
start. The tests of the scripts do not see a wrong label, unit or default in the
app; these do.
"""

import importlib.util
import os
import sys
import types

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class _Stop(Exception):
    pass


class _State(dict):
    __getattr__ = dict.get

    def __setattr__(self, key, value):
        self[key] = value


class _Page:
    """Every Streamlit call the panels use; anything else does nothing."""

    def __init__(self, ctl):
        self._ctl = ctl

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def __bool__(self):
        return False

    def __call__(self, *args, **_):
        return args[0] if args and callable(args[0]) else self      # also serves as a decorator

    def __getattr__(self, name):
        ctl = self._ctl

        def field(label, default):
            ctl["fields"][label] = default
            return ctl["values"].get(label, default)

        def choice(label, options, index=0, **_):
            options = list(options)
            if "sample" in label.lower():
                wanted = ctl["samples"].pop(0) if ctl["samples"] else None
                return wanted if wanted in options else options[0]
            return field(label, options[index] if index is not None and options else None)

        def stop():
            raise _Stop

        def error(text, *_, **__):
            ctl["messages"].append(str(text))

        known = {
            "session_state": ctl["state"],
            "sidebar": self,
            "columns": lambda spec, *_, **__: [_Page(ctl) for _ in range(spec if isinstance(spec, int) else len(spec))],
            "text_input": lambda label, value="", **_: field(label, value),
            "number_input": lambda label, min_value=None, max_value=None, value=None, *_, **__: field(label, value),
            "selectbox": choice,
            "radio": choice,
            "multiselect": lambda label, options, default=None, **_: list(default or []),
            "checkbox": lambda *_, **__: False,
            "file_uploader": lambda *_, **__: None,
            "button": lambda label, *_, **k: ctl["press"] and "Run " in label and not k.get("disabled"),
            "error": error,
            "info": error,
            "stop": stop,
        }
        return known.get(name, lambda *_, **__: _Page(ctl))


def load():
    """The app module, with the stand-in in place of Streamlit."""
    ctl = {"fields": {}, "values": {}, "samples": [], "messages": [], "press": False, "state": _State()}
    page = _Page(ctl)
    fake = types.ModuleType("streamlit")
    with open(os.path.join(ROOT, "admin", "streamlit_version.txt"), encoding="utf-8") as fh:
        fake.__version__ = fh.read().strip()
    fake.__path__ = []
    fake.__getattr__ = lambda name: getattr(page, name)
    components = types.ModuleType("streamlit.components")
    v1 = types.ModuleType("streamlit.components.v1")
    v1.html = lambda *_, **__: None
    components.v1 = v1
    fake.components = components
    sys.modules.update({"streamlit": fake, "streamlit.components": components, "streamlit.components.v1": v1})
    sys.path.insert(0, os.path.join(ROOT, "app"))
    spec = importlib.util.spec_from_file_location("jr_app", os.path.join(ROOT, "app", "jr_app.py"))
    app = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(app)
    except _Stop:
        pass
    return app, ctl


def command(app, ctl, script, values=None, samples=()):
    """(arguments after the script name or None when Run is blocked, fields, messages)"""
    module, name, cfg = next((m, n, c) for m, d in app.CATALOGUE.items() for n, c in d.items() if c["script"] == script)
    ctl.update(fields={}, values=dict(values or {}), samples=list(samples), messages=[], press=True)
    seen = []

    class Result:
        returncode, stdout, stderr = 1, "", ""

    real = app.subprocess.run
    app.subprocess.run = lambda cmd, *_, **__: (seen.append(cmd), Result)[1]
    try:
        app.render_script_panel(module, name, cfg, cfg["param_type"])
    except _Stop:
        pass
    finally:
        app.subprocess.run = real
        ctl["press"] = False
    args = seen[0][seen[0].index(script) + 1:] if seen else None
    return args, dict(ctl["fields"]), list(ctl["messages"])
