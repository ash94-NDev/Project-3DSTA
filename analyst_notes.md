## Purpose and scope
SG Weather Sentinel detects unusual station readings and estimates whether an anomaly will occur at the same station in the next 30 minutes. This evaluation uses simulated ground and satellite readings from six Singapore stations over 1-14 November 2026. The dry run produced local alert records only; no messages were sent.

## Data preparation
The pipeline parsed 24,747 log lines and combined ground and satellite readings into a grid of 12,096 ten-minute station records. The original warning and critical messages were retained separately for comparison with detected episodes.

- Quality checks removed 15 duplicate reading lines and masked 15 impossible values, such as 999% humidity and 0.0 hPa pressure, plus 62 temperatures from stuck probes.
- Of 66 records initially missing all ground measurements, 48 regained some data through short-gap interpolation. The other 18 were part of a three-hour outage at Paya Lebar on 5 November and remained without ground readings.

## Anomaly findings
A z-score measures how far a reading is from its station's historical average, in standard deviations. A record was flagged when any ground measurement was at least three standard deviations above or below its 1-10 November baseline. Nearby flagged records at the same station formed an episode: 1,033 flagged records formed 52 station episodes.

On 12 November, episodes began progressively farther east: Tuas at 05:30, Jurong West at 05:40, Bukit Timah at 06:00, Ang Mo Kio at 06:10, Paya Lebar at 06:20, and Changi at 06:30. Wind and rain contributed to the flags at all six stations. The one-hour sequence is consistent with the simulated west-to-east event; it is not a measured storm trajectory.

## Prediction performance
At the 0.30 threshold, the Random Forest flagged 75 of 2,676 test prediction rows. Each row represents one station at one time, so several rows can refer to the same upcoming episode.

- Precision was 68.0%: 51 of the 75 warning rows had an anomaly at the same station in the next 30 minutes. The other 24 were false positives for that window.
- Recall was 94.4%: the model warned on 51 of the 54 rows with a positive 30-minute target and missed three.
- Before cooldown, all 17 test station episodes had a qualifying prediction 30 minutes before their start. This measures coverage of episode starts, not the number of alerts retained or sent.

## Alert performance and cooldown
The 60-minute cooldown applies separately to each station and alert type. It reduced 95 candidates to 41 retained alerts: 22 early warnings and 19 anomaly alerts. Of the 22 retained early warnings, 17 were followed by an observed anomaly at the same station within 60 minutes; five were not. This is a different measure from both 30-minute precision and pre-cooldown episode coverage.

At Tuas on 12 November, the 04:50 warning was retained at a score of 0.459. At 05:20, a higher-scoring warning (0.992) was suppressed because only 30 minutes had elapsed. The 05:30 anomaly alert was retained because it was a different type. The 04:50 warning missed the 30-minute prediction window but met the 60-minute alert criterion. Cooldown reduces repeated notifications, but it can also suppress a later warning with a higher score.

## Limitations and recommendations
- The evaluation covers 14 simulated days and six stations. The model predicts statistical anomalies, not verified hazards. For example, some simulated hot afternoons triggered legacy heat alarms without crossing the z-score threshold. Neither model signals nor these test scores establish real-world performance.
- Short-gap interpolation uses later readings that would not have been available at prediction time. Eleven test prediction rows had an interpolated value at their timestamp; the effect on performance is not established. Rows missing required inputs are not scored, and an unobserved anomaly during a gap can be counted as no anomaly in the evaluation.
- Re-evaluate on independent periods using only data available at prediction time. Track missing observations separately from normal readings, and compare thresholds and cooldown settings using false-warning counts, missed episodes, and lead time.
