# Reconstructing the evidence

Three different checks are useful. First, does moving an operator preserve the task's actions? Second, can a reader recover the values reported from the recorded runs? Third, could those measurements be repeated on new hardware? The first two checks run locally. The third would require the original deployment or a comparable testbed, workloads and model weights.

## Run from an unmodified copy

| Command | Checks | Requirements |
| --- | --- | --- |
| `python review.py --quick` | Compare source and wheels, placement, message bodies, action sequences, feedback and cleanup | Python 3.10+ |
| `python review.py --out receipt.json` | Reconstruct the recorded outcomes, compare against reference tables and explain selected paper values | Python 3.10+ and writable temporary storage |
| `python review.py --full --out full.json` | All preceding steps plus the archived component and loopback checks | Also pip and `jsonschema>=4.18,<5` in this interpreter, plus permission to use localhost |

Use Python without `-O`. The default path runs the portable tests directly from the included sources. The extended path temporarily installs the historical wheels with index access disabled. It does not contact a live network controller.

The entry point verifies the outer file manifest, unpacks the frozen evidence in temporary storage, reruns the scripts below and verifies the inner manifest again. The six audit commands compare parsed CSV rows against their reference exports. The dynamic-task verifier checks the two cohorts and pooled exports. The JSON receipt identifies the reference files and records the derived values. [claims.py](claims.py) checks selected fields after replay. It does not validate every cell, confidence interval or figure in the paper.

## From a claim to a file

Open [the frozen kit](evidence/AFS-Research-0.5.0.zip) in a separate folder to inspect the records. All paths below are relative to its inner root except the first row. Each command shown as an audit script is invoked automatically by [review.py](review.py).

| TNSM table | What is checked | Data path and reconstruction |
| --- | --- | --- |
| III | Ten mean wall-time savings over five model configurations and one or four streams | [depth_contrasts.csv](evidence/depth_contrasts.csv) comes from the earlier archive. Filter the pinned wall metric at depth 8 and prefix 900. This row reads published contrasts. See below for how to reconstruct them from raw logs. |
| IV | Compare identical answers for commonly admitted workflows, then count timely correct results in the matched cohorts | `verify.py` → `expected/table-IV.csv` |
| VI | Paired changes under the uplink-limited and downlink-heavy conditions | `verify.py` → `expected/paired-gate.csv` |
| VII | Original transfer gap and change after including fresh cost | `verify.py` → `expected/table-VII.csv` |
| VIII and Fig. 9 | Correct replies before the deadline, background delay and the timing of the first guard intervention | `multiuser/audit.py` → `expected/multiuser/` and the original `data/multiuser/warm/` logs. The current [plot](rebuild_figure9.py) and [table](table_viii.py) scripts are in the outer bundle. |
| IX | Offers and timely completions by policy | `pfguard/audit.py` → `expected/pfguard/summary.csv`. See also `guard/audit.py` for the separate guard study. |
| X | Separate accuracy from timeliness and compare the exceptional p95 RTT against its paired Serial window | `flight/audit.py` → `expected/flight/summary.csv`, `blocks.csv` and `paired.csv`. The separate `guard/` and `flight/` warm-up files are unscored. |
| XI | Episode counts, repair location, calls, one-second completions and the paired interval | `dynamic/verify.py` → `dynamic/pooled/summary.csv` and `paired.csv` |

