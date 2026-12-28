# SG Weather Sentinel — Learning Notes

## From raw log to analysis-ready tables

### Do both tables come from the log?

Yes. The line table and the station-time grid are both built from the same
raw log: `data/raw/sg_sensor_logs.txt`.

They have different purposes:

- **Line table:** one row per log line. It preserves the message and details
  such as time, source, level, location, and readings on that line.
- **Station-time grid:** one row per station per 10-minute step. It combines
  ground and satellite readings so they can be analyzed together over time.

“Grain” describes what one row represents.

### Example: Tuas at 00:00

The raw log contains two separate lines for Tuas at the same time:

1. Ground readings: temperature 26.7°C, humidity 91%, pressure 1010.1 hPa,
   wind 4.2 km/h, and rain 0.0 mm.
2. Satellite readings: cloud top 4.5°C and lightning 0.

The satellite readings are already recorded in the same log file.

#### Line table — simplified

| Time | Station | Source | Temp °C | Wind km/h | Cloud top °C | Lightning |
|---|---|---|---:|---:|---:|---:|
| 00:00 | Tuas | Ground | 26.7 | 4.2 | — | — |
| 00:00 | Tuas | Satellite | — | — | 4.5 | 0 |

The dashes mean the reading was not present on that line—not that it was zero.
The line table also preserves non-reading messages, such as errors and
self-tests.

#### Station-time grid — simplified

The program matches readings by **station and timestamp**:

| Time | Station | Temp °C | Humidity % | Pressure hPa | Wind km/h | Rain mm | Cloud top °C | Lightning |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 00:00 | Tuas | 26.7 | 91 | 1010.1 | 4.2 | 0.0 | 4.5 | 0 |

The two reading lines now contribute to one row describing Tuas at 00:00.

### Data flow chart

```text
Raw sensor log
    │
    ▼
Parse each log line
    │
    ▼
LINE TABLE
One row = one recorded message
    │
    ├── Preserve messages for investigation and legacy alarms
    │
    └── Select reading lines
            │
            ▼
       Clean and combine by station and time
            │
            ▼
       STATION-TIME GRID
       One row = one station at one 10-minute step
            │
            ▼
       Anomaly detection → prediction → alerts



### 2. What does the raw log look like?

These are the first two lines from `data/raw/sg_sensor_logs.txt`:

```text
000001 01/11/2026 00:00:00  INFO : source_file recorded Temp: 26.7 C, Humidity: 91 %, Pressure: 1010.1 hPa, Wind: 4.2 km/h, Rain: 0.0 mm. Loc : Tuas, Lat: 1.32 deg N Log : 103.64 deg E

000002 01/11/2026 00:00:00  INFO : gsat_data_file recorded Cloud top: 4.5 C, Lightning: 0 strikes. Loc : Tuas, Lat: 1.32 deg N Log : 103.64 deg E
```

Both lines refer to **Tuas at 00:00 on 1 November 2026**, but contain
different readings:

- `source_file`: ground readings such as temperature, wind and rain.
- `gsat_data_file`: satellite readings such as cloud-top temperature and
  lightning.

The log also contains messages that are not regular readings. For example:

```text
000342 01/11/2026 04:30:32 ERROR : source_file packet lost,
no reading received for this 10 minute interval.
Loc : Bukit Timah, Lat: 1.33 deg N Log : 103.80 deg E
```

This error records that a reading was not received.

The raw log contains **24,747 lines** covering 1–14 November 2026.

### 3. Two tables from the same log

The project builds two useful tables from the same input:

| Table | What one row represents | Main purpose |
|---|---|---|
| **Line table** | One log line | Preserve what the system recorded |
| **Station-time grid** | One station at one 10-minute time step | Analyze readings consistently over time |

This difference is called the table's **grain**: what does one row represent?

#### 3.1 The line table

The parser separates each log line into fields such as:

- Timestamp
- Log level
- Source
- Message
- Location
- Any readings present on that line

A simplified example:

| Line | Time | Station | Source | Temp °C | Wind km/h | Cloud top °C | Lightning |
|---:|---|---|---|---:|---:|---:|---:|
| 1 | 00:00 | Tuas | Ground | 26.7 | 4.2 | — | — |
| 2 | 00:00 | Tuas | Satellite | — | — | 4.5 | 0 |

A dash means the reading was **not present on that line**. It does not mean
zero.

The line table also preserves non-reading messages, including warnings and
errors. It helps answer:

> What exactly did the system record?

#### 3.2 The station-time grid

For the grid, reading lines are matched by **station and timestamp**. Ground
and satellite values for the same station and time are combined.

The two Tuas rows above become:

| Time | Station | Temp °C | Humidity % | Pressure hPa | Wind km/h | Rain mm | Cloud top °C | Lightning |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 00:00 | Tuas | 26.7 | 91 | 1010.1 | 4.2 | 0.0 | 4.5 | 0 |

Now one row describes the available weather readings for **one station at
one time**.

### 4. Data flow chart

```text
Raw sensor log
24,747 lines
    │
    ▼
Parse each log line
    │
    ▼
LINE TABLE
One row = one recorded message
    │
    ├── Preserve messages for investigation and legacy alarms
    │
    └── Select reading lines
            │
            ▼
       Clean readings
       - Remove duplicates
       - Mark invalid values missing
       - Mark stuck temperatures missing
            │
            ▼
       Combine by station and timestamp
       Add expected 10-minute time steps
       Fill eligible short gaps
            │
            ▼
       STATION-TIME GRID
       One row = one station at one 10-minute step
            │
            ▼
       Day 2: anomaly detection
            │
            ▼
       Day 3: early-warning prediction
            │
            ▼
       Day 4: alerts and report
```

### 5. Cleaning the readings

Cleaning does not mean inventing perfect data. It means making known data
problems visible and applying consistent rules before analysis.

The steps below are applied in order. The small tables are **illustrative
examples**; the summary counts later in this note are the project's reported
results.

#### Step 1: Remove duplicate readings

The cleaner checks the combination:

```text
timestamp + station + source
```

Example:

| Time | Station | Source | Temperature | Action |
|---|---|---|---:|---|
| 10:00 | Tuas | Ground | 28.1°C | Keep |
| 10:00 | Tuas | Ground | 28.1°C | Remove |
| 10:00 | Tuas | Satellite | — | Keep: different source |

The ground and satellite rows are not duplicates of each other because their
sources differ.

**Important detail:** the code keeps the first reading row with a given
timestamp, station and source. It uses those fields as the duplicate key; it
does not compare the entire message.

**Reported result:** 15 duplicate reading lines were removed.

#### Step 2: Mark out-of-range values as missing

The project defines acceptable ranges for each reading:

| Reading | Configured range |
|---|---:|
| Temperature | 15 to 40°C |
| Humidity | 30 to 100% |
| Pressure | 980 to 1040 hPa |
| Wind | 0 to 150 km/h |
| Rain | 0 to 100 mm |
| Cloud-top temperature | −90 to 40°C |
| Lightning | 0 to 500 |

These are **project-specific rules**; they are not claims about the possible
weather everywhere.

For example, consider this row:

| Time | Station | Temperature | Humidity |
|---|---|---:|---:|
| 10:00 | Tuas | 28.1°C | 999% |

The temperature is within the configured range, but humidity is not. After
cleaning:

| Time | Station | Temperature | Humidity |
|---|---|---:|---|
| 10:00 | Tuas | 28.1°C | Missing |

Only the invalid humidity value is replaced. In pandas, the missing value is
represented by `NaN`. **Missing does not mean zero.**

**Reported result:** 15 out-of-range values were marked missing.

#### Step 3: Mark stuck temperatures as missing

The project checks for a temperature value repeated **exactly 12 or more
times in a row** among a station's observed temperature readings.

Example:

```text
Tuas temperature:

