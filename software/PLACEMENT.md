# Where the work runs

Consider a device checking whether two successive readings exceed a threshold. The first high reading requests another sample. The next reading can only be chosen after that reply. A client can either reconstruct context from its own record or let a server retain that record. This example shows how to test both choices with the same decision rule.

## Five placements

The UE is the device that observes the environment and applies each action. The edge is a separate worker for placements A through D in the CLI. In every case the device starts with one new observation.

| Cut | Device after sensing | Application request | Edge | Four-turn demo, calls / request bytes |
| --- | --- | --- | --- | ---: |
| A | No further work | Prefix and raw history | Perceive, tokenize, assemble, infer | 4 / 11,102 |
| B | Perceive | Prefix and feature history | Tokenize, assemble, infer | 4 / 632 |
| C | Perceive, tokenize | Open once, send one new token string per update, close | Retain state, validate predecessors, assemble, infer | 6 / 883 |
| D | Perceive, tokenize, assemble | Complete prompt | Infer | 4 / 248 |
| E | All four operators | None | Idle | 0 / 0 |

These counts come from `python run.py demo` using the supplied encoder. The output lists the actual operations and reply bytes as well. They count compact UTF-8 JSON bodies, including lifecycle messages and graph metadata. Pipe delimiters, headers, retries and radio overhead are outside the count. A and B replay history in this implementation because the edge forgets each request. Other implementations could also add caching there.

For C the device callback produces a string representing the update. It can encode token IDs, text or an application-specific symbol. Some archived adapters send text and run the model tokenizer on the worker. This package places application functions. It does not partition neural layers, migrate a live session or create a GPU KV cache.

## Try another application

Make copies of [the adapter](examples/custom.py) and [the trace](examples/workorder.json) before editing. An adapter is trusted Python code. Export `make_operators()` returning four functions. Keep imports light and load a large model lazily at the site where inference runs. Diagnostics from workers go to stderr because stdout carries replies.

| Callback | Contract |
| --- | --- |
| `perceive(raw)` | Return a feature string for one observation. |
| `tokenize(feature)` | Return one string containing the new input. |
| `assemble(prefix, history)` | Combine a fixed prefix and a chronological tuple of the input strings, including the latest one. |
| `infer(prompt)` | Return the decision as a string. In an LLM adapter this function can run a local backend. |

Use deterministic functions free of external side effects. A and B can recompute earlier steps. If a new observation depends on a previous answer, record that observation after the action or use the live API below. The reference adapter does not silently insert earlier model outputs into later prompts.

~~~sh
python run.py replay --adapter examples/custom.py --trace examples/workorder.json
python run.py replay --adapter examples/custom.py --trace examples/workorder.json --cut cached-rpc
python run.py replay --adapter examples/custom.py --trace examples/workorder.json --cut E --timing
~~~

A trace contains a string `prefix`, 1–256 strings in `observations` and, optionally, an equally long `expected` array of strings. A mismatch stops the command and identifies the method and turn. Without an answer key, the first method supplies the reference. A single run without a key cannot establish correctness. Using `--timing` adds one local elapsed time per session, from open through close after the adapter loads. It includes pipe I/O and any lazy initialization. Do not extrapolate from one local timing to deployed latency. For a controlled comparison fix model, quality, data, order policy, warm-up and session boundaries. Measure repeated paired sessions and report failures as well as successes.

## Control a live loop

The following code works with an installed wheel or with `src` on Python's module path. It runs both roles in one interpreter so that a debugger can step into the service.

~~~python
from afs_split import EdgeService, Operators, Session

def decide(context):
    return "inspect" if context.endswith("high,high") else "monitor"

ops = Operators(str.strip, str.lower, lambda prefix, xs: prefix + ",".join(xs), decide)
edge = EdgeService(ops)
with Session("C", ops, edge.exchange, "asset-7", "pump ", max_turns=3) as session:
    for reading in ("steady", "HIGH", "high"):
        print(session.observe(reading))
print(session.traffic.exchanges)  # 5, including open and close
~~~