For Table III the input is a byte-identical copy of [the archive's exported contrasts](https://github.com/Tongji708A/profiling-ai-massive-multi-agent-systems-in-6g-oran/blob/a828e7e9ae31a765d945395c992ed7566923de7d/vllm_4gpu_20261001/exp/r260401/results/summary/depth_contrasts.csv). To reproduce the measurement contrasts from the original logs, use [the public procedure](https://github.com/Tongji708A/profiling-ai-massive-multi-agent-systems-in-6g-oran/review/README.md) in the pinned repository checkout. The portable kit uses the exported file to identify the measured rows for Table III. Fresh model timing requires equivalent hardware.

The archived kit also includes `static_scene/audit.py`, `stability.py`, the protocol description and instructions for optional simulator replay. The latter can reconstruct recorded decisions without obtaining the original GPU timing. The earlier benchmark runs, the two-UE trials and the single-UE tasks have different experimental units.

## Interpret the paired observations

In the upper panel of Table IV, a comparison on the shared workflows must use the same task IDs across policies. The stateful policies sent 81,413 bytes over that subset. The full upper-panel aggregate also includes the additional admitted task and is 85,852 bytes, or 83.8 KiB. This is why the two totals differ.

In Table X the background comparison uses Serial from the same block. At 2.05 s spacing the exceptional adaptive window had 59.52 ms p95 RTT against 53.05 ms under Serial. The increase was 12.2% relative to Serial. The allowed increase was 10%. Reconstruct the ratios from the unrounded records.

### What changed in the matched follow-up?

Run `python deadline_evidence.py --out new-deadlines` from the outer kit. The [script](deadline_evidence.py) reads the original archive without editing it. It also runs as part of the default review.

* **Table IV, lower panel.** Pair `data/cuda/*_fixed_replay.json` with `*_fixed_delta.json` at the same model and seed. A matching cohort hash establishes the same offered workload. Use task IDs 0 through 17 in each cohort. If an offered ID is absent from an arm, that arm rejected the task. The [pairs](deadlines/table-IV-pairs.csv) include those offers. Within each common admission the script checks deadlines, final text and the original correctness flag. The net gain equals previously late correct answers recovered plus timely correct answers newly admitted, less any previously timely correct answers lost. A missing time is a rejection. A wrong answer never contributes to this count.
* **Fig. 7(c).** For each arm, divide the sum of server times including reload by the sum of workflow times for the same nine workflows. The [time breakdown](deadlines/fig7-time.csv) describes the combined configuration. It cannot identify the cause of the largest delay.
* **Tables VIII and X.** The [error breakdown](deadlines/table-VIII-X-errors.csv) uses warmed two-UE blocks 0–2 and the six measured blocks at each burst spacing (50–55 for 2.05 s, 56–61 for 0.90 s). Reconstruct the target and offset from the workload generator. Compare the extracted first value with the target and apply the same deterministic subtraction. Check the original two-second budget and match error IDs across policies. The comparison in Table X covers Packed and the four delegated variants. Its separate Serial baseline had client errors, which remain misses in the paper. The timer starts at the scheduled arrival and stops at receipt of the final result. Packed calls close afterward. The edge closes a delegated session before it replies. Check the timer in `flight/client.py`, the delegated path in `afs_edge/__init__.py` and the closed flag in `flight/audit.py`.
* **Control thresholds.** The paired CUDA code counts crossings of the historical 85% threshold for diagnosis. With the pin pool capped at 72%, only the added 60% occupancy condition can suppress an increase on that basis. In the simulated policy the 80% pin cap constrains admission, while the periodic eviction-miss threshold is 0.20. The 0.22 threshold belongs to the arrival check.

## Inspect a strong baseline in Table XI

In `dynamic/data/` and `data2/`, two independent orders cover the same six implementations. The two tasks have 48 scored scenes each, giving 576 scored method–scene episodes. The archive retains 24 additional warm-ups. The warehouse task is keyed as `relay`. Read the arm names from `dynamic/README.md`. Its letter A labels one experimental arm and must not be confused with the raw-observation cut A.

| Warehouse method | Repair site | Calls across 48 scenes | Within one second |
| --- | --- | ---: | ---: |
| K, cached RPC | Edge | 387 | 29/48 |
| V, versioned AFS | Edge | 387 | 28/48 |
| M, cached RPC | Device | 144 | 47/48 |
| A, versioned AFS | Device | 144 | 47/48 |

Compare V with A or K with M to isolate placement. Moving repair to the device removes 243 calls across the 48 scenes. Compare A with M to hold the repair policy fixed. The paired median time difference, A minus M, is −6.6 ms with a 95% interval from −17.7 to 5.1 ms. The interval spans zero. On the moving-obstacle task, the corresponding estimate is +3.5 ms with a 95% interval from 1.6 to 5.3 ms. This is a reason to expose an ordinary RPC control. It prevents crediting state management for gains that can also come from repair placement.

The UE uses its current map to repair a path. Key selection in the warehouse still uses remote inference in the recorded runs. The fully local E option in the software is appropriate only if local decision quality and timing are sufficient. The dynamic tasks used a software UE and RFsimulator. The records do not establish over-the-air or physical-robot performance.

## Two-UE records

The manuscript table and figure use the same matched records. They do not provide independent replications. Use these commands from the outer directory and choose previously unused output folders.

~~~sh
python table_viii.py --out new-table
python rebuild_figure9.py evidence/AFS-Research-0.5.0.zip new-fig --csv-only
~~~

For a vector plot and a 350 dpi preview, omit `--csv-only` and use NumPy and Matplotlib as for Fig. 7. The archived inner `multiuser/figure.py` retains the prior block display. The outer `rebuild_figure9.py` is the source for this revision.

- **Table VIII.** Three rotated blocks per run. `n` counts offers per policy. Each cell at left counts answers that were correct and arrived within two seconds. The right side gives the median of the three window p95s. See [compact rows](two-ue/table-VIII.csv) and [all outcomes](two-ue/table-VIII-detail.csv). The latter retains deadline-only replies, correct answers irrespective of time, delivery, goodput, and paired counts of background protection and joint gain. The input group `protect` denotes Guard. The per-block records remain in the inner archive under `expected/multiuser/`.
- **Block matching.** Within each block, compare the dynamic policy with PF at the same load. At least 95% of probes must return within one second. Goodput must reach 95% of the paired PF value and p95 RTT must stay within 110% of its PF value. Joint gain adds a strict improvement in the timely correct count. These are evaluation limits. The online controller uses recent reports with a 100 ms threshold or delivery below 95%. In the warmed blocks, 110% of the whole-window PF p95 falls between 50 and 53 ms.
- **(a)** The background UE reports RTT by probe index. Group consecutive scheduled sends into disjoint 100 ms bins of 48 probes per block. Find the nearest-rank 95th percentile within each bin, then the median of the three block values. Burst markers use the nominal agent schedule. Different UEs have separate clocks, so the markers do not identify packet-level causes. [Binned source](two-ue/fig9-time.csv).
- **(b)** Within each Guard block, match the first protective request to the first policy tick selecting both weights of 0.35. Use controller timestamps for elapsed time. Verify that the 500 ms dwell condition prevents the first request from taking effect immediately and that the recorded command receives an acknowledgment and matching O-DU readback. The rolling p95 inputs are based on received probes whose sends are 100–850 ms old at the background UE. They differ from the retrospective full-window and binned statistics. The recorded lag excludes later command transmission and scheduler processing. [Paired events](two-ue/fig9-guard.csv).
- **(c)** All probes returned in the warmed trials. Pool the three windows per policy and compute the empirical fraction with RTT strictly above each threshold. The curve is descriptive because probes within a window share traffic and scheduling conditions. [Tail counts](two-ue/fig9-background.csv).

The original data, simulator parameters and model outputs retain their stored precision. Text formatting does not change any deadline or protection decision. For Table IV the upper and lower panels report KiB. Divide the byte column in `expected/table-IV.csv` by 1,024 before rounding the lower panel.

## Recreate Figs. 5, 7 and 9

The revised plots use the original measurements and simulation summaries. Choose a new destination for each command. They use NumPy 2.2.6, Matplotlib 3.10.9 and Times New Roman for the manuscript appearance. These plotting dependencies are optional for the standard review.

~~~sh
python rebuild_figure5.py evidence/AFS-Research-0.5.0.zip figure5-output
python rebuild_figure7.py evidence/AFS-Research-0.5.0.zip figure7-output
python rebuild_figure9.py evidence/AFS-Research-0.5.0.zip figure9-output
~~~

* **Fig. 5.** The [plot](rebuild_figure5.py) uses `data/reference/fig5.json` and `fig5-regions.json`. The callout in (a) averages final uplink shares over 180–260 agents. The transition range spans 100–179 agents. In (c) and (d), the central tick shows the mean and the caps give the 95% interval. Panel (d) includes the offer count for each closed-loop policy.
* **Fig. 7.** The [plot](rebuild_figure7.py) separates repeated observations above the divider in (b) from single checks below it. The height in (c) is the mean time, partitioned into inference including reload and other work. The diamond denotes the longest workflow under that configuration. Background RTT applies to received packets. Goodput in (d) uses the measured delivery.
* **Fig. 9.** The [plot](rebuild_figure9.py) uses the same warmed records as Table VIII. In (b) the vertical coordinates are rolling p95 delays. The wait beside each line is the elapsed time on the controller clock. In (c) the legend gives the share above 100 ms. The full distribution retains observations on either side of the threshold.

The generated files `fig4_r1_gate_control.pdf`, `fig6_testbed_results.pdf` and `fig9_dual.pdf` keep their source names for compatibility. The original archive retains earlier drawing code. The outer scripts reproduce the current manuscript.

## If a check fails

- A digest mismatch identifies an altered or missing file. Use a fresh extraction for verification. For development run `run.py` on a separate copy.
- If `--out` already exists, choose a new filename. Printed results are available without saving a receipt.
- If an optional dependency or localhost access is unavailable, run the default check and identify the omitted extended step when reporting results.
- Report the kit version, platform, command, failing file or method, and expected and observed values. Do not attach prompts containing private data.

Exact PDF byte-digest parity for `rebuild_figure5.py`, `rebuild_figure7.py` and `rebuild_figure9.py` uses Windows `Times New Roman` font metrics, whereas CSV data reconstruction (`--csv-only` and `python review.py`) is platform-independent.