00:00   27.1°C
00:10   27.1°C
00:20   27.1°C
...
01:50   27.1°C
```

There are 12 equal observations. The project treats this as a possible
**stuck temperature probe**.

The cleaner then marks the **whole detected run** as missing, including the
earlier values—not only the 12th value.

The check:

- Is performed separately for each station.
- Uses observed temperature values.
- Does not necessarily break an equal-value run when an intervening time
  step is missing.

**Reported result:** 62 temperature values were marked missing by this rule.
This is a count of **values**, not necessarily 62 separate sensors.

##### Why is this a real-time limitation?

Suppose Tuas reports 27.1°C repeatedly:

| Time | What has been observed so far |
|---|---|
| 10:00 | One reading of 27.1°C |
| 10:10 | Two equal readings |
| … | More equal readings |
| 11:50 | The 12th equal reading |

At **10:00**, a live system has seen only one reading. It cannot yet know
that another 11 equal readings will follow.

At **11:50**, it can identify the run and revise the stored 10:00–11:50
readings to missing. However, it cannot go back and change the information
used in a warning already issued at 10:10.

When the completed historical log is cleaned, the cleaner can see the full
run and mark all 12 readings before later analysis. Therefore, a historical
analysis may not use exactly the same information that would have been
available for each decision in real time.

#### Step 4: Build the full station-time grid

After cleaning individual reading rows, the project:

1. Combines ground and satellite readings for the same station and timestamp.
2. Creates an expected row for every station at every 10-minute step.
3. Marks rows where all ground readings were missing before filling.

For example:

| Station | Time | Temperature |
|---|---|---:|
| Tuas | 10:00 | 28.0°C |
| Tuas | 10:10 | Missing |
| Tuas | 10:20 | 29.0°C |

The 10:10 row remains visible even though its reading is missing.

##### What does “wholly missing” mean?

For this project's count, a station-time row is wholly missing when **all
five ground readings** are missing:

1. Temperature
2. Humidity
3. Pressure
4. Wind
5. Rain

Satellite readings might still be present. Therefore, “all ground readings
missing” does not necessarily mean every value in the row is missing.

The `missing_reading` flag captures this condition **before interpolation**.
It remains set even if some values are filled afterward.

**Reported result:** 66 station-time rows had all five ground readings missing
before filling.

#### Step 5: Interpolate eligible short gaps

The cleaner fills some short gaps using **linear interpolation**: estimating
a missing value along a straight line between known values on either side.

It allows gaps of **one or two consecutive missing steps**. A gap must have
observed values on both sides; a gap at the edge cannot be filled this way.

##### One missing step

| Time | Before | After |
|---|---:|---:|
| 10:00 | 28°C | 28°C |
| 10:10 | Missing | **29°C** |
| 10:20 | 30°C | 30°C |

##### Two missing steps

| Time | Before | After |
|---|---:|---:|
| 10:00 | 28°C | 28°C |
| 10:10 | Missing | **29°C** |
| 10:20 | Missing | **30°C** |
| 10:30 | 31°C | 31°C |

##### Three missing steps

| Time | Before | After |
|---|---:|---:|
| 10:00 | 28°C | 28°C |
| 10:10 | Missing | Missing |
| 10:20 | Missing | Missing |
| 10:30 | Missing | Missing |
| 10:40 | 32°C | 32°C |

The three-step gap is longer than the configured maximum, so it remains
missing.

Filling is done separately for each station and reading column.

##### Interpolation limitation

The filled value is an **estimate**, not a direct measurement.

Also, the 10:10 estimate in the first example uses the **10:20 reading**.
That is available when analyzing a completed historical log, but not at
10:10 in a live system. This is a potential **look-ahead limitation** for
real-time prediction.

### 6. Understanding the Day 1 results

| Reported result | Meaning |
|---:|---|
| **15 duplicate lines** | Reading rows removed based on repeated timestamp, station and source |
| **15 invalid values** | Individual out-of-range values marked missing |
| **62 stuck temperatures** | Temperature values marked missing in detected repeated-value runs |
| **66 wholly missing rows** | Station-time rows with all five ground readings missing before filling |
| **18 still missing rows** | Rows with all five ground readings still missing after filling |
| **48 rows gained ground data** | `66 − 18 = 48` originally wholly missing rows gained at least one ground value |
| **63 `was_filled` rows** | Rows with at least one interpolated reading |
| **12,096 grid rows** | Six stations × 14 days × 144 ten-minute steps |

#### Why are 48 and 63 different?

They answer different questions:

- **48 rows** started with all five ground readings missing and gained at
  least one ground value.
- **63 rows** had at least one reading interpolated, including rows that
  already had some readings.

For example, a row could have valid wind and humidity but a missing
temperature. If temperature is interpolated, that row counts toward
`was_filled`, even though it was not wholly missing.

Also, gaining **some** ground data does not necessarily mean a row was
completely restored.

### 7. Why is the 10-minute grid useful for prediction?

Consider Tuas alone, in time order:

| Time | Distance from 04:50 |
|---|---:|
| 04:50 | Now |
| 05:00 | 1 step ahead: 10 minutes |
| 05:10 | 2 steps ahead: 20 minutes |
| 05:20 | 3 steps ahead: 30 minutes |

The regular grid allows the Day 3 target to ask:

> For this same station, is an anomaly flagged at any of the next three
> time steps?

That corresponds to the next **10, 20 or 30 minutes**.

The target is used to train and evaluate the model. The intended real-time
prediction should use information available up to the warning time; the
retrospective cleaning and interpolation limitations must be considered when
interpreting historical results.

### 8. Presentation takeaway

> We transformed individual log messages into two structured views: a line
> table that preserves what was recorded, and a regular station-time grid
> that combines ground and satellite readings. Cleaning made duplicates,
> invalid values and gaps visible, giving the anomaly and prediction stages a
> consistent 10-minute timeline.

**Important limitation to mention:** some cleaned values depend on later
observations, so the historical pipeline is not automatically equivalent to
a fully real-time system.


## Day 1: Grouping Experiments, Hurdles and Track B

### 1. What was I trying to do?

The raw log contains many repeated messages. I wanted to investigate whether
methods such as **BM25, Louvain, KMeans and embeddings** could help organize
those messages and contribute to an analysis-ready table.

For example, these two messages have similar wording:

```text
detected strong wind gust 43 km/h
detected strong wind gust 48 km/h
```

They are different log lines, but they follow the same general message
pattern:

```text
detected strong wind gust [number] km/h
```

I identified **29 recurring message types** and assigned each one a label:

| Hand label | General meaning |
|---|---|
| `WEATHER_EVENT` | A message about a weather event |
| `SENSOR_FAULT` | A message about a sensor or reading problem |
| `STATION_STATUS` | A message about station operation or status |
| `READING` | A message containing regular readings |

These labels were **my own judgments**, not independently verified ground
truth. They were useful for comparing groups, but agreement with them does
not prove that a method understood the messages correctly.

---

## 2. First, what do the methods do?

### BM25: turning words into weighted numbers

BM25 gives weight to words when comparing text. Words that are more
distinctive across the collection can be more useful for distinguishing one
message type from another than very common words.

For example, a simplified comparison might be:

```text
Message A: detected strong wind gust
Message B: detected heavy rain
```

Both contain `detected`, but words such as `wind` and `rain` help distinguish
the messages.

In this experiment, BM25 represented each message type as a **vector**: a
list of numbers derived from its words. The vector can then be used by
grouping algorithms.

**Important:** BM25 compares text; it does not by itself check whether a
humidity reading is valid or put a temperature value into the correct
column.

### SVD: compressing the vectors

The 29 message types produced vectors based on **102 terms**. SVD reduced
each vector to **10 components**—10 numerical values summarizing patterns
in the original vectors.

The 10 components retained approximately **59.3% of the measured variation**
in those vectors.

This means the compressed representation kept some of the original
information, but not all of it. It does **not** mean that 59.3% of log
messages were correctly understood.

### Louvain: grouping connected messages

Louvain groups items in a **network or graph**.

In this experiment:

1. Each message type was represented as a point in a graph.
2. Similar message types were connected.
3. Louvain looked for communities with relatively strong connections.

A similarity threshold controlled whether two types were connected. At a
threshold of `0.50`, the BM25-based experiment produced **9 groups**.

### KMeans: grouping around centers

KMeans groups numerical vectors around group centers.

The value `k` specifies how many groups to make:

- `k=4`: make four groups.
- `k=9`: make nine groups.

Unlike Louvain, KMeans requires the number of groups to be specified in
advance.

### Embeddings: another way to represent text

An embedding model turns text into a numerical vector intended to represent
aspects of the text. Similar messages can then be compared using their
vectors.

The project tested a local model called `nomic-embed-text` for suggesting
similar known message types.

An embedding is still **not proof** that a message was classified correctly
or that its numeric readings were extracted correctly.

---

## 3. How were the groups evaluated?

### Adjusted Rand Index: agreement with the hand labels

The **Adjusted Rand Index (ARI)** compares two ways of grouping items.

Here, it compared:

1. Groups produced by an algorithm.
2. The four hand-assigned labels.

A simplified interpretation is:

- **1:** perfect agreement.
- **Around 0:** agreement is about what would be expected by chance.
- **Below 0:** agreement is worse than expected by chance.

An ARI compares **group assignments**, not whether a parser extracted the
right temperature or humidity.

Because the labels were subjective and there were only 29 message types,
the score should be treated as evidence from a small experiment—not an
absolute measure of understanding.

### Silhouette score: separation between groups

The **silhouette score** describes how closely items fit within their own
group compared with other groups. It ranges from approximately −1 to 1;
higher values generally indicate more separated groups in the chosen
representation.

However:

> Well-separated groups are not necessarily useful weather categories or
> reliable alarm rules.

A clustering can look mathematically tidy while still missing messages that
matter to an analyst.

### Majority-label check

For each group, I also looked at the most common hand label inside that
group.

For the best BM25/Louvain setting, **25 of the 29 templates** shared the
majority label of their assigned group.

This is a descriptive check performed on the same small set. It is **not**
the accuracy of an independently tested classifier, and it does not mean
25 messages had their sensor values parsed correctly.

---

## 4. What the grouping experiments showed

### 4.1 BM25 and SVD

**What I tried:**

- Represent the 29 message types using BM25.
- Reduce 102 term-based dimensions to 10 SVD components.

**Result:**

- The 10 components retained approximately **59.3%** of the variation in
  the original vectors.

**What I learned:**

Text can be converted into numbers suitable for clustering. However,
compression loses some information, and a numerical representation does
not validate the values in a log line.

### 4.2 Louvain and KMeans

| Experiment | Recorded result |
|---|---|
| Louvain, best tested BM25 threshold | Threshold `0.50`; 9 groups; ARI **0.259** |
| Louvain majority-label check | **25 of 29** templates matched their group's majority hand label |
| KMeans with `k=4` | ARI approximately **−0.016** |
| KMeans with `k=9` | ARI approximately **0.230** |
| KMeans silhouette | `k=9` had the highest tested silhouette, approximately **0.379** |

**What I learned:**

The results showed some agreement with the hand labels, but not enough to
claim that the groups reliably captured message meaning. The results are
also limited by the small set of 29 subjective labels.

### 4.3 BM25 versus TF-IDF

**TF-IDF** is another method for assigning weights to words. Like BM25, it
can turn text into vectors for comparison.

| Comparison | BM25 | TF-IDF |
|---|---:|---:|
| Best tested Louvain ARI | 0.259 | 0.347 |
| KMeans `k=9` ARI | 0.230 | 0.140 |

TF-IDF scored better for the tested Louvain comparison, while BM25 scored
better for the tested KMeans `k=9` comparison.

The pairwise cosine similarities had a **Spearman correlation of 0.739**.
This means the two representations showed a reasonably similar ordering of
pairwise similarities; it does not mean they were identical.

**What I learned:**

No single method won every comparison. More importantly, neither result
demonstrated reliable sensor-value extraction or an improvement in weather
prediction.

### 4.4 Embeddings and nearest-type suggestions

For each of the 29 message types, I checked whether its nearest *other*
message type had the same hand label.

| Method | Nearest other type shared the hand label |
|---|---:|
| `nomic-embed-text` | 23 of 29 |
| BM25 comparison | 21 of 29 |

The existing log-level rule also had an ARI of **0.43** against the four
hand labels. This provided a useful simple comparison.

**What I learned:**

The embedding result was promising as a **suggestion**, but 29 examples are
too few to establish that embeddings are generally better. A person should
review a suggested label before accepting it.

### 4.5 Did grouping-derived columns improve prediction?

I ran a separate experiment that added different message-derived features to
a Random Forest model. These included:

- Log-level counts.
- Message-type counts.
- BM25 group counts.
- Embedding group counts.
- A rarity score.
- Shuffled message-type counts as a comparison.

The experiment used **10 random seeds** and a **no-gap-fill** dataset. It was
not the same input setup as the saved Day 3 notebook.

Selected average-precision results were:

| Features | Average precision |
|---|---:|
| Weather readings only | 0.9058 |
| Readings plus BM25 groups | 0.9075 |
| Readings plus embedding groups | 0.9058 |
| Readings plus shuffled message-type counts | 0.9052 |

**Average precision** summarizes the precision–recall relationship as the
prediction threshold changes. It is not the percentage of predictions
correct, and it is not the same measure as precision at a single threshold.

The BM25 difference was **0.0017**, while variation across seeds was around
**0.007**.

**What I learned:**

The small BM25 difference was not a dependable improvement in this
experiment. The results did not justify adding those grouping columns to the
main Day 3 feature set.

---

## 5. Hurdles and what I learned

### Hurdle 1: Clusters were dominated by routine messages

#### What I was trying to do

Group many log lines so that the groups would summarize useful categories.

#### What happened

In an early experiment:

- KMeans placed **24,053 of 24,747 lines**—about **97%**—in one group.
- Louvain made six groups, with **12,006 lines** in the largest group.

Many routine lines had repeated wording, so they strongly influenced the
groups.

A later training-only run used 120 BM25 terms fitted on 17,557 training
lines:

- KMeans' largest group contained **8,724 lines**—about **35.25%**.
- A nearest-neighbor Louvain graph produced **121 communities**.

The report suggested that repeated lines might have contributed to graph
fragmentation, but that possible cause was **not tested**.

#### What I tried next

I tried value-band tokens, training-only vectors and aggregation into
station-time windows.

#### What I learned

A cluster can describe how frequently wording appears—or how a graph was
constructed—rather than a useful weather event category.

---

### Hurdle 2: A tidy window cluster was not a reliable alarm

#### What I was trying to do

Group station-time windows and use the resulting state as an indication of
whether an important event occurred.

#### What happened

A v3 window-clustering experiment produced:

- Ten states.
- A high silhouette score of approximately **0.982**.
- **11,629 of 12,096 windows** in state 0.

Despite the high silhouette score, **150 of 515 windows** containing a
`WARNING`, `ERROR` or `CRITICAL` message—about **29%**—were also assigned to
state 0.

#### What I tried next

I kept explicit log-level and message-family counts rather than using
`window_state` as an alarm.

#### What I learned

A high silhouette score says something about separation in the chosen
representation. It does **not** prove that the clusters detect alert-level
events.

The v3 source template list was outside the repository and its original
build script was not included. It is therefore not the reproducible table
builder chosen for the project.

---

### Hurdle 3: Similar wording does not guarantee valid values

#### What I was trying to do

Use BM25, Louvain, KMeans or embeddings to help produce trustworthy readings.

#### What happened

One `READING` template covered **12,045 ground-reading lines**, including
lines containing impossible values.

For example:

```text
Temp: 28.1 C, Humidity: 85 %
Temp: 28.1 C, Humidity: 999 %
```

The wording is almost identical, but the second humidity value is outside
the project's configured range.

#### What I tried next

I separated two tasks:

1. **Suggest or organize message types** using text similarity.
2. **Extract and validate actual numeric values** using the parser and
   cleaning rules.

#### What I learned

Text grouping can help organize messages, but it does not by itself verify
that a reading is correct or within the project's configured range.

---

### Hurdle 4: A local LLM made a field-mapping mistake

#### What I was trying to do

Use a local `llama3.2` 3B model to help define how message fields should be
extracted.

#### What happened

In the recorded experiment, the model mapped **“Cloud top”** to `temp_c`
instead of the cloud-top field.

That distinction matters:

- `temp_c` is a **ground temperature**.
- `cloud_top_c` is a **satellite cloud-top temperature**.

The report estimated that this mapping would silently make **12,006
satellite lines** wrong. It also recorded **234 silent errors** in modified
tests.

In one per-line sample:

- **0 of 20** sampled lines were fully correct.
- Processing took about **13 seconds per line**.
- The roughly **89-hour** full-log time was an extrapolation, not a
  completed full-log run.

#### What I tried next

I also tried asking once per message type:

- 29 schema calls.
- About 47 seconds of model time.
- Human review afterward.

The cloud-top mapping mistake repeated in three further tries.

#### What I learned

An answer that looks plausible can still map a value into the wrong field.
Extraction rules need explicit fields and validation.

This was **one small model and one untuned prompt**, not a conclusion about
all language models.

---

### Hurdle 5: Choosing a parser

#### What is a parser?

A parser reads structured text and extracts its parts according to rules.

For example:

```text
Temp: 26.7 C, Humidity: 91 %
```

The parser should identify:

```text
temp_c = 26.7
humidity_pct = 91
```

#### What I compared

The investigation compared the original regex-based parser with several
alternatives, including:

- A hand-written PEG/AST parser.
- A Lark-based parser.
- A simple Drain-style template miner.

**PEG** describes grammar-style rules for recognizing the text. An **AST**
is a structured representation of what was recognized.

#### What the benchmark showed

The existing regex parser was used as the reference answer for the original
log. Therefore, matching it means **agreement with that reference**, not
independent proof of truth.

The benchmark also included modified inputs, such as:

- Reordered fields.
- Missing values.
- Unknown stations or message types.
- Malformed lines.

In the recorded 2,800 modified-line cases:

- The reference had **250 silent errors** and **50 impossible-date
  failures**.
- The PEG/AST and Lark candidates had **zero silent errors** on those cases.

The candidates and modified cases were created for this project and were not
exhaustive. The results do not prove behavior on every possible future log.

#### Why I selected PEG/AST

The recorded comparison found that PEG/AST:

- Matched the compared reference cells on the original log.
- Handled the tested field reorderings.
- Made unusual or malformed records visible.
- Found 29 message types.
- Used no regex or additional parsing package.
- Took approximately **3.08 seconds** in the recorded benchmark.

It was **not the fastest** prototype. It was selected for its structure and
tested robustness, not for speed alone.

**Naming caution:** “Prototype A” in the benchmark refers to the PEG/AST
candidate. “Track A” in the wider project refers to the original regex path.
They are not the same label.

---

### Hurdle 6: A parsed station could still disappear from the grid

#### What I was trying to do

Make sure correctly parsed readings appeared in the final station-time grid.

#### What happened

The grid was designed around six configured stations. In a prototype test,
Changi was renamed to Woodlands:

- The parser could read the name Woodlands.
- But the fixed grid did not include Woodlands.
- Changi still appeared with **2,016 empty rows**.

So successfully parsing a station name did not guarantee the grid would
include that station.

#### What I changed

The Track B builder checks station names and stops with a clear error if it
finds a station outside the configured list.

It does **not** automatically add a new station.

#### What I learned

Parser correctness and grid coverage are different checks. A table builder
should not silently omit data it does not know how to place.

---

### Hurdle 7: Estimated values can use future information

#### What I was trying to do

Fill short gaps while keeping the origin of estimated values visible.

#### Example

| Time | Recorded wind |
|---|---:|
| 10:00 | 10 km/h |
| 10:10 | Missing |
| 10:20 | 30 km/h |

Linear interpolation fills the 10:10 value as **20 km/h**.

But the estimate uses the **10:20 reading**, which would not yet be
available to a live warning system at 10:10.

#### What I kept

The Track B build records a `was_filled` marker. The reported build marked:

- **63 grid rows** with at least one interpolated value.
- **255 individual reading cells** as interpolated.

The marker helps identify estimates. It does **not** remove the look-ahead
issue or establish a real-time-safe replacement policy.

The separate no-gap-fill prediction experiment


## Day 2 — Understanding Anomalies and Episodes

### 1. What was the goal of Day 2?

Day 1 produced a clean station-time grid: one row for each station at each
10-minute step.

Day 2 asks:

> Which ground readings are unusual compared with that station's historical
> readings?

It then groups nearby unusual readings into **station episodes** and
compares those episodes with the old alarms already present in the log.

**Important distinction:**

- Day 2 detects readings that are already unusual according to a statistical
  rule.
- Day 3 attempts to predict a future anomaly.

### 2. Day 2 process chart

```text
Day 1 cleaned station-time grid
               │
               ▼
