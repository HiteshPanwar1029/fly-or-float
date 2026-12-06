from streamlit.testing.v1 import AppTest

from flyfloat import ROOT


def run():
    return AppTest.from_file(str(ROOT / "app" / "app.py"), default_timeout=30).run()


def test_default_verdicts():
    at = run()
    assert not at.exception
    assert at.subheader[0].value == "Fly it"
    at.selectbox[0].set_value("Keyboards").run()
    assert at.subheader[0].value == "Float it"


def test_all_products_and_origins():
    at = run()
    for p in at.selectbox[0].options:
        at.selectbox[0].set_value(p).run()
        for o in at.selectbox[1].options:
            at.selectbox[1].set_value(o).run()
            assert not at.exception, (p, o)
