# Project journey

> **Evidence note.** This document separates repository facts from saved notebook outputs, test expectations, report claims, Git history, and calculations recorded in a prior conversation. “Observed” means present in a saved artifact or actually computed in that conversation; a test assertion or notebook exercise is not itself proof that the check passed. The sensor data is simulated, not official weather data.

## Overview

SG Weather Sentinel turns a text log from six simulated Singapore monitoring stations into a regular time series, identifies unusual readings, predicts anomalies up to 30 minutes ahead, and is designed to create email and WhatsApp alerts. The input is [sg_sensor_logs.txt](data/raw/sg_sensor_logs.txt): 24,747 lines covering 1–14 November 2026, with a reading step every 10 minutes. The [project brief](bootcamp.html) and [README](README.md) describe the four-day progression; the [data card](data/README.md) describes the sources, stations, and synthetic events.

The table-building problem has two useful output grains:

1. A **line table** preserves the parsed message, source, level, location, and any readings on that line.
2. A **station-time grid** combines ground and satellite readings into one row per station per 10-minute step. This makes “three rows ahead” mean 30 minutes ahead.

### Two parsing paths

| Path | Flow | Where it is used |
|---|---|---|
| **Track A — original/reference path** | [`load_log` / `parse_line`](src/sentinel/log_parser.py) → reading extraction → shared cleaning → station-time grid | Kept as the original parser and for parser tests and comparisons. It is no longer the main pipeline's default input path. |
| **Track B — default pipeline path** | Hand-written tokenizer and PEG-style parser in [parser.py](scripts/track_b/parser.py) → [`build_tables()`](scripts/track_b/build.py) → shared cleaning → in-memory line table and station-time grid | The main [pipeline](src/sentinel/pipeline.py) builds both tables directly from the raw log. The saved [Day 3 notebook](notebooks/day3_predict_30min.ipynb) separately loads Track B's generated grid CSV. Running the Track B script explicitly can still write its optional line, grid, and rejected-line CSVs. |

The original parser is regular-expression based ([log_parser.py](src/sentinel/log_parser.py)); Track B’s parser uses a tokenizer and grammar rules, and the Track B builder uses the existing cleaning functions unchanged. The two paths are therefore different parsers followed by shared cleaning, not two different anomaly or model implementations.

### Checkpoints are references, not the live Track B input

The checkpoint files have distinct roles ([config.py](src/sentinel/config.py), [conftest.py](tests/conftest.py), [data README](data/README.md)):

- [day1_clean_readings.csv](data/checkpoints/day1_clean_readings.csv) is the Day 1 reference grid used by Day 2 tests.
- [day2_flagged_readings.csv](data/checkpoints/day2_flagged_readings.csv) is the Day 2 reference output used by the real-data Day 3 test and by some Day 4 scoring.
- [day3_replay.csv](data/checkpoints/day3_replay.csv) contains test-period rows with probabilities from a reference model and is used by the Day 4 notebook.

The saved Day 3 notebook uses Track B’s output CSV when the Day 2 functions are implemented; it has a fallback to [day2_flagged_readings.csv](data/checkpoints/day2_flagged_readings.csv) if a `NotImplementedError` occurs. The main pipeline now calls Track B's `build_tables()` on the raw log each run and does not read those generated CSVs. These distinct inputs matter when comparing notebook results, tests, and pipeline output.

**Track A/Track B comparison status:** a read-only in-memory comparison was rerun against the current working tree on 25 December 2026. It called Track B’s `build_tables()` without its writing `main()`, independently ran Track A parsing and shared cleaning, then compared the downstream anomaly, model, episode, legacy alarm and alert results. The detailed findings are in the Day 4 comparison section below. There is still no saved comparison report, script, or automated test; this is documented evidence, not a repeatable repository artifact.

## Day 1 — Parsing, cleaning and Track B

### 1. Start with the raw log and its shape

The data card describes a regular format: sequence number, date/time, level, source, message, then location and coordinates. `source_file` lines carry temperature, humidity, pressure, wind, and rain. `gsat_data_file` lines carry cloud-top temperature and lightning. `temp_file` lines include probe checks and heat alarms. There are six configured stations from Tuas in the west to Changi in the east.

The [Day 1 notebook](notebooks/day1_parse_and_clean.ipynb) introduces line parsing and cleaning, and the [Day 1 questions](<Day 1 questions.md>) record data-quality questions. The raw input contains 24,747 lines: 24,155 INFO, 385 WARNING, 92 ERROR, and 115 CRITICAL, according to [Day 1 tests](tests/test_day1_parse_and_clean.py) and the earlier [Track B report](<Day 1 Track B report.md>).

### 2. Track A: parse, extract, clean

The original parser matches a line with [`LINE_PATTERN`](src/sentinel/log_parser.py), converts the date/time and coordinates, then extracts numeric reading values from INFO messages that start with `recorded`. The [Day 1 tests](tests/test_day1_parse_and_clean.py) specify the expected field shapes and counts: 24,747 parsed log lines and 24,051 reading rows before cleaning. The existing parser is useful as a reference for ordinary log lines, but its API returns `None` for an unmatched shape and date conversion may raise; the saved investigation documents silent drops and failures on selected malformed variants.

The shared cleaner in [cleaning.py](src/sentinel/cleaning.py) applies steps in order:

1. Remove duplicate `(timestamp, station, source)` readings.
2. Replace values outside configured physical ranges with missing values.
3. Mask a temperature probe after 12 repeated equal readings.
4. Combine ground and satellite sources on a full station-time grid.
5. Interpolate only inside gaps of at most two missing steps; longer outages remain missing.

The real-data Day 1 test expects **15 duplicate lines, 15 impossible values, 62 stuck temperatures, 66 wholly missing station-time readings, and 18 rows still missing all ground readings**. Thus 48 wholly missing readings gained some ground data through interpolation. The separately computed `was_filled` flag marks **63 distinct grid rows** with at least one interpolated value; it counts rows, not individual missing readings. The output grid has 12,096 rows: six stations × 14 days × 144 ten-minute steps.

The 15 sentinel values are six humidity readings of 999%, six pressure readings of 0.0 hPa, and three temperatures of -99.9 C; the exact line numbers are in [Day 1 questions](<Day 1 questions.md>). They were INFO readings, not alarm-level messages. Cleaning masks the invalid values while retaining other valid readings in the same row. The three-hour Paya Lebar outage is too long for the two-step interpolation limit. These choices make gaps visible, but interpolation is not necessarily causal: an interior gap is filled using both its earlier and later neighbors.

### Day 1 notebook exercises

I completed and ran the three exercises in the [Day 1 notebook](notebooks/day1_parse_and_clean.ipynb) using the Anaconda interpreter with scikit-learn 1.9.0. The outputs show:

| Exercise | What I found | What I learned |
|---|---|---|
| Count log levels without pandas | INFO: 24,155; WARNING: 385; ERROR: 92; CRITICAL: 115. All 24,747 lines had a recognized level. | Most lines are routine INFO messages, so the smaller warning and error groups need separate attention. |
| Count exact ERROR messages | The most common was a lost packet with no reading for one interval: 48. Satellite-image delays appeared 18 times; invalid humidity and pressure messages appeared 6 times each; and an invalid temperature message appeared 3 times. | The network has communication, satellite-data and sensor-value problems. This counts exact message text, not normalized message types. The remaining messages occur once each, so the final places in the top ten are tied and ordered alphabetically. |
| Find missing ground readings and the longest gap | Paya Lebar had the most: 28 station-time rows before filling and 18 afterward. Its longest gap remained 5 Nov 2026, 13:00 to 16:00 exclusive: 18 ten-minute slots, or 3 hours. The last missing timestamp was 15:50. | Short gaps can gain data through interpolation, but this longer outage stays visible. “End exclusive” means 16:00 is the end of the last missing slot, not another missing timestamp. |

For the third exercise, I counted a **station-time row** as missing when all five ground readings were missing, not when just one sensor value was missing. The existing `missing_reading` flag records this condition before filling; I checked the five ground columns again for the after-filling count. Partial sensor-value gaps are not included in these counts.

| Station | Before filling | Still wholly missing afterward |
|---|---:|---:|
| Paya Lebar | 28 | 18 |
| Tuas | 10 | 0 |
| Changi | 8 | 0 |
| Ang Mo Kio | 7 | 0 |
| Bukit Timah | 7 | 0 |
| Jurong West | 6 | 0 |
| **Total** | **66** | **18** |

Thus 48 rows gained at least one ground value, not necessarily every missing sensor value. The [Day 1 tests](tests/test_day1_parse_and_clean.py) passed **11/11** after the exercises were run; those tests do not themselves validate the exercise answers.

### Hurdles and what I learned

I first tried text grouping because the log has 29 recurring message types and I wanted to see whether their wording could help organize the analysis. I hand-labelled those types as WEATHER_EVENT, SENSOR_FAULT, STATION_STATUS, or READING, but I treated the labels as my own judgments—not ground truth. The [Day 1 questions](<Day 1 questions.md>) and [Track B report](<Day 1 Track B report.md>) record the investigation; the saved result tables are linked below.

#### What the grouping experiments showed