1. Compute a baseline for each station
   using readings from 1–10 November
               │
               ▼
2. Calculate z-scores for five ground readings
               │
               ▼
3. Flag a row if any ground reading has |z| ≥ 3
               │
               ▼
4. Group nearby flagged rows at the same station
   into episodes
               │
               ▼
5. Compare episodes with old WARNING/CRITICAL
   messages and investigate heat alarms
```

The four functions used for the main anomaly process are in
`src/sentinel/anomalies.py`:

| Function | What it does |
|---|---|
| `compute_baseline` | Calculates each station's historical mean and standard deviation |
| `add_zscores` | Calculates z-scores for the ground readings |
| `flag_anomalies` | Flags rows meeting the z-score rule and records the reasons |
| `find_episodes` | Groups nearby flagged rows at the same station |

---

## 3. What is a station baseline?

A **baseline** is the reference used to decide whether a reading is
unusual.

For each station and each ground-reading type, the project calculates:

- **Mean:** the average value in the selected history.
- **Standard deviation:** a measure of how spread out those historical
  readings are around the mean.

The five ground-reading types are:

1. Temperature
2. Humidity
3. Pressure
4. Wind
5. Rain

The baseline uses readings from **1–10 November**, strictly before
11 November. Each station has its own baseline.

For example, Tuas wind is compared with the Tuas wind baseline—not with the
Changi temperature baseline.

### Why use 1–10 November?

The later period, **11–14 November**, is reserved as the Day 3 test period.
Using its readings to construct the baseline would introduce information
from that test period into the reference used for evaluation.

**Important limitation:** the same 1–10 November baseline is also applied
to readings within that earlier period. For a reading on 2 November, for
example, the baseline includes later readings up to 10 November. Therefore,
the early-period Day 2 analysis is retrospective, not a reconstruction of
what would have been known on 2 November.

---

## 4. What is a z-score?

A z-score measures how far a value is above or below the selected mean,
using the standard deviation as the unit.

```text
z-score = (reading − station mean) ÷ station standard deviation
```

### Example: Tuas wind

Using the worked example from the project notes:

```text
Tuas average wind:        9.5 km/h
Standard deviation:       5.0 km/h
Wind reading:              52 km/h

