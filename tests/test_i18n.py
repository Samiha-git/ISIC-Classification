"""Every static UI string passed to a wrapped Streamlit call must have a French translation."""
import ast
import pathlib
import pytest
from utils.translations_fr import FR
from utils.i18n import WRAPPED

ROOT = pathlib.Path(__file__).resolve().parents[1]
FILES = [ROOT / "app.py"] + sorted((ROOT / "views").glob("*.py"))


def _collect():
    static, dynamic = {}, []
    for f in FILES:
        for n in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in WRAPPED and n.args:
                a = n.args[0]
                items = a.elts if isinstance(a, ast.List) and n.func.attr == "tabs" else [a]
                for e in items:
                    if isinstance(e, ast.Constant) and isinstance(e.value, str):
                        v = e.value
                        if "<" in v or sum(c.isalpha() for c in v) < 3:
                            continue
                        static[v] = f"{f.name}:{n.lineno}"
                    elif isinstance(e, (ast.JoinedStr, ast.BinOp)):
                        if n.func.attr == "markdown" and any(isinstance(c, ast.Constant) and isinstance(c.value, str)
                                                             and "<" in c.value for c in ast.walk(e)):
                            continue  # HTML blocks call tr() explicitly inside the f-string
                        dynamic.append(f"{f.name}:{n.lineno}")
    return static, dynamic


def test_all_static_strings_translated():
    static, _ = _collect()
    missing = {s: w for s, w in static.items() if s not in FR}
    assert not missing, "Missing FR translations:\n" + "\n".join(f"{w}  {s!r}" for s, w in missing.items())


def test_no_untranslatable_dynamic_strings():
    _, dynamic = _collect()
    assert not dynamic, f"Dynamic strings must use tr(template).format(): {dynamic}"


def test_placeholders_match():
    import re
    ph = lambda s: sorted(re.findall(r"\{(\w+)\}", s))
    bad = [k for k, v in FR.items() if ph(k) != ph(v)]
    assert not bad, bad


def test_module_titles_and_descriptions_translated():
    from views._shell import MODULES
    missing = [t for m in MODULES for t in (m["title"], m["desc"]) if t not in FR]
    assert not missing, missing
