"""Train 5 models + 2 baselines, tune with purged chronological CV, select on validation, refit,
evaluate on seen/unseen tests and save the versioned artifact. Results are printed as computed."""
import argparse

from _bootstrap import apply_mode

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--quick", action="store_true", help="Fewer tuning iterations (smoke test)")
parser.add_argument("--synthetic-demo", action="store_true")
args = parser.parse_args()
apply_mode(args.synthetic_demo)

import pandas as pd  # noqa: E402

from quantmesh.ml.training import train_all  # noqa: E402

pd.set_option("display.width", 200)
res = train_all(quick=args.quick)
cols = ["Model", "Stage", "Train_RMSE", "Val_RMSE", "Val_MAE", "Val_R2", "Val_Directional_Accuracy",
        "Val_Rank_IC", "Train_Time_s"]
print("\nModel comparison (train -> validation):")
print(res["comparison"][cols].to_string(index=False, float_format=lambda x: f"{x:.5f}"))
print("\nSelection:", res["reason"])
print("\nFrozen test results:")
print(res["final_test"][["Dataset", "Model", "RMSE", "MAE", "R2", "Directional_Accuracy", "Rank_IC", "N_Obs"]]
      .to_string(index=False, float_format=lambda x: f"{x:.5f}"))
print("\nEligibility:", res["eligibility"])
print("Artifact:", res["artifact_path"])