| What I tried | Recorded result | What I took from it |
|---|---|---|
| BM25 vectors and SVD for the 29 templates | BM25 used `k1=1.5`, `b=0.75`; 102 terms became 10 SVD components retaining 59.3% of variation. | The text can be represented numerically, but compression loses information and does not validate field values. |
| Louvain and KMeans against the hand labels | Louvain’s best threshold was 0.50: 9 groups, ARI 0.259, and 25/29 templates matched their group’s majority label. KMeans ARI was -0.015974 for k=4 and 0.230308 for k=9; k=9 had the highest tested silhouette, 0.379459. | These are weak-to-moderate agreement scores on 29 subjective labels, not proof of correct message meaning. |
| BM25 versus TF-IDF | Best Louvain ARI was 0.259 for BM25 at 0.50 and 0.347 for TF-IDF at 0.40. KMeans k=9 ARI was 0.230 and 0.140, respectively. Pairwise cosine similarities had Spearman correlation 0.739. | TF-IDF improved one small-set clustering score, but neither approach demonstrated reliable value extraction or prediction improvement. See [tfidf_vs_bm25_check.csv](outputs/tfidf_vs_bm25_check.csv). |
| Embeddings and nearest-type suggestions | Across the saved comparison, `nomic-embed-text`’s nearest other type shared the hand label for 23/29 types; BM25 did so for 21/29. The existing log-level rule had ARI 0.43 for four labels. | Twenty-nine examples are too few to establish that embeddings are better; the evidence supports, at most, a human-reviewed suggestion helper. |
| Add grouping-derived columns to a Random Forest | I tested level counts, message-type counts, BM25 groups, embedding groups, a rarity score, and shuffled message-type counts in a separate ten-seed, no-gap-fill experiment. Average precision was 0.9058 for readings only, 0.9075 with BM25 groups, 0.9058 with embedding groups, and 0.9052 with shuffled message-type counts; seed variation was around 0.007. | The small BM25 difference was not a dependable gain; this experiment also differs from the saved Day 3 notebook’s gap-filled input. Results: [results_prediction.csv](scripts/track_b/investigation/results_prediction.csv), [results_prediction_seeds.csv](scripts/track_b/investigation/results_prediction_seeds.csv), and [run_prediction.py](scripts/track_b/investigation/run_prediction.py). |

#### Hurdles, examples, and what I tried next

| What I was trying to do | What went wrong or was limited | Concrete example | What I tried next | What I learned |
|---|---|---|---|---|
| Use clusters to summarize many log lines. | Repeated routine wording dominated early clusters. | Of 24,747 lines, KMeans put 24,053 (97%) in one group; Louvain made six groups, the largest with 12,006 lines. A later train-only run used 120 BM25 terms fitted on 17,557 training lines: KMeans’ largest group was 8,724 lines (35.25%), while nearest-neighbor Louvain made 121 communities. The report suggests repeated-line graph fragmentation as a possible cause, but that cause was not tested. | I tried value-band tokens, training-only vectors, and aggregating to station-time windows. | A cluster can mostly describe frequency or graph construction rather than a useful event category. |
| Treat a window cluster as an alarm. | The v3 state labels did not reliably identify windows containing alert-level messages. Its ten states had a high silhouette (0.981514), but state 0 held 11,629/12,096 windows. | 150 of 515 windows containing WARNING, ERROR, or CRITICAL messages (29%) were still state 0. | I kept explicit level and message-family counts rather than treating `window_state` as an alarm. | A compact, well-separated clustering is not necessarily a good alarm rule; keep the observed log level visible. The v3 source template list was outside the repository and its original build script was not included, so it is not the reproducible table builder. |
| Use BM25, Louvain, KMeans, or embeddings to produce trusted readings. | These methods compare wording or vector similarity; they do not parse and validate sensor values. Hand labels and the sample size also limit the comparison. | **Example:** one READING template covered 12,045 `source_file` lines, including 15 impossible values. Grouping all those lines by wording cannot by itself distinguish a valid humidity from `999%`. | I separated message-type suggestions from reading extraction and kept the parsed numeric values plus cleaning rules as the source for tables. | Similar text is useful for organizing candidate message types, not for deciding whether each extracted value is correct or physically plausible. |
| Ask a local LLM to define the extraction schema. | The `llama3.2` 3B model made a consistent but damaging field-mapping mistake; this was one small model and one untuned prompt, not a test of all LLMs. | **Example:** it mapped “Cloud top” to `temp_c`, silently making 12,006 satellite lines wrong. The report records 234 silent errors in modified tests. Per-line parsing got 0/20 sampled lines fully right and 13 seconds per line; the roughly 89-hour full-log time was an extrapolation, not a full run. | I also tried asking once per message type: 29 schema calls and about 47 seconds of model time, then human review of the schema. It repeated the Cloud-top mistake on three further tries. | Fewer calls did not prevent a schema error. A person still needs to verify the schema, and extraction must have explicit fields and validation. |
| Compare parser designs before choosing a table parser. | The benchmark used the existing regex parser as its answer key, so matching it is reference agreement, not an independent proof of truth. I also wrote the candidate parsers and modified cases; the cases are not exhaustive. | **Naming example:** benchmark “Prototype A” is the PEG/AST parser; project “Track A” is the original regex path. The reference had 250 silent errors and 50 impossible-date failures in the 2,800 modified-line cases, while PEG/AST and Lark had zero silent errors in those cases. | I compared 371,205 line cells against the reference on the original log and tested reordered fields, missing values, unknown stations/types, and malformed lines; I selected PEG/AST for its structure and robustness, not speed. | PEG/AST and Lark matched all compared original-log cells; PEG/AST found 29 types, used no regex or added package, and took about 3.08 seconds. Lark took about 12.51 seconds, requires Lark, and uses regex terminals. My simple Drain-style template miner also matched the original comparison, took about 1.39 seconds, but found 25 types and rejected moved location fields. The benchmark is useful evidence, not an independent ground truth. |
| Handle an unfamiliar station in the fixed grid. | The grid builder only knew the six configured stations; parsing a line correctly did not make the fixed grid include a new station. | **Example:** when I renamed Changi to Woodlands in the [prototype comparison](outputs/track_b_options_report.md), Woodlands was absent and Changi had 2,016 empty rows. The earlier grid logic could silently omit an unconfigured station. | I made the Track B [builder](scripts/track_b/build.py) stop with a clear error for a station outside the configured list rather than silently produce an incomplete grid. | Parser correctness and grid coverage are separate checks. The current behavior is fail-fast; automatically adding stations remains a separate design choice. |
| Use interpolated values in later analysis without hiding their origin. | Short-gap interpolation uses a later observation, which is not available at the time of a real-time warning. | **Example:** 10:00 wind is 10 km/h, 10:10 is missing, and 10:20 is 30 km/h; linear interpolation fills 10:10 as 20 km/h using the future 10:20 value. The build marked 63 grid rows and 255 reading cells as interpolated. | I preserved a `was_filled` marker so the rows can be inspected. I did not establish a causal replacement policy for the main table. | The marker makes estimated values visible; it does not remove look-ahead. The separate prediction experiment that avoided filling gaps is not the same evaluation as the saved Day 3 notebook. |

The parser benchmark’s measured comparison is in [results_accuracy.csv](scripts/track_b/investigation/results_accuracy.csv) and its modified-input results are in [results_robustness.csv](scripts/track_b/investigation/results_robustness.csv). The broader prototype report is [outputs/track_b_options_report.md](outputs/track_b_options_report.md). These results describe the recorded benchmark; they do not establish behavior on every possible future log format.

### What I kept in the Track B implementation

I chose the hand-written tokenizer + PEG-style grammar + AST because it matched the reference on the current log, handled the tested field reorderings, and made unusual or malformed records visible without regex or an added parsing package. It was not the fastest prototype. The implementation is [parser.py](scripts/track_b/parser.py), and [build.py](scripts/track_b/build.py) connects it to the shared cleaner.

The builder produces three outputs:

| Output | What I use it for |
|---|---|
| [track_b_log_lines.csv](outputs/track_b_log_lines.csv) | One row per parsed line, with normalized message type, readings, status, and issue. |
| [track_b_readings_grid.csv](outputs/track_b_readings_grid.csv) | The 12,096-row Day 1 station-time grid plus `was_filled`. |
| [track_b_rejected_lines.csv](outputs/track_b_rejected_lines.csv) | Source lines that could not be accepted, with reasons. The saved build report records zero rejected lines for this input. |

The [Track B report](<Day 1 Track B report.md>) records 24,747 lines, 12,096 grid rows, all Day 1 checkpoint columns matching within `1e-9`, 63 filled rows, and 19 passing Track B plus Day 1 tests in the earlier run. Those are reported past results; I did not rerun them while writing this document. The generated CSVs are under `outputs/`, which is ignored by [`.gitignore`](.gitignore); the code and tests are the durable implementation evidence. The [known-type catalog](scripts/track_b/known_types.csv) stores the hand labels. The [label helper](scripts/track_b/suggest_label.py) suggests nearest known types with BM25 and a local Ollama embedding model for human review; it does not write to the tables or catalog. BM25 groups, Louvain/KMeans clusters, and embedding vectors are not columns in the Day 3 model’s [`FEATURE_COLUMNS`](src/sentinel/features.py).

## Day 2 — Anomaly detection

### 1. Define “unusual” against each station’s history

The [Day 2 notebook](notebooks/day2_zscore_anomalies.ipynb) defines the z-score:

`z = (reading − station mean) / station standard deviation`

In plain language, it measures how many typical “spreads” a reading is above or below normal. The baseline is the mean and **sample** standard deviation of each station’s five ground readings—temperature, humidity, pressure, wind, and rain—during 1–10 November (timestamps strictly before `TRAIN_END`, 11 November). A reading is flagged if any of those readings has `|z| >= 3`.

The notebook’s worked example uses Tuas wind: mean 9.5 km/h, standard deviation 5.0 km/h, and a 52 km/h gust. `(52 − 9.5) / 5.0 = 8.5`, well beyond the threshold. This illustrates unusualness relative to the selected history; it does not by itself mean the reading is physically dangerous.

### 2. Four anomaly functions and their checks

The [anomaly module](src/sentinel/anomalies.py) implements:

1. `compute_baseline`: calculate per-station means and standard deviations using history only.
2. `add_zscores`: add one z-score column per ground reading.
3. `flag_anomalies`: mark a row if any absolute z-score reaches the threshold and record its reasons.
4. `find_episodes`: group one station’s flagged readings when consecutive anomalies are at most 20 minutes apart.

The [Day 2 tests](tests/test_day2_zscore.py) cover use of history only, the formula and sample standard deviation, positive and negative threshold cases, missing z-scores, and episode grouping. The refreshed notebook output reports **1,033 anomalous station-time readings** and **52 episodes**. All five Day 2 tests passed in the current 1.9.0 environment, including the checkpoint-based count assertions.

“Anomalous readings” and “episodes” are different units. An episode may contain several flagged readings from one station; nearby readings at different stations remain separate station episodes. This distinction becomes important when Day 3 reports prediction rows or episode-level lead times.

### 3. Timeline, old alarms, and the heat exercise

The Day 2 notebook’s saved 12 November timeline forms a west-to-east staircase:

