# From an experiment to a comparison

Run the following from the repository root after installing [the pinned dependencies](../requirements-review.txt) in a fresh environment. The AFS software examples use only the Python standard library and can run independently.

~~~sh
python afs_path_validation/generate_afs_path_result.py
python review/rebuild_vllm.py
~~~

Both commands write to new directories under `generated/`. To repeat either command use `--out PATH` with another new directory. The original measurements and reference tables stay in place.

## What changes on the uplink?

The [path generator](../afs_path_validation/generate_afs_path_result.py) uses the same initial context and increments for both policies. Full replay resends history on every call. AFS-C sends the initial context once and the updates thereafter. At depth eight, the ratio of the two mean payloads gives a 94.5% reduction. Small requests may show the opposite ordering once the session metadata is counted. Run `python software/examples/history_sweep.py` to see this with encoded requests and an ordinary cached RPC.

The manifest records the active generator and its outputs. A reference to the earlier design script is kept for provenance. That external script is unnecessary for the calculation.

## What changes at the model server?

[The wrapper](rebuild_vllm.py) reads the [archived inference inputs](../vllm_4gpu_20261001/exp/r260401/results/) in temporary storage and calls the original [summarizer](../vllm_4gpu_20261001/exp/r260401/summarize.py). It compares the generated values with the existing exports, normalizing path separators and allowing a numerical tolerance of 1e-8. The raw requests are never sent to a model.

In `generated/vllm/depth_contrasts.csv`, select `tau0=900`, `depth=8`, `treatment=pinned` and `metric=wall`. Pair `conc=1` and `conc=4` within each configuration. Multiply `saving_mean` by 100 for the mean percentage reduction relative to forced replay. Configuration IDs below use forward slashes. Windows exports may use backslashes. The comparison treats both spellings alike.

~~~text
qwen3_4b/auto_main
qwen3_8b/auto_main
qwen3_14b_awq/auto_main
qwen3_32b_awq/auto_main
qwen25_72b_awq/auto_tp4
~~~

For the 72B configuration, retaining the prefix reduces mean wall time by 20.78% with one stream and 49.01% with four. This comparison depends on the prefix remaining resident. Reusing a text history alone does not imply a GPU cache hit.

## What is outside this archive?

The software under [software/](../software/README.md) is a portable reference for testing placement and message semantics. The profiles supplied with it use illustrative compute and link inputs. The two-user and interactive-task records and their independent replay scripts accompany the manuscript separately. They describe experiments on a software radio channel. A fresh deployment is needed to measure latency on a different system.
