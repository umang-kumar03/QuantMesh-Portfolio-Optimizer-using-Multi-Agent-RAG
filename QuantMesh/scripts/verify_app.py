"""Run Streamlit's UI with real data, exercise both controls and export the actual analysis."""
from _bootstrap import ROOT
from streamlit.testing.v1 import AppTest

from quantmesh.config import get_settings
from quantmesh.ml.registry import model_status
from quantmesh.reports.exports import build_pdf_report, csv_exports


def check(page):
    assert not app.exception, (page, [e.message for e in app.exception])
    assert not app.error, (page, [e.value for e in app.error])


s = get_settings()
assert s.data_mode == "live" and model_status()["trained"]
app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=600).run()
check("Home")
pages = list(app.sidebar.radio[0].options)
assert len(pages) == 11
app.sidebar.radio[0].set_value("Portfolio Builder").run()
check("Portfolio Builder")
assert len(app.slider) == 2
for risk, profile, cap in [(0, "Conservative", 10), (30, "Conservative", 15), (31, "Moderate", 20),
                           (70, "Moderate", 25), (71, "Aggressive", 100), (100, "Aggressive", 35),
                           (50, "Moderate", 30)]:
    app.slider[0].set_value(risk)
    app.slider[1].set_value(cap).run()
    check("Sliders")
    assert profile in [m.value for m in app.metric]
    run = next(b for b in app.button if b.label == "Run Portfolio Analysis")
    assert run.disabled == (cap < 20)
    print("Controls passed", risk, profile, cap)
run.click().run()
check("Analysis")
result = app.session_state["result"]
assert result["status"] == "completed" and result["data"]["data_sources"] == ["yahoo"]
p = result["portfolio"]
print("Recommended", p["recommended"])
bt = p["backtest"]
print(bt["period"], bt["metrics"].to_string(index=False))
assert (p["allocations"][p["recommended"]]["Target_Weight"] <= .300001).all()
out = s.path("reports_dir") / "live"
out.mkdir(parents=True, exist_ok=True)
for name, data in csv_exports(result).items():
    (out / name).write_bytes(data)
(out / "QuantMesh.pdf").write_bytes(build_pdf_report(result))
bt["rebalances"].to_csv(out / "rebalances.csv", index=False)
for page in pages:
    app.sidebar.radio[0].set_value(page).run()
    check(page)
    print("Page passed", page)
