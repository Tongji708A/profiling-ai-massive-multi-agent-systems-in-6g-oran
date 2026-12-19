# AFS software | Split an agent between device and edge

A field device collects readings. Its next action depends on earlier readings, so each turn must recover the right history. Which work belongs on the device? Which state can the server keep? This reference lets you move the same four functions, then compare the actions, calls and transmitted bytes.

Use Python 3.10+ with assertions enabled. All commands below run inside `software/`. They use local Python processes and the standard library. No network, package install or model download is required.

~~~sh
python check.py
python run.py demo
python run.py replay --adapter examples/custom.py --trace examples/workorder.json
~~~

Follow the decision, then inspect the messages. The demo should give `normal, sample_again, inspect, normal` at all five placements. The client uses the second result to select the third reading. The replay uses a fixed work order with expected actions, so a change in task behavior is visible before you compare bytes or calls. See [the placement guide](PLACEMENT.md) for the protocol, counts and limitations.

| To answer this question | Run or read |
| --- | --- |
| What changes on the wire? | `python examples/history_sweep.py` |
| Can an ordinary compound RPC do as well? | `python examples/matched_rpc.py` |
| Where should a new session run? | `python run.py plan profiles/edge.json` |
| Can a small local model run without the edge? | `python run.py demo --profile profiles/offline.json` |
| Where do I connect a new task? | Copy [examples/custom.py](examples/custom.py) and [examples/workorder.json](examples/workorder.json). Pass the copies to `replay`. |
| How do I add a real transport? | [Session and EdgeService](src/afs_split/engine.py). Supply a request/reply callable. |
| Can the edge resolve a known dependency graph? | [Batch example](examples/batch.py) and [runner](src/afs_edge/runtime.py). |

## Use the interface in another project

From `software/`, build the Python packages from the source in this checkout. Use a fresh output directory. In a new virtual environment with pip, install them without contacting a package index.

~~~sh
python build_wheels.py ../generated/wheels
python -m pip install --no-index --find-links ../generated/wheels afs-split==0.1.0rc1
python -m afs_split demo --cut C
~~~

Use `from afs_split import Session, Operators, EdgeService` in your application. The [live loop example](PLACEMENT.md#control-a-live-loop) shows how to supply a new observation after each decision. The optional planner uses supplied costs. The sample profiles illustrate how a memory limit, a deadline or loss of connectivity can change the placement.

The reference uses local workers. It makes no measurement of a wireless link or GPU service time. The original code under this directory is licensed under [Apache-2.0](LICENSE). This license does not extend to the experiment archive.
