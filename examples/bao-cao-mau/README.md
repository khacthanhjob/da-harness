# Sample project

Two reports used to develop and try the harness.

- `harness.json`: settings for `Báo cáo bán hàng.pbix`. For the other report, pass `--instance "Báo cáo BOD"` and a separate `--out-dir` (`--output` for `extract_model.py`).
- `design/`: this report's own design rules and theme overrides. The harness itself has none.
- `source/`: the reports.
- `output/`: model metadata, TMDL export, graphs, measure plans and measure dictionary generated from `Báo cáo bán hàng.pbix`.

Run commands from this folder so that `harness.json` is found:

```powershell
cd examples\bao-cao-mau
python ..\..\harness\scripts\automate_measures.py --model-json output\semantic_model.json --list-origins
```
