# AgentBridge roadmap

The current release tracks metadata changes, exports snapshots to CSV, and supports compact responses that can be measured in Codex. Progress and known limits are documented in the [benchmarks](BENCHMARKS.md).

| Priority | Next task | Done when |
| --- | --- | --- |
| 1 | Ship an English desktop interface | Installation through first snapshot and CSV export works in English on a clean Windows 11 profile. French remains selectable. |
| 2 | Record a short demo and gather early feedback | A real Windows recording shows installation, a first snapshot, and changes in a second Codex chat. Reproducible feedback is tracked in GitHub Issues. |
| 3 | Automate Windows validation and builds | CI runs the test suite, verifies the Windows bundle, and produces a Setup, a Claude MCPB, and checksums from a release tag. |
| 4 | Verify more MCP client workflows | Publish a compatibility matrix covering installation, folder approval, and snapshot resumption for each tested client. Measure model tokens only where comparable counters are available. |
| 5 | Evaluate trusted Windows signing and discovery | Identify an eligible publisher and a signing route. Verify Authenticode and publisher display before distributing a signed build. Review eligibility for Windows package catalogs. |

The first engineering task is the English desktop interface. Start with the screens a new user needs to connect a client and export their first snapshot.