z = (52 − 9.5) ÷ 5.0
  = 8.5
```

The reading is **8.5 standard deviations above** that selected baseline.

This indicates that it is statistically unusual under the chosen
reference. A z-score alone does not establish whether the reading is
physically dangerous.

### Positive and negative z-scores

| Z-score | Meaning |
|---:|---|
| `+2` | Two standard deviations above the mean |
| `−2` | Two standard deviations below the mean |
| `0` | Equal to the mean |

The project checks **both unusually high and unusually low** values.

---

## 5. What makes a row anomalous?

The rule is:

```text
Flag the station-time row if ANY ground variable has |z| ≥ 3.
```

The symbol `|z|` means the **absolute value** of the z-score:

| Z-score | Absolute value | Flagged at threshold 3? |
|---:|---:|---|
| `+3.4` | `3.4` | Yes |
| `−3.4` | `3.4` | Yes |
| `+2.9` | `2.9` | No |
| `−2.9` | `2.9` | No |

### Illustrative example: one station-time row

Suppose Tuas at 10:00 has these z-scores:

| Ground variable | Z-score | Meets `|z| ≥ 3`? |
|---|---:|---|
| Temperature | +0.8 | No |
| Humidity | −0.5 | No |
| Pressure | −1.2 | No |
| Wind | **+3.4** | **Yes** |
| Rain | +1.0 | No |

Because wind meets the rule, the **Tuas 10:00 row** is flagged as anomalous.
The recorded reason is `wind_kmh`.

If both wind and rain crossed the threshold, the result would still be
**one flagged station-time row**, with both reasons recorded.

### What if a reading is missing?

A missing reading has no usable z-score and does not itself trigger the
threshold. Another available variable on the same row can still cause the
row to be flagged.

A missing value should not be interpreted as proof that the reading was
normal.

### Day 2 result

The refreshed notebook reported **1,033 anomalous station-time rows**.

This count refers to station-time rows, not necessarily 1,033 separate
storms or 1,033 separate sensors.

---

## 6. What is an episode?

After individual rows are flagged, the project groups nearby anomalies from
the **same station** into an episode.

The rule is:

> Consecutive flagged readings at the same station belong to the same
> episode when they are no more than 20 minutes apart.

### Illustrative example

| Tuas time | Status | Explanation |
|---|---|---|
| 10:00 | Anomaly | Episode starts |
| 10:10 | Anomaly | Joins: 10 minutes after the previous anomaly |
| 10:20 | Not flagged | Not counted as an anomalous row |
| 10:30 | Anomaly | Joins: 20 minutes after the previous anomaly at 10:10 |
| 11:00 | Anomaly | New episode: 30 minutes after the anomaly at 10:30 |

```text
Tuas 10:00  Anomaly ─┐
Tuas 10:10  Anomaly  ├─ Episode 1
Tuas 10:20  Normal   │
Tuas 10:30  Anomaly ─┘

Tuas 11:00  Anomaly ─── Episode 2
```

The first episode is summarized as:

```text
Station: Tuas
Start: 10:00
End: 10:30
Anomalous rows: 3
```

The rule compares each anomaly with the **previous anomaly**, not with the
episode's start. The normal 10:20 row is between the start and end, but it
is not counted as an anomalous row.

### Can an episode contain just one anomaly?

Yes. The saved episode results include:

| Episode | Station | Start | End | Anomalous rows |
|---|---|---|---|---:|
| 1 | Bukit Timah | Nov 1, 15:20 | Nov 1, 16:00 | 5 |
| 25 | Paya Lebar | Nov 7, 15:10 | Nov 7, 15:10 | 1 |

Episode 25 contains a single flagged station-time row.

### Day 2 episode result

The **1,033 anomalous rows** were grouped into **52 station episodes**.

Anomalies at different stations are separate station episodes, even if they
could be associated with the same weather system. Therefore, 52 station
episodes do **not** necessarily mean 52 separate storms.

---

## 7. The 12 November station timeline

The saved notebook shows this sequence of episode starts:

| Station | Episode start |
|---|---|
| Tuas | 05:30 |
| Jurong West | 05:40 |
| Bukit Timah | 06:00 |
| Ang Mo Kio | 06:10 |
| Paya Lebar | 06:20 |
| Changi | 06:30 |

A simplified timeline:

```text
West                                                   East

Tuas       Jurong W.    Bukit T.    Ang Mo Kio   Paya Lebar   Changi
05:30  →     05:40   →   06:00   →    06:10   →    06:20   →   06:30
```

The start times form a west-to-east sequence in this simulated event.

The notebook uses:

```text
Assumed endpoint distance: 39 km
Time from Tuas to Changi:  60 minutes = 1 hour

39 km ÷ 1 hour = 39 km/h
```

This is a calculation based on the notebook's assumed endpoint distance and
the simulated episode start times. It is **not a directly measured storm
speed** or a validated meteorological estimate.

---

## 8. Comparing episodes with the old alarms

The original log also contains old `WARNING` and `CRITICAL` messages.

The notebook asks:

> For each detected episode, was there an old alarm at the same station
> around the time of the episode?

### The matching window

For each episode, the code searches:

- At the **same station**.
- From **60 minutes before the episode starts**.
- Through the episode's end.
- It selects the **first** old `WARNING` or `CRITICAL` in that window.

The endpoints are included.

### Illustrative example: old alarm before the episode

```text
Station: Tuas

03:50 ───── Matching window starts
04:30 ───── Old WARNING
04:50 ───── Episode starts
05:30 ───── Episode ends / matching window ends
```

The warning at 04:30 is in the window:

```text
Alarm offset = alarm time − episode start
             = 04:30 − 04:50
             = −20 minutes
```

The negative sign means the old warning appeared **before** the episode.

### Illustrative example: old alarm after the episode starts

```text
Station: Tuas