| Station | Episode start |
|---|---|
| Tuas | 05:30 |
| Jurong West | 05:40 |
| Bukit Timah | 06:00 |
| Ang Mo Kio | 06:10 |
| Paya Lebar | 06:20 |
| Changi | 06:30 |

The notebook subtracts the endpoint times (60 minutes) and uses an assumed 39 km endpoint distance to report about **39 km/h**. This is a calculation on a simulated event and the notebook’s distance assumption, not a measured storm speed or a validated meteorological estimate.

The notebook compares detected episodes with the old WARNING/CRITICAL lines. Its saved output says one of 52 episodes had no matching old alarm under the chosen matching window, and the median first-alarm offset was +0.15 minutes relative to episode start. The matching rule searches from 60 minutes before the episode through its end, so this is not a test of whether the old alarm provided useful advance warning; the median is very close to episode onset.

The heat-alarm exercise matches **15 CRITICAL heat alarms** to readings and finds **zero** with `|z_temp_c| >= 3`. The accompanying reflection is that a station’s mean and standard deviation combine day and night; hot afternoons can be hot in absolute terms but not extreme relative to that broad baseline. A z-score and an absolute safety threshold answer different questions. The saved notebook and report note hot afternoons of 35–36 C as an important limitation.

The results establish behavior on this synthetic two-week dataset under this baseline and threshold. They do not prove that three standard deviations is an optimal operational threshold, that the data are normally distributed, or that a flagged episode corresponds to a real hazardous event. Multiple readings and multiple variables are also being screened.

## Day 3 — Prediction

### 1. Target versus features

I define the target for each station and time `t` as: **will this same station be flagged at `t+10`, `t+20`, or `t+30` minutes?** The target is 1 if any of those future rows is anomalous, otherwise 0. It is a label about the future, not an input available at time `t`.

The [feature module](src/sentinel/features.py) uses 17 model inputs: the seven current readings; five 30-minute changes; lightning summed over 30 minutes; rain summed over 60 minutes; sine and cosine of time-of-day; and `upstream_anomaly_60m`. The upstream feature is 1 when a station west of the current station had a recent anomaly; Tuas, the westernmost station, is always 0. The feature tests check station isolation, use of past readings, rolling windows, time-of-day values, and the west-to-east window.

I completed six Day 3 functions in the current working tree: `make_target`, `make_features`, `add_upstream_feature`, `time_split`, `train_random_forest`, and `evaluate`. The dataset builder keeps time/station references and the target, drops rows already in an anomaly, and drops rows with missing feature values. The saved notebook reports a 10,820-row model dataset, not the full 12,096 grid.

### 2. Time split, model, and metrics

The [model module](src/sentinel/model.py) makes a chronological split: training data are before 11 November, test data are 11–14 November. The Random Forest has 300 trees, `min_samples_leaf=3`, balanced class weights, `random_state=42`, and `n_jobs=-1`.

- **Precision:** among warning rows, how many were positive targets?
- **Recall:** among positive target rows, how many did the model warn about?
- **False-positive rows:** warnings for rows whose target was 0. These are row-level false alarms, not necessarily distinct storms.
- **F1:** a combined score balancing precision and recall.
- **ROC-AUC:** how well the scores rank positive rows above negative rows across thresholds; high ROC-AUC does not guarantee that a particular threshold has adequate recall.

Before the refresh, the notebook contained **historical scikit-learn 1.7.2 outputs**. At the configured threshold 0.3 it recorded precision 0.782, recall 0.796, and 55 warning rows (43 true positives and 12 false positives). The saved outputs have since been refreshed under 1.9.0.

I recalculated the same Track B path with **scikit-learn 1.9.0**. At threshold 0.3, precision is 0.680, recall 0.944, F1 0.791, ROC-AUC 0.997, and average precision 0.885. There are 75 warning rows: 51 true positives and 24 false positives, with 3 false negatives and 2,598 true negatives. At the separate 0.5 exercise threshold, precision is 0.821, recall 0.593, and there are 39 warning rows. These are prediction rows, not distinct episodes.

### 3. The 0.2 versus 0.3 threshold difference

The validation sweep fits on 1–7 November and validates on 8–10 November. The notebook rule is to choose the **lowest** threshold with precision at least 0.75. Its historical 1.7.2 output chose **0.2**; the refreshed 1.9.0 notebook chooses **0.3**, matching [`ALERT_THRESHOLD`](src/sentinel/config.py).

| 1.9.0 validation threshold | Precision | Recall | False-alarm rows | Warning rows |
|---:|---:|---:|---:|---:|
| 0.2 | 0.711 | 1.000 | 11 | 38 |
| **0.3** | **0.750** | **1.000** | **9** | **36** |
| 0.4 | 0.818 | 1.000 | 6 | 33 |
| 0.5 | 0.867 | 0.963 | 4 | 30 |
| 0.6 | 0.893 | 0.926 | 3 | 28 |

These are 2,449 validation rows with 27 positive targets, after fitting on 5,695 rows. The anomaly baseline still includes validation days, and the split-boundary caveats below still apply. The test-threshold-0.5 exercise is not the selected validation threshold.

### 4. Model comparisons and episode lead times

At 0.3, the recalculated 1.9.0 comparison gives logistic regression recall 0.963 and 97 false-positive rows; the “cloud cooling or lightning” rule gives recall 0.611 and 106 false-positive rows. The Random Forest gives recall 0.944 and 24 false-positive rows. These are results on the synthetic test days, not estimates of real-world deployment performance.

With 1.9.0, the model warned for **17 of 17 test station episodes**, each with 30 minutes of lead time. That count differs from the **2,676 prediction rows**, **54 positive target rows**, and **75 warning rows**. One storm episode can correspond to several positive targets and warning rows. The historical 1.7.2 notebook episode output included 30-, 20-, and 10-minute cases.

The 1.9.0 upstream-feature ablation compares the same test with and without `upstream_anomaly_60m`. Without it, recall falls from 0.944 to 0.870 and true positives from 51 to 47; false positives fall from 24 to 15 and warnings from 75 to 62. Precision rises from 0.680 to 0.758. This shows a recall/false-alarm trade-off on this split, not dependable benefit on other data. The historical 1.7.2 ablation instead gave recall 0.796 versus 0.704 and false positives 12 versus 8.

### 5. The historical 8/9 test result

The [Day 3 test](tests/test_day3_predict.py) uses the `flagged_checkpoint` fixture, which loads [day2_flagged_readings.csv](data/checkpoints/day2_flagged_readings.csv), not either parser’s direct output. It tests the prediction functions against that provided, already-built checkpoint; it does not invoke Track A or Track B. The real-data test requires dataset/train/test sizes of 10,820/8,144/2,676 and positive-target counts of 102/54, ROC-AUC >0.95, and recall >0.8.

| What the check asks | Recorded result | Status |
|---|---:|---|
| How many positive test rows were caught? | 43 of 54 | Reproduced in memory with the current source and the provided checkpoint; no parser was called. |
| What recall does that give? | `43/54 = 0.7963`, or **79.6%** | Below the strict requirement. |
| What does the test require? | Recall **strictly greater than 80%** | At least 44 of 54 would be needed. |
| What else happened? | ROC-AUC 0.99797; sizes and positive counts matched the test expectations. | Recorded conditions met, but they do not compensate for the recall failure. |

#### What I found when I investigated the cause (25 December 2026)

I ran the Day 3 tests: **8 passed, 1 failed**, with recall 0.7963. The environment was Python 3.13.9, scikit-learn 1.7.2, pandas 2.3.3 and NumPy 2.3.5. At threshold 0.3 the model has 43 true positives, 12 false positives, 11 false negatives and 2,610 true negatives.

**Cause: the scikit-learn version, not an identified bug in the project code.** The supplied reference results match scikit-learn 1.9's Random Forest behaviour; 1.7.2 was installed during the original diagnosis. The [1.9 release notes](https://scikit-learn.org/stable/whats_new/v1.9.html) list the change (PR 31529):

| Version | How each tree uses `class_weight="balanced"` |
|---|---|
| 1.7.2 (historical) | Draws training rows uniformly, then multiplies the rare positive rows by a large weight. |
| 1.9 | Uses the weights to decide which rows are drawn, so positive rows are picked much more often. |

The settings and seed are the same, but the trees and probabilities differ. This is the evidence:

| Check | Result |
|---|---|
| Recalculated every feature and target row by row, without the project functions | All 10,820 rows matched; no mismatches. |
| Compared the code with its docstrings, hints and the project brief | No deviation found in the features, target, split, forest settings or evaluation. |
| Scored the supplied [day3_replay.csv](data/checkpoints/day3_replay.csv) probabilities on the same 2,676 test rows | 51/54 caught, precision 0.68. The project brief also quotes 0.68. |
| Control: rebuilt the 1.7.2 sampling rule by hand | Matched the installed library within 2.3e-16. |
| Rebuilt only the 1.9 sampling rule by hand, with my features and seed 42 | Matched the reference probabilities on all 2,676 rows within 2.3e-16. |

Initially, I reproduced the 1.9 rule in memory without installing scikit-learn 1.9. I subsequently tested the actual release in a separate environment, as recorded below.

| Test days, threshold 0.3 | Caught | Recall | False alarms | Precision | F1 | Average precision |
|---|---:|---:|---:|---:|---:|---:|
| Historical 1.7.2 | 43/54 | 0.7963 | 12 | 0.7818 | 0.7890 | 0.9148 |
| 1.9 sampling rule (same as the reference) | 51/54 | 0.9444 | 24 | 0.6800 | 0.7907 | 0.8850 |

The 1.9 behaviour is not simply better: it catches 8 more positive rows and doubles the false alarms, while F1 is almost the same. All 11 rows missed with 1.7.2 are on 14 November, in the 04:30-05:00 and 16:30-16:50 periods.

The check is also fragile. With 1.7.2, seeds 0-9 caught between 39 and 49 rows, and only 4 of 10 passed the recall limit. I used those seeds only to measure variation, not to choose one.

**Decision:** I changed no code, test, seed, threshold, data or dependency. The feature and target code already has tests, and there was no bug to add a regression test for. The remaining reproducibility question is that [requirements.txt](requirements.txt) allows `scikit-learn>=1.4`, although the reference results match 1.9 behaviour; a dependency-version decision is pending.

