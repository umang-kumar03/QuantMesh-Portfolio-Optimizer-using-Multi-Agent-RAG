"""Exercise Streamlit uploader state at the boundary to the existing workflow."""

from streamlit.testing.v1 import AppTest

from quantmesh.config import PROJECT_ROOT


def test_upload_lifecycle(monkeypatch):
    calls = []

    def capture(request, analysis_id, inputs):
        calls.append((request.enable_rag, [name for name, _ in inputs["files"]], inputs["reports"]))
        return {"fatal_error": "Stopped before analysis"}

    monkeypatch.setattr("quantmesh.agents.workflow.run_workflow", capture)
    app = AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=30).run()
    app.slider[0].set_value(61).run()
    csv = ("a.csv", b"Date,Stock", "text/csv")
    excel = ("b.xlsx", b"upload state only", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    pdf = ("a.pdf", b"upload state only", "application/pdf")
    other = ("b.pdf", b"other file", "application/pdf")
    app.session_state["analysis"] = {"previous": True}
    app.file_uploader[1].set_value([csv, excel]).run()
    assert "analysis" not in app.session_state and "outdated" in app.info[0].value
    app.file_uploader[0].set_value([pdf, other]).run()
    app.button(key="clear_reports_upload").click().run()
    assert not app.file_uploader[0].value
    assert [f.name for f in app.file_uploader[1].value] == ["a.csv", "b.xlsx"]
    app.file_uploader[1].set_value([excel]).run()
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