04:50 ───── Episode starts
05:00 ───── Old WARNING
05:30 ───── Episode ends
```

The alarm still matches:

```text
05:00 − 04:50 = +10 minutes
```

A positive offset means the old warning appeared **after** the episode
started.

### What did the notebook find?

- **51 of 52** station episodes had a matching old alarm in the selected
  window.
- **1 of 52** had no matching old alarm in that window.

This does **not** mean the old system predicted 51 episodes in advance.
Some matching alarms could have appeared after an episode started.

The rule matches on station and time; it does not prove that the matched
alarm and episode had the same cause.

### What does the median offset of +0.15 minutes mean?

The offset is:

```text
first matching old alarm time − episode start time
```

The median is the **middle offset** after the matched offsets are sorted.

```text
+0.15 minutes × 60 = +9 seconds
```

So the reported middle offset was approximately **9 seconds after episode
start**. This does not mean every alarm was nine seconds late: individual
alarms could be earlier or later.

A real notebook example:

| Episode | Station | Episode start | First-alarm offset |
|---|---|---|---:|
| 1 | Bukit Timah | Nov 1, 15:20:00 | +0.233333 minutes |

That offset is approximately **14 seconds after** episode start.

**Interpretation:** the middle offset was very close to episode onset. A
match in the chosen window is not necessarily a useful advance warning.

---

## 9. The heat-alarm exercise

The notebook selected old `CRITICAL` air-temperature alarm messages and
matched their time and station to grid readings.

For matching, an alarm such as `12:40:24` is assigned to the **12:40**
10-minute grid time.

The saved notebook reports:

```text
15 CRITICAL heat alarms
0 matching temperatures with |z_temp_c| ≥ 3
```

### A real notebook example

| Station | Grid time | Temperature | Temperature z-score |
|---|---|---:|---:|
| Ang Mo Kio | Nov 4, 13:40 | 35.9°C | 2.81 |

The old system recorded a heat alarm for that interval. But:

```text
|2.81| < 3
```

Therefore, the temperature did not meet the Day 2 **temperature z-score**
threshold.

This does not prove the entire station-time row was never flagged for some
other variable, such as wind or rain.

### Why can a hot reading have a z-score below 3?

The old heat rule and the z-score ask different questions.

| Method | Question |
|---|---|
| Fixed heat threshold | Has the temperature crossed the specified limit? |
| Temperature z-score | How unusual is this temperature relative to the station's selected history? |

The notebook reflection describes the old heat rule as using a fixed
**35°C** threshold.

#### Illustrative calculation

Suppose:

```text
Station mean temperature: 28°C
Standard deviation:        3°C
Current temperature:      35.5°C
```

Then:

```text
z = (35.5 − 28) ÷ 3
  = 2.5
```

| Rule | Result |
|---|---|
| Fixed threshold of 35°C | Reading is above the limit |
| Temperature z-score threshold of 3 | Not flagged: 2.5 is below 3 |

These baseline values are an **illustration**, not the actual Ang Mo Kio
baseline.

### Why does day versus night matter?

The project uses one temperature baseline per station for 1–10 November.
It combines cooler nighttime and warmer daytime readings rather than
calculating a separate baseline for each hour.

A hot afternoon can therefore cross a fixed threshold while still being
less than three standard deviations above the combined baseline.

**Key lesson:**

> A reading can be hot in absolute terms without being unusual enough to
> cross the selected z-score threshold. “Statistically unusual” and
> “potentially unsafe” are different questions.

A time-of-day baseline could be investigated, but it would need testing and
is not the current implementation.

---

## 10. What do the Day 2 tests establish?

The Day 2 tests check behavior including:

- Using the selected history for the baseline.
- The z-score calculation and sample standard deviation.
- High and low threshold cases.
- Missing z-scores.
- Episode grouping.
- The expected checkpoint counts of 1,033 flagged rows and 52 episodes.

The recorded result was **5 of 5 Day 2 tests passing**. Passing tests
support the tested behavior; they do not prove that the chosen rule is the
best operational weather-warning method.

---

## 11. Limitations and careful interpretation

### The dataset is simulated

These results describe a **synthetic two-week dataset**. They do not prove
that the same performance would occur with real stations or other seasons.

### A z-score of 3 is a chosen rule

The project uses `|z| ≥ 3`. The exercise does not establish that this is the
best operational threshold.

- A lower threshold may identify more readings but create more alerts.
- A higher threshold may reduce alerts but miss more important readings.

The appropriate trade-off needs evaluation for the intended use.

### A z-score does not prove a normal distribution

The project can calculate a mean, standard deviation and z-score without
assuming the data are normally distributed.

However, we should not automatically apply normal-distribution probabilities
to rainfall, wind or other weather variables without checking their
distributions.

### A flagged episode is not automatically a hazardous event

A flag means a reading crossed the project's statistical threshold.
Additional weather context and appropriate safety criteria are needed to
determine whether an event was hazardous.

### Many values are screened

The project checks five ground variables across many station-time rows.
There are therefore many opportunities for a value to meet the rule. A count
of flags is not automatically a count of dangerous incidents.

### Historical processing is not automatically real-time processing

The baseline is retrospective for readings within 1–10 November. Day 1
cleaning can also use future observations for stuck-sensor detection and
short-gap interpolation. Those choices matter when comparing historical
results with what a live system could have known at a particular moment.

---

## 12. Presentation takeaway

> Day 2 compared each station's ground readings with its historical
> baseline. It flagged 1,033 station-time rows with at least one z-score
> reaching ±3 and grouped nearby anomalies into 52 station episodes.
> Comparing those episodes with old alarms showed timing overlap, but not
> necessarily advance warning. The heat exercise demonstrated that a
> statistical anomaly rule and a fixed heat threshold answer different
> questions.

## Day 3 — Prediction

### 1. The goal

Day 2 identified readings that were **already anomalous** according to the
z-score rule.

Day 3 asks a different question:

> Can we use the current and recent weather readings to predict whether
> the same station will be flagged anomalous within the next 30 minutes?

The objective is to provide an early warning **before** a flagged anomaly,
rather than wait until the anomaly has already happened.

### 2. Day 3 process chart

```text
Day 1: cleaned station-time grid
               │
               ▼
Day 2: flag anomalous readings
               │
               ▼
Day 3: build a prediction dataset
       - Features: weather clues
       - Target: what happened next
               │
               ▼
Split data by time
       - Earlier data: training
       - Later data: testing
               │
               ▼
Train a Random Forest
               │
               ▼
Predict probabilities
               │
               ▼
Apply a warning threshold
               │
               ▼
Evaluate warnings and episode lead times
```

---

## 3. Features versus target

This is a central distinction:

- **Features** are the clues given to the model.
- **Target** is the answer the model is trying to predict.

For example, at **Tuas at 04:50**:

```text
PAST AND PRESENT                                  FUTURE

04:20    04:30    04:40    04:50    05:00    05:10    05:20
  │        │        │        │        │        │        │
  └────── Weather clues ─────┘        └── Anomaly check ──┘
             FEATURES                         TARGET
```

The intended design is to use current and past clues to predict a future
outcome. Historical preprocessing has some timing limitations, explained
later in these notes.

### 3.1 What is the target?

For each station and time `t`, the target asks:

> Will the same station be flagged anomalous at `t+10`, `t+20`, or
> `t+30` minutes?

| Future result | Target |
|---|---:|
| At least one of the next three rows is flagged anomalous | 1 |
| None of the next three rows is flagged anomalous | 0 |

#### Example: positive target

For Tuas at 04:50:

| Future time | Tuas anomaly flag |
|---|---|
| 05:00 | No |
| 05:10 | No |
| 05:20 | **Yes** |

Because at least one future row is flagged:

```text
Tuas 04:50 target = 1
```

The target is a **label about the future**. It is not an input available to
the model at 04:50.

#### Same-station rule

A future anomaly at Changi does not make a Tuas target positive. Targets
are calculated separately for each station.

### 3.2 What are features?

The model uses **17 features**:

| Feature group | Number | Description |
|---|---:|---|
| Current readings | 7 | Five ground and two satellite readings |
| 30-minute changes | 5 | Changes in selected readings from 30 minutes earlier |
| Recent lightning | 1 | Sum of the current and previous two lightning readings |
| Recent rain | 1 | Sum of the current and previous five rain readings |
| Time of day | 2 | Sine and cosine representation of time |
| Upstream anomaly | 1 | Whether a western station was recently flagged |
| **Total** | **17** | |

#### Current readings

The seven current readings are:

1. Temperature
2. Humidity
3. Pressure
4. Wind
5. Rain
6. Cloud-top temperature
7. Lightning

#### Changes over 30 minutes

A current reading describes the conditions now. A change describes how
conditions have moved.

Illustrative example:

```text
Wind at 04:20 = 10 km/h
Wind at 04:50 = 25 km/h

30-minute wind change = 25 − 10 = +15 km/h
```

The project calculates 30-minute changes for temperature, humidity,
pressure, wind and cloud-top temperature.

#### Recent lightning and rain

At 04:50:

- `lightning_30m` sums the readings at 04:30, 04:40 and 04:50.
- `rain_60m` sums the readings at 04:00, 04:10, 04:20, 04:30, 04:40
  and 04:50.

These are sums of the readings in the relevant rolling windows.

#### Time of day

`hour_sin` and `hour_cos` represent time of day as a circle. This helps
express that 23:50 is close to 00:00, even though the hour numbers 23 and 0
look far apart.

#### Upstream anomaly

The stations are ordered west to east. The upstream feature asks whether a
station to the west was recently flagged anomalous.

For example, when predicting at Jurong West, a recent anomaly at Tuas can
set the upstream feature to 1.

Tuas is the westernmost configured station, so its upstream feature is
always 0.

This is a **model clue**, not proof that a storm will move east.

---

## 4. How features and targets form a training example

The following row is illustrative:

| Station | Time | Wind now | 30-minute wind change | Recent lightning | Target |
|---|---|---:|---:|---:|---:|
| Tuas | 04:50 | 25 km/h | +15 km/h | 6 | 1 |

It means:

> At 04:50, Tuas had these weather clues. The historical record later
> showed at least one flagged anomaly at Tuas in the next 30 minutes.

During training, the model learns from many feature rows paired with their
known targets.

For a new prediction, the model receives the features but not the future
target.

```text
Current and recent features
            │
            ▼
   Random Forest model
            │
            ▼