#### Actual scikit-learn 1.9.0 test — 25 December 2026

I created an isolated temporary environment outside the project using `D:\Anaconda\python.exe`, installed the project requirements with `scikit-learn==1.9.0`, and ran only [test_day3_predict.py](tests/test_day3_predict.py). `pip check` found no broken requirements.

| Environment | Day 3 tests | Checkpoint recall at 0.3 | Reference comparison |
|---|---:|---:|---|
| Historical Anaconda: scikit-learn 1.7.2, pandas 2.3.3, NumPy 2.3.5 | 8 passed, 1 failed | 43/54 = 79.6% | Probabilities differ from the reference. |
| Temporary: scikit-learn 1.9.0, pandas 3.1.2, NumPy 2.5.5 | **9 passed** | **51/54 = 94.4%** | All 2,676 prediction rows match [day3_replay.csv](data/checkpoints/day3_replay.csv) within `1e-9`; maximum absolute difference is `2.22e-16`. |
| Current Anaconda: scikit-learn 1.9.0, pandas 2.3.3, NumPy 2.3.5 | **9 passed** | **51/54 = 94.4%** | All 2,676 prediction rows match the same reference within `1e-9`; maximum absolute difference is `2.22e-16`. |

All used Python 3.13.9. In the 1.9.0 runs, precision was 0.68, with 24 false alarms, 3 missed positive rows and 2,598 true negatives. The temporary environment also used different pandas and NumPy versions; the current Anaconda comparison kept their original versions. Passing these tests on simulated checkpoint data does not establish real-time reliability. The Anaconda upgrade was performed separately; project requirements remain unchanged. Pip warned that it could not remove its temporary `~klearn` directory; it was left untouched.

The combined current-environment test run passed **33 tests**: 11 Day 1, 5 Day 2, 9 Day 3, and 8 Track B. The [README](README.md) records the interpreter and commands. Initially, the open Day 3 notebook and its kernel were left untouched. Later, with the notebook closed, I refreshed safe Day 1–3 cells in fresh, isolated 1.9.0 kernels. I retained the investigation cells and code, labelled the older Day 3 reflection, and initially left the three unfinished Day 1 exercises unexecuted. They were completed and run in a subsequent update described above. The Day 2 timeline uses the offline Plotly MIME renderer.

### 6. Day 3 hurdles: baseline, gap filling, and split boundaries

#### The two parsers converge on the same downstream logic

```text
Track A: regex parser + reading extraction ─┐
                                            ├─> shared cleaning
Track B: tokenizer + PEG/AST parser ─────────┘          |
                                                       v
                                      shared Day 3 features + targets
                                                       |
                                                       v
                                         split -> model -> evaluation
```

I compared the paths on this dataset. They use different parsers, but converge on the same [cleaning](src/sentinel/cleaning.py), [feature/target functions](src/sentinel/features.py), and [model/evaluation functions](src/sentinel/model.py). The prior in-memory comparison found matching grids and reported matching Day 2/Day 3 results within the recorded tolerance. Changing the parser alone cannot change a shared interpolation rule, target definition, split, or model function when the inputs match. This comparison is conversation evidence, not a saved test; it does not establish that the common downstream choices are appropriate for real-time use.

#### Gap filling: useful hindsight, unavailable future

I used this small example to make the timing problem concrete:

| Time | Wind reading | Could a system at 10:10 know this value? |
|---|---:|---|
| 10:00 | 10 km/h | Yes; this reading is available by 10:10. |
| 10:10 | Missing | No observed value is available. |
| 10:20 | 30 km/h | No; it has not happened yet at 10:10. |
| 10:10 after interpolation | **20 km/h** | Only retrospectively, after the 10:20 reading is known. |

For a historical chart, interpolation can be a reasonable way to make a short gap easier to read. For a real-time warning, using 20 km/h at 10:10 leaks information from 10:20 into a decision that should only use data available at 10:10; a retrospective warning could therefore differ from the real-time one. The [Track B build](scripts/track_b/build.py) marks 63 grid rows as filled, and the saved [Day 3 notebook](notebooks/day3_predict_30min.ipynb) shows that 11 filled test rows were used. **Those counts show exposure to filled values; they do not prove an effect on model performance or on any particular warning.**

#### Target horizons and the train/test boundary

Future outcomes are necessary to create a supervised-learning target: to label a row at time `t`, I must check whether the station becomes anomalous at `t+10`, `t+20`, or `t+30`. The concern is when one of those outcomes falls on the other side of a train/test boundary.

| Timestamp in the example | Role |
|---|---|
| 10 Nov, 23:50 | Training row whose target I am creating. |
| 11 Nov, 00:00 | `t+10`; the test period begins. |
| 11 Nov, 00:10 | `t+20`, also in the test period. |
| 11 Nov, 00:20 | `t+30`, also in the test period. |

The saved notebook identified **18 training rows that could cross** the test boundary. In the check I performed, removing test-period readings changed **zero** of those target labels. That is a reassuring result for these rows in this dataset, not proof that every split is safe or that the whole evaluation is leakage-free. It also checks targets only; it does not resolve future information entering features through interpolation.

#### Baseline sensitivity I checked

| Check | What I observed |
|---|---|
| Change the baseline from 1–10 Nov to 1–7 Nov | For Tuas, rounded means changed: temperature 27.92→27.89 C, humidity 81.00→80.10%, pressure 1009.71→1009.50 hPa, wind 9.69→9.45 km/h, and rain 0.15→0.19 mm per step. |
| Recompute flags and targets | 57 training anomaly flags and 59 training targets changed; zero validation anomaly flags changed. |
| Check the alternate-baseline validation run | It had 5,742 fit rows and 2,449 validation rows. The historical 1.7.2 output showed no change in rounded validation metrics after removing 15 split-crossing fit rows. With 1.9.0, at threshold 0.3 precision changed from 0.730 to 0.750 and false alarms from 10 to 9, while recall stayed 1.000. At 0.2 both runs had precision 0.692, recall 1.000 and 12 false alarms. |

I treat this as a sensitivity check on this split—not proof that all preprocessing is leakage-free. The ordinary baseline still includes 8–10 November, which is also the validation period.

### 7. Track A versus Track B comparison evidence

On 25 December I repeated the comparison with the current working-tree code and `D:\Anaconda\python.exe` (Python 3.13.9, pandas 2.3.3, scikit-learn 1.9.0). Track B's `build_tables()` was called directly, so it returned tables in memory without running its CSV-writing `main()`. Both paths parsed 24,747 lines, Track B rejected none, and their 12,096-row station-time grids matched exactly at the compared values. The same shared Day 2 and Day 3 functions then produced matching flags, features, targets, model probabilities and metrics; the detailed comparison, including alerts, is below in Day 4.

The completed Track A dry run already present in `outputs/` was also checked against a fresh in-memory Track A calculation. Its saved metrics JSON matched exactly; the saved predictions are rounded to four decimal places. These checks are freshly observed calculations, not a repository test or a saved, independently rerunnable comparison artifact. The main pipeline default was Track A at the time of that comparison; the subsequent switch to Track B is recorded below. The saved Day 3 notebook uses Track B.

### Day 3 progress log — 25 December 2026

