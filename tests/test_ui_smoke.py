"""Runs the real Streamlit app headlessly on an empty database: home page, every module, both languages."""
import pathlib
import pytest

pytest.importorskip("streamlit.testing.v1")
from streamlit.testing.v1 import AppTest  # noqa: E402
from views._shell import MODULES  # noqa: E402

APP = str(pathlib.Path(__file__).resolve().parents[1] / "app.py")
IDS = [m["id"] for m in MODULES]


@pytest.fixture
def app(tmp_path, monkeypatch):
    import config
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "ui.db")
    return AppTest.from_file(APP, default_timeout=90)


@pytest.mark.parametrize("lang", ["EN", "FR"])
def test_home_and_every_module(app, lang):
    at = app.run()
    if lang == "FR":
        at.radio(key="lang_choice").set_value("FR").run()
    assert not at.exception
    for mid in IDS:
        at.button(key=f"open_{mid}").click().run()      # card on the home page
        assert not at.exception, f"{lang} / {mid}: {[e.value[:200] for e in at.exception]}"
        assert at.session_state["module"] == mid
        at.button(key="home").click().run()
        assert at.session_state["module"] is None and not at.exception


def test_module_bar_switches_directly(app):
    at = app.run()
    at.button(key="open_refs").click().run()
    for mid in IDS[1:]:
        at.button(key=f"go_{mid}").click().run()          # horizontal bar while a module is open
        assert at.session_state["module"] == mid and not at.exception


def test_french_home(app):
    at = app.run()
    at.radio(key="lang_choice").set_value("FR").run()
    html = " ".join(m.value for m in at.markdown)
    assert "Mode local" in html and "Étape 1" in html and "Classification ISIC" in html
    at.button(key="open_refs").click().run()
    assert any("Données de référence" in h.value for h in at.subheader)
