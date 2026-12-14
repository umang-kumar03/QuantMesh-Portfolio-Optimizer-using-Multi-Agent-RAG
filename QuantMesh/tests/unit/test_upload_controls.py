"""Exercise Streamlit uploader state at the boundary to the existing workflow."""

from io import BytesIO

import pandas as pd
from streamlit.testing.v1 import AppTest

from quantmesh.config import PROJECT_ROOT


def test_upload_lifecycle(monkeypatch, panel):
    calls = []

    def capture(request, analysis_id, inputs):
        calls.append((request.enable_rag, [name for name, _ in inputs["files"]], inputs["reports"]))
        return {"fatal_error": "Stopped before analysis"}

    monkeypatch.setattr("quantmesh.agents.workflow.run_workflow", capture)
    app = AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=30).run()
    stocks, market = panel
    app.multiselect[0].set_value(list(stocks.Stock.unique())).run()
    app.selectbox[0].set_value(2).run()
    app.slider[0].set_value(61).run()
    assert app.selectbox[0].value == 2 and not app.selectbox[0].disabled
    book = BytesIO()
    stocks.to_excel(book, index=False)
    csv = ("a.csv", b"Date,Stock", "text/csv")
    excel = ("b.xlsx", book.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    pdf = ("a.pdf", b"upload state only", "application/pdf")
    other = ("b.pdf", b"other file", "application/pdf")
    app.session_state["analysis"] = {"previous": True}
    app.file_uploader[1].set_value([csv, excel]).run()
    assert "analysis" not in app.session_state and "outdated" in app.info[0].value
    assert app.selectbox[0].disabled and app.error
    app.file_uploader[0].set_value([pdf, other]).run()
    app.button(key="clear_reports_upload").click().run()
    assert not app.file_uploader[0].value
    assert [f.name for f in app.file_uploader[1].value] == ["a.csv", "b.xlsx"]
    app.file_uploader[1].set_value([excel]).run()
    assert app.selectbox[0].disabled and "Auto-detected" in app.selectbox[0].value
    assert any("400 shared dates" in c.value and "separately" in c.value for c in app.caption)
    app.button[0].click().run()
    assert calls[-1] == (False, ["b.xlsx"], [])
    app.file_uploader[1].set_value([csv, excel]).run()
    app.file_uploader[0].set_value([pdf]).run()
    app.button(key="clear_market_upload").click().run()
    assert [f.name for f in app.file_uploader[0].value] == ["a.pdf"]
    app.file_uploader[0].set_value([]).run()
    app.button[0].click().run()
    assert calls[-1] == (False, [], [])
    assert app.slider[0].value == 61 and not app.exception
    assert not app.selectbox[0].disabled and app.selectbox[0].value == 2
    for n in (220, 320):
        sub = market.head(n)
        combined = pd.concat([stocks, sub.assign(Stock="^NSEI")])
        app.file_uploader[1].set_value([("same.csv", combined.to_csv(index=False).encode(), "text/csv")]).run()
        assert any(f"{n} shared dates" in c.value and f"{sub.Date.max():%d %b %Y}" in c.value for c in app.caption)
    app.file_uploader[1].set_value([]).run()
    assert not app.selectbox[0].disabled and app.selectbox[0].value == 2