Estimated probability of a flagged anomaly within 30 minutes
```

### One anomaly can create several positive target rows

Suppose Tuas is flagged anomalous at 05:20:

| Prediction time | Future window | Includes 05:20? |
|---|---|---|
| 04:50 | 05:00, 05:10, 05:20 | Yes |
| 05:00 | 05:10, 05:20, 05:30 | Yes |
| 05:10 | 05:20, 05:30, 05:40 | Yes |

The same future anomaly can make three earlier prediction rows positive.
Therefore, **positive target rows are not the same as distinct episodes**.

### Why are some grid rows removed?

The dataset builder removes:

- Rows where the station is **already flagged anomalous**, because the
  objective is to warn before an anomaly.
- Rows with a missing model feature.

The saved notebook reports **10,820 model rows**, fewer than the
**12,096 rows** in the full station-time grid.

---

## 5. Splitting the data by time

The main model uses a chronological split:

| Period | Role |
|---|---|
| 1–10 November | Training |
| 11–14 November | Test |

A time-based split reflects the intended direction of prediction: learn
from earlier data and evaluate on later data.

A separate validation sweep uses:

| Period | Role |
|---|---|
| 1–7 November | Fit the model |
| 8–10 November | Compare thresholds |
| 11–14 November | Later test period |

There are important baseline and boundary limitations in this setup; they
are explained in the hurdles section below.

---

## 6. The Random Forest

The main model is a **Random Forest** with 300 decision trees.

A simplified way to picture it:

```text
Weather features
      │
      ├── Tree 1 ── estimate
      ├── Tree 2 ── estimate
      ├── Tree 3 ── estimate
      └── ... 300 trees
               │
               ▼
       Combined probability
```

The model uses balanced class weights because positive target rows are
relatively rare.

A model probability is an estimate, not a guarantee. A probability of 0.70
does not mean an anomaly is certain to occur.

---

## 7. Probability versus warning threshold

The model produces a probability. A **threshold** converts that probability
into a warning decision.

The configured threshold is **0.30**:

| Probability | Warning at threshold 0.30? |
|---:|---|
| 0.20 | No |
| 0.30 | Yes |
| 0.45 | Yes |
| 0.80 | Yes |

The comparison is inclusive: a probability **equal to 0.30** produces a
warning.

A higher threshold generally issues warnings for fewer rows because the
model must produce a higher score. Whether that improves the useful
trade-off must be checked on the data.

---

## 8. Four possible prediction outcomes

After predictions are made, we compare them with the historical targets.

| Model decision | Flagged anomaly within next 30 minutes? | Outcome |
|---|---|---|
| Warning | Yes | **True positive** |
| Warning | No | **False positive** |
| No warning | Yes | **False negative** |
| No warning | No | **True negative** |

“Anomaly” here means **flagged by the Day 2 rule**, not independently
confirmed hazardous weather.

---

## 9. Test results at threshold 0.30

The refreshed scikit-learn 1.9.0 results report:

| | Positive target | Negative target | Total |
|---|---:|---:|---:|
| **Warning** | 51 true positives | 24 false positives | **75** |
| **No warning** | 3 false negatives | 2,598 true negatives | **2,601** |
| **Total** | **54** | **2,622** | **2,676** |

### What does this mean?

Of **75 warning rows**:

- 51 were followed by a flagged same-station anomaly within 30 minutes.
- 24 were not followed by a flagged same-station anomaly in that window.

Of **54 positive target rows**:

- The model warned on 51.
- The model did not warn on 3.

### Precision

Precision asks:

> Among the warning rows, how many had positive targets?

```text
Precision = true positives ÷ all warnings
          = 51 ÷ 75
          = 0.680 = 68.0%
```

### Recall

Recall asks:

> Among the positive target rows, how many received warnings?

```text
Recall = true positives ÷ all positive targets
       = 51 ÷ 54
       ≈ 0.944 = 94.4%
