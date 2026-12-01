# AgentBridge roadmap

The current release tracks metadata changes, exports snapshots to CSV, and supports compact responses that can be measured in Codex. Progress and known limits are documented in the [benchmarks](BENCHMARKS.md).

| Priority | Next task | Done when |
| --- | --- | --- |
| 1 | Publish the bilingual 1.1 desktop release | The local Windows 11 checks cover standard Setup, Codex, the first snapshot and CSV export, and switching to French. Publish the release artifacts and checksums. |
| 2 | Record a short demo and gather early feedback | A real Windows recording shows installation, a first snapshot, and changes in a second Codex chat. Reproducible feedback is tracked in GitHub Issues. |
| 3 | Automate Windows validation and builds | CI runs the test suite, verifies the Windows bundle, and produces a Setup, a Claude MCPB, and checksums from a release tag. |
| 4 | Verify more MCP client workflows | Publish a compatibility matrix covering installation, folder approval, and snapshot resumption for each tested client. Measure model tokens only where comparable counters are available. |
| 5 | Evaluate trusted Windows signing and discovery | Identify an eligible publisher and a signing route. Verify Authenticode and publisher display before distributing a signed build. Review eligibility for Windows package catalogs. |

The 1.1.0 Windows build has passed local verification. See [the contributor status](AGENTS.md#110-release-preparation) for the tested scenarios.
