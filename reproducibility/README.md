# Agent Functional Splits

**Reproducibility suite 0.6.0** · [Use your own task](PLACEMENT.md) · [Trace the paper results](REPRODUCE.md) · [Scope and provenance](STATUS.md) · [Chinese quickstart](QUICKSTART.zh-CN.md)

An agent may need a new observation before it can decide what to do next. Repeatedly sending the full context can be expensive, but keeping state at the edge also costs messages. This kit lets you hold the task fixed, move work between a device and an edge worker, and check whether the actions change.

The [AFS reference implementation](../software) is licensed under Apache-2.0. This directory adds the recorded experimental summaries, paired deadline audits and figure reconstruction scripts. All verification scripts and archived experimental records in this directory are provided publicly for academic evaluation and reproducibility verification.

## Start with one command

Enter this `reproducibility/` directory and run the following with Python 3.10 or later. Use an unmodified copy. No package installation, model weights, laboratory access or internet connection is needed for the default check.

~~~sh
python review.py --out receipt.json
~~~

The check first compares the actions and traffic at each placement. It then uses the recorded runs to explain which requests met their deadline, where background delay exceeded its limit and whether the same route repair policy benefited both AFS-C and cached RPC. Save a receipt to inspect the individual comparisons and source digests. Use a new filename each time or omit `--out`. For a short software-only check run `python review.py --quick`.

## Why did more correct answers arrive on time?

In Table IV the admission rule is fixed, but shorter uploads can change which tasks get in. The [paired results](deadlines/table-IV-gains.csv) separate two effects. With Qwen3-1.7B, 23 previously late correct answers reached the deadline and three more came from newly admitted work. The corresponding counts for Qwen3-4B are 27 and two. Final text was identical on the 49 workflows per model admitted under both formats.

~~~sh
python deadline_evidence.py --out new-deadlines
~~~

Open [the individual pairs](deadlines/table-IV-pairs.csv) to inspect a task. The same command separates [server time in Fig. 7](deadlines/fig7-time.csv) and [late answers from extraction errors in Tables VIII and X](deadlines/table-VIII-X-errors.csv). It reads the archived inputs and outputs offline. The destination must be new.

## Inspect Table VIII and Fig. 9

The [three-row comparison](two-ue/table-VIII.csv) and [per-policy details](two-ue/table-VIII-detail.csv) come from the same stored trials. The [figure source](rebuild_figure9.py) reuses their warmed windows to relate the delay profile to controller decisions and the share of late background replies. See [the measurement definitions](REPRODUCE.md#two-ue-records) before comparing time scales.

## Recreate the revised plots

The outer kit contains [Fig. 5](rebuild_figure5.py), [Fig. 7](rebuild_figure7.py) and [Fig. 9](rebuild_figure9.py) plotting scripts. They use the original data in `evidence/`. The [reproduction notes](REPRODUCE.md#recreate-figs-5-7-and-9) give the commands and explain which quantities the annotations represent.

## See the decisions

~~~sh
python run.py demo
python run.py plan profiles/edge.json
python run.py replay --adapter examples/custom.py --trace examples/workorder.json
~~~

The first command runs one agent five ways. For A–D the device and worker use separate Python processes joined by local pipes. E makes every decision on the device. All five should produce `normal → sample_again → inspect → normal`. The second command explains why the example assumptions select C. The third executes your adapter against a fixed trace using five placements and a cached RPC. Edit copies of [the four callbacks](examples/custom.py) and [the input trace](examples/workorder.json) to try another task.

| Question | Entry |
| --- | --- |
| Where is each function executed? | [Placement guide](PLACEMENT.md) and [runtime](src/afs_split/engine.py) |
| Can a deadline or memory limit rule out a placement? | [Planner](src/afs_split/planner.py) and [four input profiles](profiles/) |
| Is retaining history always cheaper? | `python examples/history_sweep.py` measures application bytes. |
| Does delegation beat an ordinary compound RPC? | `python examples/matched_rpc.py` checks a live dependency. Both need one request. |
| Can the device stop calling the edge after a route changes? | [Table XI and its matched control](REPRODUCE.md) |
| What is actually distributed here? | [Component versions and limitations](STATUS.md) |

## Install the interface in another project

This is optional. In a new virtual environment with pip, run the following from this folder. The three pure-Python wheels are included.

~~~sh
python -m pip install --no-index --find-links dist afs-split==0.1.0rc1
python -m afs_split demo --cut C
~~~

The installed CLI is also available as `afs-split`. To rebuild all three packages with the standard library, run `python build_wheels.py fresh-wheel` with a new directory name. Compare it with the corresponding hashes in [SHA256SUMS.txt](SHA256SUMS.txt). See [the programming example](PLACEMENT.md) for an application-controlled loop and a transport callback.

## Interpret the results

The portable tasks measure calls and message bodies. The profile examples use illustrative compute, memory and network settings. The evidence scripts reconstruct outcomes from archived records. Measuring GPU or wireless latency anew requires a testbed. Compare the same repair policy before attributing a speedup to a protocol. In the recorded warehouse task, local repair reduced calls for both versioned AFS and cached RPC. Both achieved 47 of 48 one-second completions under the matched policy.
