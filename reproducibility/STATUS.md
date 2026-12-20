# Version and scope

This directory contains the manuscript reproducibility suite alongside the Apache-2.0 placement API and offline Python package builder. The reference placement tool and planner were assembled after the measurements. Use the archived study code when attributing a paper result.

| Component | Version | Role |
| --- | --- | --- |
| Review bundle | 0.6.0 | Paired deadlines, server timing, extraction errors and the revised Figs. 5, 7 and 9 |
| `afs-split` | 0.1.0rc1 | New five-placement API, policy filter, two-process driver and trace comparison |
| `afs-edge` | 0.4.0 | Earlier task delegation and batching interface |
| `afsc-reference` | 0.1.0 | Earlier versioned session coordinator |
| `AFS-Research-0.5.0.zip` | 0.5.0 | Unchanged research supplement, including six-method study and component records |
| [Public AFS software](../software) | `a828e7e9ae31a765d945395c992ed7566923de7d` | Python implementation, examples and builder, covered by [Apache-2.0](LICENSE) |
| [Experiment archive](https://github.com/Tongji708A/profiling-ai-massive-multi-agent-systems-in-6g-oran) | `099e4915e2709829a4b3abdfa34ce4695ef978f7` | Earlier experiments and Table III contrast file |

The target runtime is Python 3.10+. Local acceptance was performed on Windows with CPython 3.10.11. This candidate has no cross-platform certification. The software entry point and default evidence checks use the standard library. The optional historical acceptance path also uses pip and jsonschema. The bundle includes all three wheels and the readable source for each. The [local builder](build_wheels.py) produces the installable packages from the exact public source under [this revision](../software). The original experiment archive is retained byte for byte.

The package contains no model weights. Versioned session state and placement can be tested independently of GPU caching. Recorded controller checks have a limited experimental scope. The kit supplies no production deployment, official catalog listing or interoperability certification. No installation or testing command contacts the experiment facility.

## Reuse and citation

For review, identify the exact package version, the relevant experiment, the command and the archive digest. Record any changes to model, trace, traffic accounting and placement policy. No DOI has been assigned to this candidate.

The [public repository](https://github.com/Tongji708A/profiling-ai-massive-multi-agent-systems-in-6g-oran) licenses the original code in its `software/` directory under Apache-2.0. Copies of that code here include the runtime, its examples, tests and builder. The license file is included in each wheel. The Apache-2.0 grant covers original source code in `software/`. All verification scripts and archived experimental records in `reproducibility/` are provided with permission for academic reproduction and peer-review evaluation.