```

### Other recorded metrics

| Metric | Recorded value | General meaning |
|---|---:|---|
| F1 | 0.791 | A combined measure of precision and recall |
| ROC-AUC | 0.997 | How well the scores rank positive above negative rows across thresholds |
| Average precision | 0.885 | A summary of the precision–recall relationship across thresholds |

A high ROC-AUC does not guarantee that a particular warning threshold has
the desired precision or recall.

---

## 10. What changes at threshold 0.50?

The separate exercise also evaluated a stricter threshold of 0.50:

| Result | Threshold 0.30 | Threshold 0.50 |
|---|---:|---:|
| Warning rows | 75 | 39 |
| Precision | 68.0% | 82.1% |
| Recall | 94.4% | 59.3% |

At 0.50, the model issued fewer warnings. A larger proportion of those
warnings matched positive targets, but it warned on a smaller proportion of
all positive target rows.

> At 0.30, the model caught more positive rows but produced more warning
> rows that did not match the 30-minute target. At 0.50, warnings were
> more selective, but more positive rows were missed.

These are results for this test set, not a guarantee of performance on
future real data.

---

## 11. How was 0.30 selected?

The refreshed 1.9.0 validation sweep:

- Fit the model on 1–7 November.
- Evaluated candidate thresholds on 8–10 November.
- Chose the **lowest tested threshold** with precision of at least 0.75.

| Validation threshold | Precision | Recall | Warning rows |
|---:|---:|---:|---:|
| 0.20 | 0.711 | 1.000 | 38 |
| **0.30** | **0.750** | **1.000** | **36** |
| 0.40 | 0.818 | 1.000 | 33 |
| 0.50 | 0.867 | 0.963 | 30 |
| 0.60 | 0.893 | 0.926 | 28 |

Under that rule, **0.30** was the lowest tested threshold meeting the
precision requirement.

These are **validation results**, not the test results in the preceding
section. The validation setup also has the baseline and split-boundary
caveats described below.

---

## 12. Prediction rows versus station episodes

Prediction-row metrics and episode metrics count different things.

One episode can be preceded by several warning rows:

```text
04:50 ── Warning ─┐
05:00 ── Warning ─┼── These may all refer to the same approaching
05:10 ── Warning ─┘   station episode.
05:20 ── Episode starts
```

Therefore:

- 75 warning rows do not mean 75 separate storms.
- 51 true-positive rows do not mean 51 separate episodes.

The recorded 1.9.0 episode evaluation reported that **17 of 17 test station
episodes** had a qualifying prediction 30 minutes before episode start.

That is an **episode-level** result before the Day 4 alert cooldown. It is
not the same calculation as Day 3's 51/75 row-level precision.

---

## 13. Day 3 hurdles: baseline, gap filling and split boundaries

The key question is:

> Did the historical evaluation always use only information that would
> have been available at the time of a real warning?

### 13.1 Baseline: which days define “normal”?

The main saved pipeline and Day 3 notebook use a Day 2 baseline calculated
from **1–10 November**.

A separate sensitivity experiment used **1–7 November**.

| Baseline | Role |
|---|---|
| **1–10 Nov** | Used by the main saved pipeline and notebook |
| **1–7 Nov** | Used in a separate sensitivity experiment |

The validation period is 8–10 November. Therefore, the ordinary 1–10
baseline includes the validation period being assessed.

Changing the baseline can change z-scores, anomaly flags and prediction
targets. For example:

```text
Baseline A: z = 2.99 → not flagged
Baseline B: z = 3.01 → flagged
```

In the recorded alternative-baseline check:

- 57 training anomaly flags changed.
- 59 training targets changed.
- Zero validation anomaly flags changed.

Those findings apply to that particular check; they do not prove every
future split is safe.

The 1–7 baseline is before the validation period, but applying the complete
1–7 baseline to early rows within those same days is still retrospective.

### 13.2 Gap filling can use future readings

Example:

| Time | Recorded wind |
|---|---:|
| 10:00 | 10 km/h |
| 10:10 | Missing |
| 10:20 | 30 km/h |

Interpolation fills 10:10 as **20 km/h** using both neighboring readings.

For a historical chart, this can be a useful estimate. But a live system at
10:10 cannot know the 10:20 reading yet. Using the filled value as though it
were available at 10:10 introduces **look-ahead**.

The recorded build marked **63 grid rows** as filled, and the saved Day 3
notebook reported **11 filled test rows** used.

Those counts show exposure to filled values; they do **not** prove that
interpolation changed a particular warning or the model's performance.

### 13.3 The stuck-sensor rule uses hindsight

The existing cleaner marks an entire run of at least 12 equal observed
temperatures missing. A live system cannot know at reading 1 that the run
will eventually reach reading 12.

| Rule | Values masked in the recorded dataset |
|---|---:|
| Existing retrospective rule: mask the whole run | 62 |
| Separate live-style experiment: mask from reading 12 onward | 51 |

The live-style rule was an **experiment**, not a replacement for the saved
main pipeline.

### 13.4 Target windows can cross split boundaries

A target looks 10, 20 and 30 minutes forward.

Consider a training row at **10 November, 23:50**:

| Time | Role |
|---|---|
| Nov 10, 23:50 | Training prediction row |
| Nov 11, 00:00 | First future step; test period begins |
| Nov 11, 00:10 | Second future step; test period |
| Nov 11, 00:20 | Third future step; test period |

The training row's target can depend on test-period outcomes.

**Crossing midnight itself is not a problem.** For example, a 5 November
training row looking into 6 November remains within the training set. The
concern is crossing into a **different split**.

The notebook identified **18 training rows that could cross** the test
boundary. In the recorded check, removing test-period readings changed
**zero** of those target labels.

That is reassuring for those checked labels, but it does not prove that the
whole evaluation is leakage-free.

#### What is a boundary purge?

A boundary purge removes earlier-side examples whose target windows reach
the next split.

For a midnight boundary and a 30-minute target:

| Earlier-side row | Latest target time | Purge? |
|---|---|---|
| 23:20 | 23:50 | No |
| 23:30 | 00:00 | Yes |
| 23:40 | 00:10 | Yes |
| 23:50 | 00:20 | Yes |

A separate stricter experiment used boundary purges. It did not delete the
raw log or replace the saved main pipeline.

### 13.5 Missing future data can mean “unknown”

Suppose a target window contains:

| Future time | Status |
|---|---|
| +10 min | Not flagged |
| +20 min | Ground readings missing |
| +30 min | Not flagged |

The missing middle step does not prove the station was normal then.

The current binary target can treat an unobserved anomaly status as false.
A separate stricter experiment considered an **unknown** target when there
was no known positive but required future information was missing.

If any future step was already known to be anomalous, the target could
still be known positive even if another step was missing.

At the end of the dataset, an incomplete future horizon also cannot prove
that no future anomaly occurred.

### 13.6 The stricter experiment was separate

The recorded validation experiment combined several more cautious choices:

- No gap filling.
- A live-style stuck-temperature rule.
- A 1–7 November baseline.
- Known and unknown anomaly/target states.
- Stricter feature-availability checks.
- Purges at split boundaries.

It retained fewer rows because more uncertain cases were excluded.

| Approach | Learning rows | Validation rows |
|---|---:|---:|
| Original filled approach | 5,695 | 2,449 |
| Stricter experiment | 4,982 | 2,063 |

The experiment changed several things at once, so it was a **sensitivity
comparison**, not proof of a model improvement. Its recorded results used
scikit-learn 1.7.2 and were not rerun under 1.9.0.

---

## 14. Why did the scikit-learn version matter?

The project recorded different results from the same model settings under
different scikit-learn versions.

| Environment | Day 3 tests | Positive test rows caught at 0.30 |
|---|---:|---:|
| Historical scikit-learn 1.7.2 | 8 passed, 1 failed | 43 of 54 |
| Refreshed scikit-learn 1.9.0 | 9 passed | 51 of 54 |

The investigation found that the Random Forest's handling of balanced
class weights differed between the versions. The same seed and model
settings therefore did not produce identical trees or probabilities.

This is a **reproducibility lesson**: record library versions when reporting
model results.

Passing the tests on simulated checkpoint data does not establish
real-time reliability.

---

## 15. Day 3 versus Day 4 scoring

| | Day 3 evaluation | Day 4 alert check |
|---|---|---|
| What is counted? | Prediction rows | Retained early-warning alerts |
| Future window | Next 30 minutes | Within 60 minutes |
| Cooldown applied? | No | Yes |

For example, Day 3's **51/75 warning rows** and Day 4's **17/22 retained
early warnings** are not directly interchangeable metrics.

---

## 16. Presentation takeaway

> Day 3 trained a Random Forest to estimate whether a station would be
> flagged anomalous in the next 30 minutes. At the selected 0.30 threshold,
> the refreshed test evaluation caught 51 of 54 positive target rows, with
> 24 warning rows that did not match the 30-minute target. The analysis also
> identified important limitations involving retrospective baselines,
> interpolation, missing data and split boundaries.


## Day 4 — Alerts and Reporting

### 1. The goal

Day 3 produces a probability that a station will be flagged anomalous
within the next 30 minutes.

Day 4 turns predictions and detected anomalies into alert candidates,
formats them as messages and evaluates which alerts would be retained.

There are two alert kinds:

| Alert kind | Meaning |
|---|---|
| **EARLY WARNING** | The model predicts an anomaly may occur within 30 minutes |
| **ANOMALY** | A station has just started a consecutive run of flagged readings |

The project can prepare messages for Gmail and WhatsApp, but the exercises
discussed below used a **reference replay and dry-run behavior**. The alert
counts are not counts of messages actually sent.

### 2. Alert process chart

```text
Day 3 prediction probabilities
and Day 2 anomaly flags
              │
              ▼
Create alert candidates
   - Early warning
   - Anomaly-run start
              │
              ▼
Apply 60-minute cooldown
by station and alert kind
              │
              ▼
Retained alert rows
              │
              ├── Score early warnings against later anomalies
              │
              └── Format messages for the outbox or delivery
```

---

## 3. What is a cooldown?

A **cooldown** prevents repeated alerts of the same kind for the same
station within a set period.

The project uses **60 minutes**.

Illustrative example:

```text
04:50  Tuas early warning → kept
05:00  Tuas early warning → blocked
05:10  Tuas early warning → blocked
05:20  Tuas early warning → blocked
05:50  Tuas early warning → eligible again
```

The 05:50 candidate is eligible because exactly 60 minutes have passed since
the last kept Tuas early warning.

The cooldown helps reduce repeated messages and potential **alert fatigue**:
a situation where too many alerts make it harder for people to pay
attention.

### 3.1 Separate cooldown clocks

The cooldown is tracked separately for each combination of:

```text
station + alert kind
```

| Existing alert | New candidate | Same cooldown clock? |
|---|---|---|
| Tuas early warning | Tuas early warning | Yes |
| Tuas early warning | Changi early warning | No: different station |
| Tuas early warning | Tuas anomaly alert | No: different alert kind |

A Tuas anomaly alert can therefore be kept while the Tuas early-warning
cooldown is active.

---

## 4. First notebook exercise: what does cooldown change?

The exercise used the provided Day 3 **reference replay**, containing 3,456
station-time rows. It compared alert candidates with no cooldown against
the configured 60-minute cooldown.

| Alert kind | No cooldown | 60-minute cooldown | Suppressed |
|---|---:|---:|---:|
| Early warning | 75 | 22 | 53 |
| Anomaly | 20 | 19 | 1 |
| **Total** | **95** | **41** | **54** |

### How to interpret this table

Without cooldown, the replay produces **95 candidate alert rows**.

With cooldown:

- **41 alert rows** are retained.
- **54 candidates** are suppressed.

For early warnings specifically:

```text
75 warning candidates
       │
       ▼
60-minute cooldown
       │
       ▼
22 retained early warnings
```

These are **replayed alert decisions**, not 95 or 41 messages actually
sent.

Fewer messages can reduce alert fatigue. However, suppressing a later
message is not automatically harmless: it might contain a higher risk
score or describe a new anomaly-run start.

---

## 5. Tuas example: cooldown and rising probability

The reference replay shows these early-warning candidates for Tuas on
12 November:

| Time | Candidate | Probability | Decision |
|---|---|---:|---|
| 04:50 | Early warning | 0.459 | Kept |
| 05:00 | Early warning | 0.965 | Blocked: 10 minutes since the kept warning |
| 05:10 | Early warning | 0.995 | Blocked: 20 minutes since the kept warning |
| 05:20 | Early warning | 0.992 | Blocked: 30 minutes since the kept warning |
| 05:30 | Anomaly alert | Not applicable | Kept: different alert kind |

### Why were the later warnings blocked?

The last kept **Tuas early warning** was at 04:50. Each later early-warning
candidate was less than 60 minutes after it.

The cooldown does **not** compare probability values:

```text
04:50  probability 0.459 → kept
05:10  probability 0.995 → blocked
```

This is a trade-off:

- **Benefit:** fewer repeated messages.
- **Limitation:** a later, much higher score does not override the
  cooldown.

An escalation rule could be investigated, but it was not tested as part of
this exercise.

### Why was the 05:30 anomaly alert kept?

An early warning and an anomaly alert have different cooldown clocks. The
04:50 early warning did not block the different-kind anomaly alert at
05:30.

---

## 6. The model's 30-minute target versus Day 4's 60-minute scoring

These are different checks.

### Day 3: 30-minute target

For the kept Tuas warning at **04:50**, Day 3 asks:

> Was Tuas flagged anomalous at 05:00, 05:10 or 05:20?

Those three rows were not flagged. Therefore, the warned prediction row is
a **false positive for the 30-minute target**.

### Day 4: 60-minute alert scoring

Day 4 asks whether a same-station flagged anomaly appears in the inclusive
window:

```text
04:50 through 05:50
```

Tuas was flagged anomalous at **05:30**, 40 minutes after the warning.

| Check | Result for Tuas warning at 04:50 |
|---|---|
| Day 3: anomaly in the next 30 minutes? | No |
| Day 4: anomaly in the 60-minute scoring window? | Yes |

Both results can be correct because they answer different questions.

The Day 4 match does **not** prove the advertised 30-minute target was met:
the anomaly in this example occurred 40 minutes later.

### Anomaly alerts marked true

Day 4 scoring marks **anomaly alerts as true by definition**, because they
are created when an anomaly is already being flagged.

Therefore, the `19/19` anomaly-alert result is **not a prediction
performance score**.

---

## 7. Final exercise: warnings without a matching anomaly

After cooldown, the reference replay retained **22 early-warning rows**:

```text
22 retained early warnings
          │
          ├── 17 had a same-station flagged anomaly within 60 minutes
          │
          └──  5 had no such match within 60 minutes