To separate the processes, initialize `EdgeService` once on the worker. Pass it the request bytes and return the bytes from `edge.exchange(request)`. Supply your request/reply callable to `Session` in place of `edge.exchange`. For E use `None`. See [the pipe transport](src/afs_split/sample.py) and [the general replay driver](src/afs_split/replay.py) for working examples. Use a distinct workflow ID for each active C session. The default TTL is 30 seconds and the default edge host accounting budget is 8 MiB. A missing parent, wrong version, expired session or rejected allocation must be handled by the application. Avoid repeating an irreversible action after an uncertain reply.

C commits the instruction and its output, hence the first two completed versions are 3 and 5. Each step refers to the previous version. The service retains all committed deltas and outputs until close or cleanup. Use `with` to release state on ordinary exit and exceptions. A dead client needs service-level expiry cleanup. The worker is serial and designed for trusted experiments. Remote deployment requires a transport with its own isolation, authentication, timeouts and recovery.

Use [the batch example](examples/batch.py) when dependencies and input instructions are known in advance. The lower-level `afsc.Client` supports fork/join graphs. A straight-line `Session` lets the caller decide after each answer when future inputs are unknown.

## Choose a placement before opening a session

~~~sh
python run.py plan profiles/edge.json
python run.py demo --profile profiles/compact.json
python run.py demo --profile profiles/offline.json
python run.py plan profiles/infeasible.json
~~~

The example selections are C, D and E respectively. The final command intentionally returns code 2 with `selected: null` and the exclusion reasons. Planning is opt-in. A manual cut bypasses these limits. To apply a profile to another application use `replay --adapter FILE --trace FILE --profile FILE` after calibrating the profile on that task.

For a fixed quality target and workload, supply one whole-session profile per admissible cut. Use device compute time in `local_ms`, worker compute plus queue time in `edge_ms`, peak device memory in `device_mib`, and the observed counts `exchanges`, `up_bytes` and `down_bytes`. Use the request and reply totals printed by the replay driver. For local E, set the four worker and traffic quantities to zero. Do not double-count network time in compute times.

~~~text
estimate_ms = local_ms + edge_ms + exchanges * rtt_ms
            + 8 * up_bytes   / (1000 * uplink_mbps)
            + 8 * down_bytes / (1000 * downlink_mbps)
~~~

Rates use decimal Mbit/s. All constraints are on a whole session. `allowed` restricts execution sites, `edge_available` controls reachability, and device memory and an optional deadline reject infeasible options. The lowest feasible estimate wins, with alphabetical tie-breaking. Use `rank` for the breakdown and `choose` for the selected cut or `None`. See [the implementation](src/afs_split/planner.py). The sample JSON combines observed demo counts with invented compute, link and memory values to exercise these cases. The additive estimate assumes serial exchanges without overlap. Its scope is session planning. The experiments use a separate controller for the GPU queue. The estimate cannot bound tail latency.

## What an RPC comparison can establish

[History sweep](examples/history_sweep.py) holds the answers fixed and counts request bytes for three alternative executions. The cached endpoint keeps a prefix, checks turn order and stores prior inputs. It omits the AFS dependency graph and parent-version fields.

| Prefix bytes | Turns | D, assembled each time | C, versioned | Cached RPC |
| ---: | ---: | ---: | ---: | ---: |
| 16 | 4 | 268 | 893 | 180 |
| 16 | 32 | 3,040 | 6,241 | 1,070 |
| 4,096 | 4 | 16,588 | 4,973 | 4,260 |
| 4,096 | 32 | 133,600 | 10,321 | 5,150 |

For the long prefix, retaining history avoids repeated transmission. An ordinary cached RPC also obtains this benefit and uses fewer bytes in these cases. For the short prefix, versioning costs more than reconstructing the full prompt. The [inventory example](examples/matched_rpc.py) makes the same point about round trips. Stepwise execution uses four requests. Both delegated execution and a compound RPC need one. This is evidence about which work crosses the boundary. To test a task-level advantage, match the decision location and the amount of retained state.