| Finding | Status I recorded |
|---|---|
| Track A and Track B produced matching results on this dataset. | Verified in the current in-memory comparison below; not saved as a repeatable test. |
| Filled data reached test inputs. | 11 filled test rows were used; whether that changed performance or warnings remains open. See the [Day 3 notebook](notebooks/day3_predict_30min.ipynb). |
| Training targets might cross the test boundary. | 18 rows could cross; zero labels changed in the check performed. This does not establish that the full evaluation is leakage-free. |
| The provided-checkpoint recall check. | The historical 1.7.2 result was 43/54 (79.6%), below the strict >80% requirement. With 1.9.0 the test passed at 51/54. See [the investigation](#5-the-historical-89-test-result). |
| A stricter validation-only experiment. | I used no-fill inputs, a 1–7 Nov baseline, known/unknown target states, upstream-status checks, and boundary purges; measured details follow. I did not use test days to choose a threshold. |

This is a dated record of the evidence above, not a new test run or a claim that any issue is fixed.

### Day 3 real-time reliability experiment — 25 December 2026

On 28 December 2026, I reran both validation approaches in memory with **`D:\Anaconda\python.exe` (Python 3.13.9)** and **scikit-learn 1.9.0**. I stopped preprocessing at 11 Nov and excluded validation anchors at or after 10 Nov 23:30, whose 30-minute target horizon could reach the test boundary. Thus validation rows end at 10 Nov 23:20, and no test-period predictions or labels were used. The existing [saved notebook](notebooks/day3_predict_30min.ipynb), [Track B builder](scripts/track_b/build.py), [cleaning](src/sentinel/cleaning.py), [anomaly functions](src/sentinel/anomalies.py), [features](src/sentinel/features.py), and [model functions](src/sentinel/model.py) document the filled approach and much of the experimental variant; the no-fill, unknown-aware comparison rules below are the recorded in-memory experiment.

#### What I reproduced from the existing experiments

| Saved experiment | Reproduced result | Important limitation |
|---|---|---|
| Earlier Track B notebook validation sweep | The saved notebook’s original, unembargoed split had 5,695 learning rows (75 positive targets) and 2,449 validation rows (27 positive targets). The new comparison below uses the same fit rows and excludes 18 final validation rows so their target horizons cannot reach 11 Nov. | The filled-path baseline uses 1–10 Nov, including validation days 8–10. The current binary target treats unobserved anomaly status as false. |
| Earlier no-fill and uncertainty audit in the notebook | I reproduced 12,096 no-fill grid rows, 138 rows with unknown current anomaly status, and 269 uncertain targets on the grid. The no-fill model table had 5,623 learning rows with 115 uncertain targets, 2,418 validation rows with 44 uncertain targets, and 2,654 test rows with 30 uncertain targets. Dropping uncertain targets and purging the learning/validation and validation/test edges left 5,495 learning and 2,356 validation rows in the audit. | That notebook audit counted uncertainty separately; it did not replace the binary targets or train a model on only known targets. It used the existing full-run stuck rule and the original baseline. |
| Earlier saved message-feature experiment | The saved 1–7 Nov / 8–10 Nov run reports average precision 0.9674 for readings only, 0.9803 with BM25 groups, 0.9809 with embeddings, and 0.9791 with shuffled groups. | It used no gap fill and masked the stuck sensor from its 12th equal observed reading, but still used binary targets and did not preserve unknown western-station status. The placebo’s similar score limits the meaning of the apparent gains. See [run_prediction.py](scripts/track_b/investigation/run_prediction.py) and [results_prediction.csv](scripts/track_b/investigation/results_prediction.csv). |

The actual saved no-fill example is Bukit Timah at 04:30 on 1 Nov: all five ground readings are missing, so the existing flagger labels that row “not anomalous.” The three preceding 30-minute target windows include that missing future row; the later audit marks all three targets uncertain, even though the original binary labels were false. This example is shown in notebook cells 36–42; it demonstrates why “not observed to be anomalous” is not the same as “known normal.”

#### Stuck-temperature timing

The current [cleaner](src/sentinel/cleaning.py) removes missing temperatures before grouping equal values. Its existing full-run rule marks the **whole** repeated run missing if the eventual run has at least 12 observations. That is retrospective: a live system cannot know at observation 1 that the full run will reach 12.

| Rule checked in memory | Temperature readings masked in this log | Interpretation |
|---|---:|---|
| Existing rule: if run length reaches 12, mask the entire run | 62 | Includes readings 1–11, which could not have been known to be stuck at those earlier times. |
| Live rule: keep readings 1–11, mask observation 12 onward | 51 | Uses only the current and previous observed readings. |
| Stricter alternative: reset the streak after a missing 10-minute slot | 51 | Gives the same count in this data, but differs on a synthetic gapped run. |

The saved example is Changi at 26.9 C from 21:50 through 23:50 on 7 Nov: 13 observed readings. The old cleaner masks all 13; the live rule keeps the first 11 and masks readings 12 and 13. A missing interval is not itself a repetition. The existing logic skips missing rows but does **not** reset the equal-value streak across the time gap. In a small test with one missing slot, the observed-count rule still reaches repetition 12; a continuity rule resets and does not. No actual run of this log changed the masked count under those two interpretations, but deciding whether a gap resets the sensor-fault streak remains an operational policy question.

#### Experimental rules and row exclusions

For the in-memory variant I used the unfilled grid, kept temperatures until the 12th equal observed reading, and fitted station baselines on **1–7 Nov only**. I gave each station-time anomaly status three values:

- **Positive:** at least one observed ground reading crosses `|z| >= 3`, even if another ground reading is missing.
- **Normal:** all five ground readings are present and none crosses the threshold.
- **Unknown:** no known positive, but at least one ground reading or required baseline statistic is unavailable.

For a 30-minute target I kept a known positive if any of the next three same-station statuses was positive—even if another future status was unknown. I assigned unknown, not zero, when no positive was known but at least one future status was unknown, or the full three-step horizon was unavailable at the end of the data. A target was zero only when all three future statuses were known normal. This produced 11,015 known-normal current rows, 954 known-positive rows, and 127 unknown current rows; it retained five observed positive rows that also had another ground value missing. Across the grid, it produced 10,772 known-negative targets, 1,053 known-positive targets, and 271 unknown targets. Four known-positive targets had another unknown status in the same future horizon.

I also changed two feature-availability details for this cautious comparison: I marked a 30-minute lightning or 60-minute rain sum unknown unless the full window was observed, and I did not turn an unknown western-station status into “no upstream anomaly.” For the upstream feature, any known western positive makes the feature positive; a zero requires a complete six-step window with all relevant western statuses known normal; otherwise it is unknown. Tuas has no western station, so its upstream status is zero. This strict policy found 937 unknown upstream values across the 12,096 grid rows, including incomplete initial history; model rows with unknown upstream status were excluded.

I required all model features to be available, the current anomaly status to be known normal, and the target to be known. I also purged learning anchors whose 30-minute targets could reach validation and validation anchors whose targets could reach test. The exclusion counts below are **mutually exclusive in the listed order**; later reasons do not recount a row already excluded earlier.

| Split | Raw grid rows | Already anomalous | Current status unknown | Missing current/lag/complete-window features | Unknown upstream status | Unknown target | 30-minute boundary purge | Retained rows (positive targets) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Learning, 1–7 Nov | 6,048 | 200 | 57 | 234 | 461 | 102 | 12 | 4,982 (72) |
| Validation, 8–10 Nov | 2,592 | 54 | 59 | 111 | 248 | 39 | 18 | 2,063 (27) |

For context, the original filled approach kept 5,695 learning rows after excluding 247 anomalous and 106 missing-feature rows; it kept 2,449 validation rows after excluding 54 anomalous and 89 missing-feature rows. The experimental row set is smaller because it has no interpolation, a different stuck rule, stricter rolling-window and upstream availability, unknown targets removed, and split-edge purges.

#### Validation threshold comparison

These are validation-only results using Python 3.13.9, **scikit-learn 1.9.0**, pandas 2.3.3, and NumPy 2.3.5. Both approaches use the same Random Forest settings: 300 trees, `min_samples_leaf=3`, `class_weight="balanced"`, and `random_state=42`. For each, the model was fit on the listed learning rows and evaluated at thresholds 0.2, 0.3, 0.4, 0.5 and 0.6. The selection rule is the **lowest tested threshold whose validation precision is at least 0.75**. “Warnings” means predicted-positive rows; false alarms are false-positive rows.

| Approach | Fit rows (positive targets) | Validation rows (positive targets) | Threshold | Precision | Recall | False alarms | Warnings |
|---|---:|---:|---:|---:|---:|---:|---:|
| Current filled Track B | 5,695 (75) | 2,431 (27) | 0.2 | 0.7105 | 1.0000 | 11 | 38 |
| Current filled Track B | 5,695 (75) | 2,431 (27) | 0.3 | 0.7500 | 1.0000 | 9 | 36 |
| Current filled Track B | 5,695 (75) | 2,431 (27) | 0.4 | 0.8182 | 1.0000 | 6 | 33 |
| Current filled Track B | 5,695 (75) | 2,431 (27) | 0.5 | 0.8667 | 0.9630 | 4 | 30 |
| Current filled Track B | 5,695 (75) | 2,431 (27) | 0.6 | 0.8929 | 0.9259 | 3 | 28 |
| No-fill, unknown-aware variant | 4,982 (72) | 2,063 (27) | 0.2 | 0.7105 | 1.0000 | 11 | 38 |
| No-fill, unknown-aware variant | 4,982 (72) | 2,063 (27) | 0.3 | 0.7297 | 1.0000 | 10 | 37 |
| No-fill, unknown-aware variant | 4,982 (72) | 2,063 (27) | 0.4 | 0.8710 | 1.0000 | 4 | 31 |
| No-fill, unknown-aware variant | 4,982 (72) | 2,063 (27) | 0.5 | 0.8667 | 0.9630 | 4 | 30 |
| No-fill, unknown-aware variant | 4,982 (72) | 2,063 (27) | 0.6 | 0.9286 | 0.9630 | 2 | 28 |

The lowest qualifying threshold is **0.3** for current filled Track B and **0.4** for the no-fill, unknown-aware variant. At the configured **0.3** threshold, current filled Track B has precision **0.7500**, recall **1.0000**, **9** false alarms and **36** warning rows. The variant has precision **0.7297**, recall **1.0000**, **10** false alarms and **37** warnings. The counts agree with the formulas: precision is TP/warnings, recall is TP/positive validation targets, and false alarms equal warnings minus TP.

These results differ from the earlier **scikit-learn 1.7.2** comparison, which recorded a selected threshold of 0.2 for both approaches. At 0.3, that historical comparison recorded precision/recall of 0.8667/0.9630 with 4 false alarms and 30 warnings for filled Track B, and 0.8966/0.9630 with 3 false alarms and 29 warnings for the no-fill variant. Keep those as historical results: the scikit-learn version change affected observed results. The 1.9.0 comparison also excludes the 18 final filled-path validation rows whose target horizons could have reached the test boundary, so differences should not be attributed to version alone.

This is a sensitivity comparison, not a clean causal estimate of model improvement. The approaches differ in interpolation, stuck-temperature handling, baseline period (1–10 Nov for filled Track B versus 1–7 Nov for the variant), target semantics, feature-availability rules, eligibility and sample size. The no-fill, unknown-aware run is an experimental comparison, not the saved main pipeline. The filled-path baseline includes validation dates, so its validation estimates are not independent of baseline fitting; its existing fit-row eligibility also does not purge target horizons that can reach the start of validation. Results describe this synthetic two-week dataset and do not establish that either approach is generally superior. No test-period metrics or labels were used to select a threshold.

#### Timestamp and small-example checks

| Check | Result |
|---|---|
| Grid timestamps | 2,016 distinct times from 1 Nov 00:00 through 14 Nov 23:50, exactly 10 minutes apart. |
| Raw log timestamps | All 24,051 reading lines were on 10-minute boundaries. The other 696 non-reading lines had off-grid timestamps. The model uses readings on the station-time grid; the saved feature experiment moved event lines to the next grid tick with `ceil(timestamp, 10 min)`. |
| Actual availability time | The log has event timestamps but no separate arrival/availability timestamp. The experiment assumes a sensor reading is usable at its nominal grid time; actual transport or processing delay is not verified. |
| Missing future / known positive / end horizon | Small in-memory checks passed: a missing future with no known positive gives unknown; any known positive in the three-step horizon remains positive despite another unknown; the final incomplete horizon is unknown. |
| Station boundary | A small two-station check passed: a future anomaly at Changi did not make a Tuas target positive. Targets are grouped by station. |
| Upstream station availability | A small check passed: unknown western status remains unknown downstream; a known western positive makes the downstream feature positive even if another western status is unknown. |
| 12th temperature repetition | A 13-reading synthetic run kept the first 11 values and masked the 12th onward. The actual Changi run showed the same behavior; missing slots do not count as readings. |
| Learning/validation boundary | A training anchor at 7 Nov 23:30 would reach 8 Nov 00:00 at `t+30`; it was excluded. The analogous validation/test boundary was also purged. |

These are in-memory checks on a synthetic log and small constructed examples, not proof of production reliability. The validation baseline is more strictly time-bounded in the experimental variant, but the result still depends on 27 known positive validation targets. The historical 8/9 checkpoint result and the subsequent 1.9.0 pass are documented above.

### 8. Environment troubleshooting: Plotly and NumPy

Conversation history records a notebook import error, `AttributeError: module 'numpy' has no attribute 'bool8'`. A terminal `pip show` displayed Plotly 4.14.3 in the user-site package directory; the project [requirements](requirements.txt) asks for Plotly 5.18 or later. A user-site upgrade command downloaded Plotly 7.3.0 and removed the 4.14.3 copy. This is consistent with a Plotly/NumPy compatibility problem, but the conversation does not record a confirmed post-restart import or a successful notebook-cell result. Treat the cause and resolution as **not verified**; no project dependency file was changed for this issue. This environment troubleshooting is conversation evidence, not repository test evidence.

## Day 4 — Alerts and presentation

The intended Day 4 flow is to replay test-period probabilities, produce two alert kinds, explain the signals, score whether early warnings are followed by anomalies, and present the findings. The [Day 4 notebook](notebooks/day4_alerts_and_report.ipynb) reads the [day3_replay.csv](data/checkpoints/day3_replay.csv) reference checkpoint for exercises; the main pipeline instead calculates predictions during its run.

I implemented `should_send`, `build_alerts`, and `format_alert` in the [alert module](src/sentinel/alerts.py). An early warning is a prediction at or above the configured 0.3 probability threshold; an anomaly alert is considered at the first reading of a consecutive run of anomalies. I replay the readings in time order and apply the cooldown separately for each station and alert kind. This run-based rule is not the same as Day 2's episode grouping, as the example below shows.

The message formatter includes the station, coordinates, time, explanation, and simulated-data notice; it includes a probability for early warnings, not anomaly alerts. The current working-tree source also contains `send_gmail` and `send_whatsapp`, but this comparison did not call either function. The Track A dry-run report and tables used for the 25 December comparison had been generated at 16:33 that day; I checked them read-only and did not rerun the output-writing pipeline at that point. The later 27 December Track B dry run is recorded below.

### Track A dry run compared with Track B in memory

I rebuilt Track B's tables from the raw log and independently ran Track A parsing and shared cleaning with `D:\Anaconda\python.exe`. I then ran the same anomaly, feature, model, episode, and alert functions on each grid. Rows were aligned by station and timestamp; source-log lines were aligned by sequence number and checked for matching timestamp and station. This was a focused local comparison: no pipeline output files were written, no credentials or settings were loaded, no delivery functions ran, and no Ollama or external service was used.

| Beginner's question | What I compared | Result |
|---|---|---|
| Did both parsers read the same source lines? | Parsed lines aligned by sequence number; timestamp, level, source, message, station, latitude and longitude | **24,747 rows on each path; zero field differences.** Track B marked all lines `ok` and rejected none. |
| Did both paths make the same station-time table? | The 12,096 station/timestamp pairs and seven readings plus `missing_reading` | **Exact match; zero missing or extra keys and zero field differences.** |
| Did they detect the same unusual readings? | All 12,096 flags, reasons, maximum absolute z-scores and per-reading z-scores | **Exact match; 1,033 anomalous rows and 52 episodes on both paths.** |
| Did they give the model the same information? | Feature and target rows, aligned by station and timestamp | **10,820 rows; every feature and target matched.** The time-based test set has 2,676 prediction rows. |
| Did the resulting probabilities match? | Random Forest and logistic-regression probabilities for all test rows | **Yes.** RF's maximum absolute difference was `2.22e-16`; logistic-regression probabilities matched exactly. |
| Did the saved dry-run outputs agree with a fresh Track A calculation? | Existing `clean_readings.csv`, `anomaly_readings.csv`, `episodes.csv`, `predictions.csv`, `alerts.csv` and `metrics.json` | **Yes.** Metrics JSON matched exactly; predictions differed only by the expected four-decimal CSV rounding (maximum `0.0000499`). The saved report and outputs were not changed. |

The model metrics below use the same 0.30 threshold and test rows on both paths. They are shown to make clear that this is a comparison of identical inputs and calculations, not evidence that the models generalize to real weather.

| Model | Precision | Recall | F1 | ROC-AUC | Avg. precision | Warning rows |
|---|---:|---:|---:|---:|---:|---:|
| Random Forest | 0.680 | 0.944 | 0.791 | 0.997 | 0.885 | 75 |
| Logistic regression | 0.349 | 0.963 | 0.512 | 0.991 | 0.784 | 149 |
| Cloud-cooling/lightning rule | 0.237 | 0.611 | 0.342 | 0.785 | 0.153 | 139 |

Every metric in this table matched between Track A and Track B. For the Random Forest, both paths had 51 true positives, 24 false positives, 3 false negatives and 2,598 true negatives.

| Episode and alert check | Track A | Track B | Beginner-friendly interpretation |
|---|---:|---:|---|
| All station episodes | 52 | 52 | Episode rows and their start/end, readings, reasons and severity matched. |
| Test-period episodes warned at least 10 minutes early | 17/17 | 17/17 | Each had a first qualifying warning exactly 30 minutes before its start. |
| Test episodes with a matching legacy alarm | 17/17 | 17/17 | The first matching alarm and its time relative to the episode were identical. |
| Alert candidates before cooldown | 95 | 95 | 75 early-warning candidates plus 20 anomaly-run starts. |
| Alerts kept after the 60-minute cooldown | 41 | 41 | The cooldown suppressed 54 candidates: 53 early warnings and 1 anomaly alert. |
| Kept early warnings true within 60 minutes | 17 of 22 | 17 of 22 | Five did not have an anomaly in the inclusive 60-minute scoring window. |
| Kept anomaly alerts scored true | 19 of 19 | 19 of 19 | The scoring rule counts an anomaly alert as true by definition. |

The no-cooldown candidates, the 41 cooldown-filtered alert rows, and their `came_true` outcomes matched row for row. The 60-minute alert score is not the model's 30-minute prediction target: it asks a different question over a longer window.

The legacy alarm check matters because Track B keeps a richer parsed-line table, while Track A uses its parsed log to find old `WARNING` and `CRITICAL` alarms. The 500 alarm lines matched by sequence number, timestamp, station, level, source and message, and the downstream first-alarm results for all 17 test episodes matched too.

| Schema detail | Why it is not a direct A/B comparison |
|---|---|
| Track B `message_type`, `status`, `issue`, `raw_line`, and `line_number` | Track A's parsed-log table has no matching fields (`seq` is the shared line identity). These are Track B parser metadata, not disagreements. |
| Track B's seven per-line reading columns | Track A stores parsed readings in a separate extracted table rather than on each parsed-log row. Their combined, cleaned station-time values were compared and matched in the grid. |
| Track B grid's `was_filled` | This builder-only indicator marks rows where cleaning filled a missing reading; Track A's grid does not include it. It was not treated as a grid mismatch or model input. |

This is a verified in-memory comparison for the current code and this simulated dataset; it does not add a repeatable test or script to the repository. No live delivery was attempted or verified.

### Making Track B the main pipeline input

The main pipeline now calls Track B's `build_tables()` directly with the project's raw-log path. This builds the parsed line table and cleaned grid in memory on every run; it does not call the builder's output-writing `main()` or read previously generated CSVs. The complete line table is passed to the existing legacy-alarm matcher, while the cleaned grid continues through the existing anomaly, model, alert, and report steps. The Track B-only `was_filled` column is dropped at this boundary so the pipeline's existing clean-grid output schema and downstream behavior remain unchanged. The default CLI behavior, alert rules, and output filenames were unchanged by this Track B switch. A separately opt-in `--send-one-gmail` path was added on 27 December; it reads one retained alert and uses Gmail only.

On 25 December, I ran `run_pipeline(live=False)` against a temporary project root containing a copy of the raw log and analyst notes. That dry run produced 52 episodes, warned 17/17 test episodes, and built 41 alerts; delivery reported `live: false`, zero emails, and zero WhatsApp messages. Compared with the verified Track A outputs, the 12,096 clean rows (including their column schema), 1,033 anomaly rows, 52 episodes, 2,676 predictions, and metrics JSON matched. Alert keys, details, and 60-minute outcomes matched; **six** full-precision alert probabilities differed by at most `2.22e-16`, with no resulting prediction, alert-selection, or displayed-table change. The four visible HTML report tables matched; the generated timestamp and full Plotly markup were not compared byte-for-byte. Hashes confirmed the existing `outputs/` files were unchanged, and the temporary outputs were removed.

The focused Day 1–4, Track B, and pipeline tests passed together: **43 passed** with `D:\Anaconda\python.exe`. The pipeline-specific test verifies that the builder receives the raw-log path, that the line table remains available to the legacy alarm matcher, and that `was_filled` does not leak into the pipeline grid output.

### First notebook exercise: what does cooldown change?

I ran the first exercise and its safe prerequisite cells in the [Day 4 notebook](notebooks/day4_alerts_and_report.ipynb), using the 3,456 rows in the provided [Day 3 replay checkpoint](data/checkpoints/day3_replay.csv). These are reference-model predictions, not a new Track B model run. With the same threshold and episode rules, I compared alert candidates with no cooldown against the configured 60-minute cooldown:

| Alert kind | No cooldown | 60-minute cooldown | Suppressed |
|---|---:|---:|---:|
| Early warning | 75 | 22 | 53 |
| Anomaly | 20 | 19 | 1 |
| **Total** | **95** | **41** | **54** |

Fewer repeated messages can help people on duty avoid alert fatigue, but suppression is not automatically harmless. These are alert rows that the replay would keep, not messages actually sent.

### A closer look: Tuas warning on 12 November

The [reference replay](data/checkpoints/day3_replay.csv) and saved [notebook output](notebooks/day4_alerts_and_report.ipynb) show what happened for Tuas. Probabilities below are rounded to three decimals; the intermediate blocked candidates follow from the replay rows and the [cooldown rule](src/sentinel/alerts.py).

| Time | Candidate | Probability | Decision and reason |
|---|---|---:|---|
| 04:50 | Early warning | 0.459 | Kept: it exceeds 0.3 and there was no Tuas early warning in the preceding hour. |
| 05:00 | Early warning | 0.965 | Blocked: only 10 minutes after the kept warning. |
| 05:10 | Early warning | 0.995 | Blocked: only 20 minutes after the kept warning. |
| 05:20 | Early warning | 0.992 | Blocked: only 30 minutes after the kept warning. |
| 05:30 | Anomaly alert | Not applicable | Kept: it is a different alert kind, so it has its own cooldown clock. |

The probability rose substantially from 04:50 to the later candidates, although it dipped slightly between 05:10 and 05:20. The cooldown remembers only the last kept time for each station and kind: it does **not** compare probabilities or override the cooldown when a later risk is higher. Whether an escalation rule would improve warnings without creating too many messages remains an open question; no such rule was tested here.

### Thirty-minute prediction versus 60-minute alert scoring

I should not treat these two checks as the same measure. The following comparison is inferred from the [feature code](src/sentinel/features.py), [alert scoring code](src/sentinel/alerts.py), and the [Day 2 checkpoint](data/checkpoints/day2_flagged_readings.csv); it is not a newly executed scoring run.

| Question for the kept 04:50 Tuas warning | Time window and observed readings | Result under that rule |
|---|---|---|
| **Day 3 target:** is the same station anomalous in the next 30 minutes? | 05:00, 05:10, and 05:20 are all non-anomalous. | **Negative target.** At the 0.3 threshold, this warned prediction row is a false positive for the 30-minute target. |
| **Day 4 `score_alerts`:** is the same station anomalous within 60 minutes? | The inclusive 04:50–05:50 window contains an anomaly at 05:30, 40 minutes later. | It **would be marked true** by the 60-minute rule, even though the 30-minute target is negative. |

Day 4 also marks anomaly alerts true by definition. Therefore its alert-level “came true” count cannot be read as Day 3 precision or as proof that the advertised 30-minute horizon was met.

### Final exercise: retained warnings without a flagged anomaly

Of the 22 retained early warnings in the reference replay, five were not followed by a same-station flagged ground anomaly within the 60-minute scoring window:

| Station | Warning time | Probability | Cloud top | Lightning |
|---|---|---:|---:|---:|
| Tuas | Nov 11 14:10 | 0.688 | -26.7 C | 2 |
| Bukit Timah | Nov 12 16:20 | 0.566 | -26.3 C | 0 |
| Changi | Nov 13 11:40 | 0.561 | -30.2 C | 0 |
| Changi | Nov 13 15:10 | 0.430 | -25.5 C | 0 |
| Ang Mo Kio | Nov 14 04:00 | 0.335 | -21.7 C | 0 |

Here, “did not come true” means only that no flagged ground anomaly was recorded at that same station within the 60-minute scoring window. It does not establish that the satellite signal was wrong or that no weather event occurred. This is the Day 4 alert-level scoring outcome, separate from Day 3's 30-minute row-level target and metrics.

### Prediction rows, alert rows, and station episodes

| Unit | Concrete example | Why the counts differ |
|---|---|---|
| Prediction row | Tuas has separate probability rows at 04:50, 05:00, 05:10, and 05:20 on 12 Nov. | Each station-time row is a separate model decision and can be evaluated against its own 30-minute target. |
| Alert row | Of those candidates, the replay keeps the 04:50 early warning; it also keeps a different-kind anomaly alert at 05:30. | The cooldown removes some warning candidates; one retained alert is not necessarily one storm. |
| Day 2 station episode | Anomalous Tuas readings beginning at 05:30 are grouped into a station episode. | Several anomalous readings can form one episode, and another station has its own episode. |

The earlier Day 3 result of **75 warning prediction rows and 17/17 station episodes warned** comes from the Track B evaluation; the Day 4 table's **22 kept early-warning rows** comes from the reference replay and cooldown. They are different units and calculations, not competing counts of the same thing. See the [Day 3 results](#4-model-comparisons-and-episode-lead-times) for their original context.

### One interval, two episode rules

The saved [replay](data/checkpoints/day3_replay.csv) and [Day 2 flagged checkpoint](data/checkpoints/day2_flagged_readings.csv) show these Tuas readings on 14 November:

| Time | Anomalous? | What each rule does |
|---|---|---|
| 16:20 | Yes | An anomalous reading already belongs to a Day 2 episode. |
| 16:30 | No | The consecutive Day 4 run stops. |
| 16:40 | Yes | Day 4 sees a new consecutive run and keeps an anomaly alert. Day 2 groups this reading with 16:20: the anomalous timestamps are exactly 20 minutes apart. |
| 16:50 | No | The consecutive Day 4 run stops again. |
| 17:00 | Yes | Day 4 sees another run start but suppresses its anomaly alert: 20 minutes have elapsed since 16:40. Day 2 groups this reading with 16:40 for the same 20-minute-gap reason. |

Thus 16:40 and 17:00 are **separate Day 4 consecutive-run starts, not separate Day 2 station episodes**. Day 2's [`find_episodes`](src/sentinel/anomalies.py) joins same-station anomalous timestamps up to and including 20 minutes apart, even across a normal reading. The replay's first anomalous reading is treated as a run start even if a run might have begun before the replay. I have not established how the cooldown affects detection of all episodes.

On 25 December, the relevant [Day 4 tests](tests/test_day4_alerts.py) reported **7 passed, 2 deselected**. They covered cooldown boundaries, station and alert-kind independence, replay ordering, episode starts, threshold equality, formatting, and a dry run using temporary test files with sending functions replaced by failing guards. The two delivery-function tests were not run in that earlier pass. That was not a full pipeline dry run, and the notebook's later exercise and pipeline cells had not been run at that point.

### Delivery exercise outcome

Earlier notes record a Gmail-only project test email and a Twilio trial template test; neither was a custom project weather alert. On 27 December 2026, after the dry run described below, the user confirmed receiving one retained historical Tuas early warning by Gmail. It was formatted from the simulated replay at its actual historical time, 11 November 2026 14:10, with the replay's cloud-cooling and lightning details and the simulated-data disclaimer. This was a separate Gmail-only send; the dry run itself sent zero emails and zero WhatsApp messages.

The intended controls remain important: dry run by default, a 60-minute per-station/per-alert-kind cooldown, at most three alerts on the existing combined live path, local `.env` credentials rather than credentials in source, and messages only to recipients who agreed to receive them. The new one-alert Gmail-only path does not call WhatsApp or Twilio. The README and alert text say the data and messages are simulated and are not official weather data or warnings. WhatsApp remains deferred; no custom WhatsApp weather alert is claimed.

## Cross-project timeline and decisions

The dates below distinguish dates in the **simulated weather data** from dates recorded in Git history or report headers.

| Date | Evidence and step | Why it mattered |
|---|---|---|
| 1–14 Nov 2026 | Date range stated in the [data card](data/README.md) for the simulated sensor log. | Defines the 14-day input period; these are data dates, not work dates. |
| 22 Dec 2026 | Git history records commit `176b4a3`, adding the four-day project kit. | Established the notebooks, starter package, tests, data, and checkpoints. |
| 23 Dec 2026 | Git history records the Day 1 parser and cleaning implementation commits; the [Track B report](<Day 1 Track B report.md>) is dated 23 Dec. | Built the original Track A path and recorded early grouping/window experiments. |
| 24 Dec 2026 | The Track B report’s deep-analysis section is dated 24 Dec; commit `8cba602` records the PEG/AST parser, label helper, investigation report, and tests. | The prototype comparison led to a structured Track B parser and separated exploratory label suggestions from table production. |
| 24 Dec 2026 | Commit `79d2476` records Day 2 z-score anomaly detection and episode analysis. | Added baseline, flag, episode, and notebook analysis work. |
| 25 Dec 2026 | A prior conversation recorded the read-only Track A/Track B in-memory Day 3 comparison and checkpoint recall diagnosis. | Useful comparative evidence, but it is not saved in the repository as a script or report. |
| 25 Dec 2026 | Ran Day 3 tests in a separate environment with scikit-learn 1.9.0: 9 passed, with 51/54 recall and predictions matching the reference. | Confirmed the version-sensitive outcome without changing project dependencies or the original environment. |
| 25 Dec 2026 | Upgraded Anaconda to scikit-learn 1.9.0, ran Day 1–3 and Track B tests (33 passed), and recalculated the Track B results. | Verified the current interpreter and versioned results; preserved the existing notebook and its running kernel. |
| 25 Dec 2026 | Switched the full pipeline's default raw-log input to Track B, then ran the Day 1–4, Track B, and focused pipeline tests (43 passed) and a temporary-root dry run. | Track B builds both tables in memory; predictions and displayed report tables matched the verified Track A run. Six alert probabilities differed only at floating-point precision; existing outputs stayed unchanged and no messages were sent. |
| 25 Dec 2026 | Refreshed safe Day 1–3 notebook outputs in fresh 1.9.0 kernels, retaining code and investigation cells. | Made the saved model results current; left the unfinished Day 1 exercises untouched. |
| Later; date not recorded | Completed and ran the three Day 1 notebook exercises; reran the Day 1 tests (11 passed). | Recorded log levels and error messages, and distinguished the 66 pre-fill missing rows from the 18 still missing afterward. |
| 25 Dec 2026 | Implemented Day 4 alert rules and formatting, ran the first checkpoint-based cooldown exercise, and passed 7 selected tests. | The cooldown reduced 95 candidate alerts to 41 but also suppressed one separate consecutive anomaly-run start; live delivery was not attempted. |
| 25 Dec 2026 | This project-history document was first prepared from repository evidence and the clearly marked conversation notes above. | Consolidates the work for a future presentation without claiming unfinished work is complete. |
| Earlier; date not recorded | Completed the remaining Day 4 warning-scoring and delivery exercises. | Five retained warnings had no same-station flagged anomaly within 60 minutes. Earlier notes record a Gmail-only project test email and a Twilio trial template test; neither was a custom weather alert. WhatsApp remained deferred. |
| 27 Dec 2026 | Ran the completed [Day 4 notebook](notebooks/day4_alerts_and_report.ipynb) in order; its final cell ran with `live=False` and `console=False`, and its actual output was saved. | The dry run produced **52 episodes**, warned **17/17 test station episodes before cooldown**, and retained **41 alerts** (22 early warnings, 19 anomaly alerts). It sent **zero emails and zero WhatsApp messages**. The report, outbox, and logs were refreshed from this run. |
| 27 Dec 2026 | After the dry run, the user confirmed receipt of one simulated historical Tuas early-warning email through the explicit Gmail-only path. | The email used the retained 11 Nov 2026 14:10 replay alert and its historical signals. This separate send does not change the dry run's zero-delivery result. WhatsApp remains deferred; no custom WhatsApp weather alert is claimed. |

When this document was first prepared, Git reported the branch `day3-predict` with existing modifications in the Day 3 notebook, features, and model files. The Day 3 implementation and in-memory comparison therefore describe that working-tree state, not solely the latest committed snapshot. No project code or notebook was changed during the initial document creation; the Day 1 notebook was subsequently updated as described above.

## Results and limitations for a future deck

### Key results with context

| Result | Value | Evidence and interpretation |
|---|---:|---|
| Raw log | 24,747 lines; 1–14 Nov; six stations | [Data card](data/README.md), parser tests. Simulated input, not operational weather data. |
| Clean grid | 12,096 rows | [Day 1 tests](tests/test_day1_parse_and_clean.py), saved [day1_clean_readings.csv](data/checkpoints/day1_clean_readings.csv) checkpoint. |
| Cleaning events | 15 duplicates, 15 impossible values, 62 stuck temperatures, 66 missing station-time readings; 18 rows still all-ground-missing | Real-data cleaning test and [cleaning.py](src/sentinel/cleaning.py). |
| Track B parser checks | 24,747 input lines, 12,096 grid rows, 0 rejected on present input, 63 rows marked filled; checkpoint cells within `1e-9` | Recorded in section 16 of [Day 1 Track B report](<Day 1 Track B report.md>); the generated CSVs are ignored outputs. |
| Day 2 flags and episodes | 1,033 anomalous readings; 52 episodes | Saved [Day 2 notebook](notebooks/day2_zscore_anomalies.ipynb) output and test expectations. |
| 12 Nov west-to-east sequence | Tuas 05:30 → Changi 06:30; notebook reports about 39 km/h | Saved Day 2 output; speed uses the notebook’s 39 km distance assumption. |
| Day 3 test RF at threshold 0.3, scikit-learn 1.9.0 | Precision 0.680, recall 0.944, F1 0.791, ROC-AUC 0.997, 75 warning rows | Recalculated on the Track B grid and synthetic time split; saved in the refreshed [Day 3 notebook](notebooks/day3_predict_30min.ipynb). |
| Episode lead time, scikit-learn 1.9.0 | 17/17 test station episodes warned, all 30 minutes ahead | In-memory recalculation; episode count differs from prediction-row count. |
| Day 3 checkpoint test condition | Historical 1.7.2: 43/54, 8 passed and 1 failed; current 1.9.0: 51/54, 9 passed | [test_day3_predict.py](tests/test_day3_predict.py) uses [day2_flagged_readings.csv](data/checkpoints/day2_flagged_readings.csv). The 1.9.0 predictions match the saved reference. |
| Track A/Track B comparison | Grids, flags, features, targets, metrics, episode leads and report tables matched; six full-precision alert probabilities differed by at most `2.22e-16` | Temporary-root dry run compared with the verified Track A outputs; alert keys, details and outcomes matched. Track B is now the pipeline default. |
| Grouping/feature benefit | Low hand-label ARIs; BM25-group AP 0.9075 vs 0.9058 readings-only, with comparable shuffled-feature results | Saved [grouping](scripts/track_b/investigation/results_grouping.csv) and [prediction](scripts/track_b/investigation/results_prediction.csv) tables. Does not demonstrate dependable predictive lift. |
| Day 4 alert rules | 95 candidates without cooldown; 41 with 60-minute cooldown; 17/22 kept early warnings followed by a flagged anomaly within 60 minutes | The 25 Dec in-memory A/B replay matched. Five retained warnings had no same-station flagged anomaly in that window; this is not Day 3's 30-minute row-level metric. One anomaly-run start was suppressed; Day 2 uses a different episode rule. |
| Day 4 pipeline dry run (27 Dec 2026) | 52 episodes; 17/17 test station episodes warned before cooldown; 41 retained alerts (22 early warnings, 19 anomaly alerts); zero emails and zero WhatsApp messages | Final notebook cell ran with `live=False`, `console=False`, and its output was saved. The refreshed [report](outputs/report.html), [outbox](outputs/alerts_outbox.txt), and [pipeline log](logs/sentinel_pipeline_log.txt) record the dry-run results. Focused Day 4 tests run that day: 10 passed, 1 deselected; fake delivery only. |
| Separate Gmail-only send (27 Dec 2026) | One retained simulated historical Tuas early warning; user confirmed receipt | Sent after—not by—the dry run. Its replay time was 11 Nov 2026 14:10. WhatsApp remains deferred; no custom WhatsApp weather alert is claimed. |

### Suggested slide topics and visuals

1. **The data path:** a simple two-lane diagram showing Track A and Track B parsers converging on shared cleaning, then distinguish Track B's in-memory main-pipeline input from the notebook's optional generated CSV.
2. **Why parsing choice changed:** one representative line broken into fields, followed by a compact comparison of exact-match results and robustness cases. Clarify that prototype “A” is PEG/AST, not project Track A.
3. **Cleaning and data quality:** a station-time grid illustration showing duplicate removal, invalid-value masking, stuck-probe detection, the long outage, and the meaning of `was_filled`.
4. **Day 2 storm timeline:** station rows ordered west-to-east and episode bars for 12 November; label the 39 km/h calculation as an assumed-distance estimate on simulated data.
5. **Day 3 threshold trade-off:** validation precision/recall versus threshold, then a clearly labeled test confusion matrix at the configured 0.3 threshold.
6. **Episodes versus prediction rows:** show 75 warning rows separately from 17 station episodes, with the 1.9.0 episode lead-time distribution.
7. **What remains:** show the 8/9 result and its scikit-learn version cause, future-filled-feature risk, and distinguish the 27 Dec Gmail-only historical alert from the dry-run pipeline; WhatsApp remains deferred.

### Glossary

| Term | Beginner-friendly meaning |
|---|---|
| Tokenizer | Splits a line into pieces such as words, numbers, and punctuation. |
| PEG | A grammar style that describes how tokens form a valid line. |
| AST | A structured representation of parsed parts, such as a reading name, value, and unit. |
| Message type / template | A normalized message shape with changing numbers replaced by placeholders. |
| BM25 | A word-based score for how similar two pieces of text are. |
| Louvain | A graph method that groups nodes connected by similarity. |
| KMeans | A method that groups vectors around a chosen number of centers. |
| Embedding | A numeric vector intended to represent text similarity or meaning. |
| SVD | A dimensionality-reduction method used here to compress text vectors. |
| Z-score | Distance from a baseline mean measured in standard deviations. |
| Baseline | The historical station-specific average and spread used as “normal.” |
| Anomaly | A row that crosses the selected statistical threshold; not automatically a hazard. |
| Episode | Day 2 groups nearby anomalous readings at one station up to 20 minutes apart; Day 4 alert starts instead use consecutive anomalous runs. |
| Feature | Input available to a prediction model at the prediction time. |
| Target | The future outcome the model is trained to predict. |
| Precision | Of the rows warned on, the share whose target is positive. |
| Recall | Of the positive target rows, the share that received a warning. |
| False-positive row | A warned prediction row with a negative target. |
| Lead time | Time from a warning to the start of its station episode. |
| Checkpoint | A saved reference output used to test later-day code independently. |

### Unresolved issues and claims to avoid

- The Day 3 checkpoint test failed under historical scikit-learn 1.7.2 (43/54), but all 9 Day 3 tests pass in the current Anaconda 1.9.0 environment (51/54). Report the version with the result; the dependency-version decision remains open.
- The configured 0.3 alert threshold matches the validation rule under scikit-learn 1.9.0; historical 1.7.2 selected 0.2. Safe notebook outputs were refreshed, and the three Day 1 exercises were subsequently completed.
- Scikit-learn 1.9.0 requires Python 3.11 or newer. The project still declares Python 3.10 support, which was not tested in this investigation.
- Gap interpolation uses future neighboring observations for some rows; the current Day 3 notebook includes filled rows in validation and test. A zero-change target-boundary check does not prove feature-time causality.
- The ordinary Day 3 baseline is calculated over 1–10 November, which includes the 8–10 November validation period. The 1–7 November sensitivity analysis is useful, but a fully train-only preprocessing pipeline and its model-selection protocol should be checked before interpreting validation as independent.
- Track A/Track B downstream matching was checked in memory against the current working tree, but no reproducible comparison script or test was saved. Repeat it against a known commit if formal, independently rerunnable evidence is needed.
- The dataset is simulated and covers only 14 days, six stations, and these specific event types. Do not claim generalization to real sensor networks or production conditions.
- Hand labels are judgments. Clustering scores do not establish true semantic categories, and the saved prediction experiment does not show a reliable benefit from algorithm-derived columns.
- The parser robustness test set was authored alongside the prototypes; it is not exhaustive. Unknown stations stop the Track B build, and the fixed six-station grid remains a design constraint.
- Earlier notes record a Gmail-only project test email and a Twilio trial template test; neither was a custom project weather alert. On 27 Dec 2026, the final Day 4 notebook cell ran with `live=False` and its output was saved. The dry run produced 52 episodes, warned 17/17 test station episodes before cooldown, retained 41 alerts (22 early warnings and 19 anomaly alerts), and sent zero emails and zero WhatsApp messages. Separately, the user confirmed receipt of one retained simulated historical Tuas warning by Gmail. WhatsApp remains deferred; no custom WhatsApp weather alert is claimed. The 25 Dec Track A outputs were later refreshed by the 27 Dec Track B dry run.
- The Plotly/NumPy compatibility explanation and post-upgrade success are not verified in repository artifacts.
- The original v3 window-table experiment depends on an external local template file and lacks a rebuild script in the report. Do not describe that table as fully reproducible.
- Do not call the simulated values official observations or the resulting messages official warnings.