```

The exercise checks each warning separately:

> Was at least one ground-reading anomaly flagged at the same station in
> the inclusive 60-minute window after the warning time?

### Example: warning with a match

```text
10:00                         10:40                 11:00
  │                             │                     │
  ▼                             ▼                     ▼
Warning kept              Anomaly flagged       Window ends
```

The warning has a match because an anomaly was flagged at the same station
within the window.

### Example: warning without a match

```text
14:10                                               15:10
  │                                                   │
  ▼                                                   ▼
Warning kept ───── No same-station anomaly ───── Window ends
```

This warning appears in the unmatched table.

“No match” does **not** prove that no weather occurred. It means only that
the project's rule did not flag a same-station ground anomaly within the
chosen window.

### The five unmatched warnings

| Station | Warning time | Probability | Cloud top | Lightning |
|---|---|---:|---:|---:|
| Tuas | Nov 11, 14:10 | 0.688 | −26.7°C | 2 |
| Bukit Timah | Nov 12, 16:20 | 0.566 | −26.3°C | 0 |
| Changi | Nov 13, 11:40 | 0.561 | −30.2°C | 0 |
| Changi | Nov 13, 15:10 | 0.430 | −25.5°C | 0 |
| Ang Mo Kio | Nov 14, 04:00 | 0.335 | −21.7°C | 0 |

For example, the Tuas warning at 14:10 was checked against Tuas anomaly
flags from **14:10 through 15:10**. No matching ground anomaly was flagged
in that window.

The cloud-top and lightning values provide context about the readings at
warning time. They do not, on their own, prove why the model produced a
particular probability. They also do not decide whether the later anomaly
match occurred.

**Important:** 17 counts **warning rows with a match**. It does not
necessarily mean 17 distinct anomalies, episodes or storms.

---

## 8. Prediction rows, alert rows and episodes

These are different units:

| Unit | Meaning | Example |
|---|---|---|
| Prediction row | One model score at one station and time | Tuas at 04:50 |
| Alert row | A candidate retained by the alert rules and cooldown | Tuas early warning at 04:50 |
| Station episode | Nearby anomalies grouped at one station by the Day 2 rule | Tuas anomalies beginning at 05:30 |

### Why do the counts differ?

```text
Several prediction rows
04:50, 05:00, 05:10, 05:20
             │
             ▼
Threshold + cooldown
             │
             ▼
One retained early-warning alert
04:50
             │
             ▼
Later anomalous readings may form
a station episode
```

The Day 3 result of **75 warning prediction rows** and **17/17 test station
episodes warned** comes from the Track B evaluation.

The Day 4 count of **22 retained early warnings** comes from the reference
replay after cooldown.

These are different units and calculations, not competing counts of the
same thing.

---

## 9. One interval, two anomaly-grouping rules

Day 2 and Day 4 do not use the same definition of an anomaly sequence.

### Day 2 station episode

Day 2 groups anomalous readings at the same station when consecutive
anomaly timestamps are **at most 20 minutes apart**.

A normal row in between does not necessarily split the episode.

### Day 4 consecutive anomaly run

Day 4 considers a new anomaly alert when:

```text
Previous station reading: not anomalous
Current station reading:  anomalous
```

A normal reading ends the consecutive run. When a new run begins, cooldown
then determines whether the alert candidate is retained.

### Actual Tuas example: 14 November

| Time | Anomalous? | Day 2 | Day 4 |
|---|---|---|---|
| 16:10 | Yes | Part of an episode | Existing anomaly run |
| 16:20 | Yes | Same episode | Existing run continues; no new candidate |
| 16:30 | No | Does not necessarily split the episode | Run stops |
| 16:40 | Yes | Same episode: 20 minutes after 16:20 | New run starts; anomaly alert kept |
| 16:50 | No | Does not necessarily split the episode | Run stops |
| 17:00 | Yes | Same episode: 20 minutes after 16:40 | New run starts; alert suppressed |

### Why is 16:20 not a new Day 4 run?

```text
16:10  Anomaly
16:20  Anomaly  ← continues the existing run
```

The preceding reading was already anomalous, so the 16:20 reading is not a
new run start.

### Why does a new run start at 16:40?

```text
16:20  Anomaly
16:30  Not anomalous  ← the consecutive run stops
16:40  Anomaly        ← a new run starts
```

The previous reading at 16:30 was not anomalous, so 16:40 starts a new
consecutive run.

### Why was 16:40 kept?

The saved alert output shows the previous kept Tuas anomaly alert was at
**05:10**, not 16:20. By 16:40, more than 60 minutes had passed.

### Why was 17:00 suppressed?

A new run started at 17:00, but only 20 minutes had passed since the kept
16:40 Tuas anomaly alert. The same-station, same-kind cooldown therefore
suppressed it.

If an anomaly alert had actually been kept at 16:20, the 16:40 candidate
would have been suppressed. In this replay, 16:20 was an anomalous reading
but **not a new alert candidate**.

These are replayed alert decisions, not messages sent.

---

## 10. Tests and delivery

### Tests

At an earlier point, **7 selected Day 4 tests passed**, with two delivery
tests deselected.

Later, the reported full project run was **43 tests passed**, and the
progress check marked Day 4 **9/9 done**.

The earlier 7-test result is a historical snapshot, not the final reported
test status. Fake-service tests check code behavior but do not by themselves
prove real-world message delivery.

### Gmail

The Gmail-only project test email was received. It was a **test message**,
not an actual weather alert.

### WhatsApp

A Twilio trial template message was received. It was **not a custom project
weather alert**. Custom WhatsApp delivery was deferred.

### Dry run versus live delivery

| Mode | Behavior |
|---|---|
| Dry run | Produces alert outputs without sending messages |
| Live mode | Attempts configured message delivery, subject to project controls |

The project dry run reported **zero emails and zero WhatsApp messages
sent**. A live run is limited to at most three alerts.

Credentials are intended to remain in the local `.env`, not in source
code. The combined live pipeline should not be used while custom WhatsApp
delivery is deferred.

---

## 11. Key results and context

| Stage | Result | Context |
|---|---|---|
| Raw input | 24,747 log lines | Simulated data across six stations |
| Day 1 grid | 12,096 rows | One station per 10-minute step |
| Day 2 | 1,033 flagged rows; 52 station episodes | A statistical flag is not automatically a hazard |
| Day 3 | 51/54 positive test rows warned at threshold 0.30 | Row-level result under scikit-learn 1.9.0 |
| Day 3 episode check | 17/17 test station episodes had a qualifying prediction | Before Day 4 cooldown |
| Day 4 cooldown | 95 candidates reduced to 41 retained alert rows | Reference replay, not messages actually sent |
| Day 4 warning scoring | 17/22 retained early warnings matched an anomaly within 60 minutes | Different from Day 3's 30-minute target |
| Delivery | Gmail test and Twilio template received | Custom WhatsApp weather alert deferred |

---

## 12. Limitations and claims to avoid

### The project uses simulated data

The readings and messages are not official weather observations or
warnings. Fourteen simulated days do not establish performance on real
sensor networks.

### Historical results do not prove real-time reliability

The baseline, interpolation, stuck-sensor rule and split boundaries have
timing limitations. In particular, some filled historical values use later
observations that would not yet be available to a live system.

### A 60-minute match is not a 30-minute forecasting success

Day 4's alert scoring uses a different window from the Day 3 target. The
two results must not be presented as the same precision metric.

### Anomaly alerts are not forecasts

Day 4 scoring marks anomaly alerts true by definition. That result does
not measure early-warning performance.

### Cooldown can suppress useful information

The current cooldown does not escalate when a later risk score rises. It
also suppressed one separate anomaly-run start in the reference exercise.
The impact on detection of all episodes was not established.

### Delivery is not fully verified for custom WhatsApp alerts

The Gmail-only project test was received, and the Twilio trial template
worked. Neither was a real weather alert; custom project WhatsApp delivery
remains deferred.

### Some comparison evidence is not independently rerunnable

Track A/Track B comparisons were recorded from in-memory checks, but no
dedicated comparison script or test was saved. A formal repeat would need a
reproducible procedure against a known project version.

### Model results depend on the environment

The project recorded different Day 3 outcomes under scikit-learn 1.7.2
and 1.9.0. Report the version alongside the results.

---

## 13. Overall Day 4 takeaway

> Day 4 converts predictions and detected anomalies into alert candidates,
> uses cooldown to reduce repetition, and checks whether retained warnings
> were followed by flagged anomalies. The work also shows important
> trade-offs: cooldown can suppress useful updates, 60-minute alert scoring
> differs from the 30-minute model target, and test delivery is not the
> same as an operational weather warning.