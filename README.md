# SG Weather Sentinel - student project (4-day bootcamp)

Read a Singapore sensor log, find anomalies with the **z-score**, predict them **30 minutes early** with a
**Random Forest**, and send **WhatsApp and Gmail alerts**.

**Start here: open [`bootcamp.html`](bootcamp.html) in your browser** (4-day plan, formulas, checkpoints, rubric).

> All data is simulated for training - not official weather data or warnings.

## Quick start (15 minutes)

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1                 # macOS/Linux: source .venv/bin/activate
python -m pip install -r requirements.txt
python check_progress.py                   # shows your next TODO
jupyter lab                                # open notebooks/day1_parse_and_clean.ipynb
```

### Reproducing the tested Day 1–3 results

The verified Windows environment uses Python 3.13.9, scikit-learn 1.9.0, pandas 2.3.3 and NumPy 2.3.5. To use the tested Anaconda interpreter:

```powershell
& "D:\Anaconda\python.exe" -c "import sys, sklearn; print(sys.version); print(sklearn.__version__)"
& "D:\Anaconda\python.exe" -m pytest tests\test_day1_parse_and_clean.py tests\test_day2_zscore.py tests\test_day3_predict.py tests\test_track_b.py -q
```

To create a separate environment using the tested interpreter:

```powershell
& "D:\Anaconda\python.exe" -m venv .venv
& ".\.venv\Scripts\python.exe" -m pip install -r requirements.txt "scikit-learn==1.9.0"
& ".\.venv\Scripts\python.exe" -m ipykernel install --user --name sg-weather-sentinel-190 --display-name "SG Weather Sentinel (scikit-learn 1.9.0)"
```

Select that kernel in the notebook. Kernel registration installs a user-level Jupyter kernel spec; it does not change the base Anaconda packages.

Scikit-learn 1.9.0 itself requires Python 3.11 or newer; the project's declared Python minimum remains 3.10, whose compatible dependency combination and Day 3 results have not been verified here. The unpinned requirements do not guarantee the same model results. Restart a running notebook kernel after changing packages; saved notebook outputs may reflect an older environment. See [PROJECT_JOURNEY.md](PROJECT_JOURNEY.md) for the versioned results and limitations.

### Default pipeline input

`python run_pipeline.py` now uses the Track B builder in `scripts/track_b/build.py` to parse the raw log and build both the line table and cleaned station-time grid **in memory**. The pipeline does not depend on previously generated Track B CSVs. It uses the line table for legacy `WARNING`/`CRITICAL` alarm matching and the grid for anomalies, predictions, alerts, and the report. The builder's `was_filled` diagnostic remains available to Track B's optional CSV build, but is excluded from the pipeline's existing clean-grid output.

Running `python scripts/track_b/build.py` separately still writes the optional Track B line, grid, and rejected-line CSVs under `outputs/`. The main pipeline command, dry-run default, live-alert option, and output filenames are unchanged.

## The four days

| Day | Notebook | You write in `src/sentinel/` |
|---|---|---|
| 1 | `day1_parse_and_clean.ipynb` | `log_parser.py`, `cleaning.py` |
| 2 | `day2_zscore_anomalies.ipynb` | `anomalies.py` |
| 3 | `day3_predict_30min.ipynb` | `features.py`, `model.py` |
| 4 | `day4_alerts_and_report.ipynb` | `alerts.py` |

## Commands

| Command | What it does |
|---|---|
| `python check_progress.py` | progress per day and the next TODO |
| `python -m pytest tests/test_day2_zscore.py -v` | one day's tests with details |
| `python run_pipeline.py` | everything, dry run - report in `outputs/report.html` |
| `python run_pipeline.py --test-alert --live` | send ONE test alert to your phone and inbox (needs `.env`) |
| `python run_pipeline.py --live` | send the first 3 alerts by WhatsApp and Gmail |

For live alerts copy `.env.example` to `.env` and fill in your own Gmail App Password and Twilio sandbox details.
**Never share or commit `.env`.**

## Folder

```
bootcamp.html           the 4-day guide
data/raw/sg_sensor_logs.txt   the log you analyse (4.2 MB)
data/README.md          data card
data/checkpoints/       catch-up files (loaded automatically by the notebooks)
notebooks/              day 1-4
src/sentinel/           the package you build (TODOs inside)
tests/                  tests per day
analyst_notes.md        your findings - included in the report
outputs/, logs/         created by run_pipeline.py
```
