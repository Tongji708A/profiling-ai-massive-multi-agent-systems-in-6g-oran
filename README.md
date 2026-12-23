# Agent Functional Splits (AFS)

[![AFS Software CI](https://github.com/Tongji708A/profiling-ai-massive-multi-agent-systems-in-6g-oran/actions/workflows/afs_ci.yml/badge.svg?branch=main)](https://github.com/Tongji708A/profiling-ai-massive-multi-agent-systems-in-6g-oran/actions/workflows/afs_ci.yml)
[![Software License](https://img.shields.io/badge/Software%20License-Apache--2.0-blue.svg)](software/LICENSE)

An edge agent can ask a server to repeat a decision or act on a decision it already has. AFS lets you choose where the device hands a task to the edge and where its history lives. With the same input and decision rule, you can see how that choice changes the number of remote calls and the amount of data they carry.

This repository accompanies *Profiling AI Massive Multi-Agent Systems in 6G O-RAN: Agent Functional Splits*. Start with the [runnable Python interface](software/README.md). The [experiment archive](#reproduce-the-payload-and-gpu-comparisons) provides the original inputs for the payload model and GPU comparisons.

## Try a split

From the repository root, use Python 3.10+ and a local terminal. No installation is needed.

~~~sh
python software/check.py
python software/run.py demo
python software/run.py replay --adapter software/examples/custom.py --trace software/examples/workorder.json
~~~

A high sensor reading prompts a second sample. If the second value is also high, the device orders an inspection. The demo runs this feedback loop from raw observation transfer (A) through fully local execution (E). The actions stay the same. Only the placement and messages change.

The replay command also runs an ordinary remote procedure call (RPC) service that keeps history. Compare the call counts and request and reply bytes in the JSON. With a long shared prefix both the cached RPC and AFS-C avoid repeated uploads. With short inputs AFS-C can cost more than sending the full prompt. See the [placement guide](software/PLACEMENT.md) for the crossover, an explanation of the version checks and instructions for using your own task.

## Reproduce the payload and GPU comparisons

From this repository's root, use Python 3.10+ with NumPy, SciPy and Matplotlib. The tested versions for these checks are in [requirements-review.txt](requirements-review.txt). In a fresh virtual environment, install them if necessary with `python -m pip install -r requirements-review.txt`. Use Python without optimization.

1. **Check uplink bytes.** Run `python afs_path_validation/generate_afs_path_result.py`. For a synthetic chain of eight calls, retaining history cuts mean uplink payload from 49.9 to 2.7 KiB because subsequent requests send only updates. The CSV, figure and manifest in `generated/payload/` describe application payload. Radio delay and protocol overhead are outside the model.
2. **Rebuild the GPU summaries.** Run `python review/rebuild_vllm.py`. The script pairs measurements with and without a resident prefix and writes the reconstructed summaries to `generated/vllm/`. The same 900-token prefix saves more wall time at four streams than at one in the reported eight-stage comparisons. The [reproduction guide](review/README.md) shows exactly which rows to select. This command reads stored measurements and requires no GPU.

Each check requires a fresh output folder. To run again, pass `--out PATH` with a new folder. Existing measured records are never a destination for either command.

The two comparisons answer different questions. Retaining text can save uplink bytes even if the model must process the prefix again. Reusing compatible GPU state can also save prefill time. The paired deadline audits, two-user scheduler records, delegation comparisons, interactive route-repair traces and figure reconstruction scripts are in [`reproducibility/`](reproducibility/README.md) (`python reproducibility/review.py`). The examples above use local processes and do not reproduce testbed latency.

## Reconstruct the paper tables and paired checks

From the repository root, run the offline reproducibility verifier with Python 3.10+ (standard library only):

~~~sh
python reproducibility/review.py
~~~

This command verifies source and archive SHA-256 digests, runs the five-split placement unit tests, reconstructs all 39 paired comparison CSVs across the CUDA, simulation, two-UE O-RAN scheduler, subgraph delegation and dynamic route-repair studies, and checks the numerical assertions in [`reproducibility/claims.py`](reproducibility/claims.py) and [`reproducibility/deadline_evidence.py`](reproducibility/deadline_evidence.py). See [`reproducibility/REPRODUCE.md`](reproducibility/REPRODUCE.md) for individual table and figure commands.

## Where to look

| Question | Entry | Interpretation |
| --- | --- | --- |
| What do we send after the first call? | [Path model](afs_path_validation/generate_afs_path_result.py) | Synthetic full history versus incremental payload. |
| What is the GPU cost? | [Reference summaries](vllm_4gpu_20261001/exp/r260401/results/summary/) · [aggregator](vllm_4gpu_20261001/exp/r260401/summarize.py) | Paired inference campaigns. Use the wrapper above to avoid writing over these summaries. |
| How does contention affect admission? | [Simulation](discrete_event_sim/oran_mmas_sim.py) · [branch studies](tier_b_simpy/) | AFS-C persistence is a modeled demand choice. |
| How are the wireless assumptions checked? | [MATLAB](matlab_nr_validation/) · [ns-3](ns3_ul_validation/) · [cross-backend notes](cross_backend_validation/) | These experiments use distinct link models and toolchains. |
| Is there a working radio control path? | [Closed-loop protocol card](tier_c_oran/closed_loop/CLOSED_LOOP_CARD.md) | Controller messages with an emulated compute service. The measurements have limited scope. |
| Which records come from other systems? | [Ollama](ollama_measure/) · [hardware-in-the-loop](testbed_hil/) · [anchors](analysis_anchors/) | Do not pool unlike configurations. |

Additional campaign folders are `vllm_4gpu_20261003/` and `vllm_brjd_20261003/`. Some site-specific notes capture the original acquisition environment. Use them to interpret the records. Integration directories containing only placeholders are not installable components.

## Citation and reuse

When reporting results, cite the software revision, experiment folder and command used. Original source code in [software/](software/) is available under the [Apache License, Version 2.0](software/LICENSE). This grant covers the code in that directory. Historical datasets, experiment logs, manuscript materials and third-party components retain their existing terms.
