# AgentBridge roadmap

The current release tracks metadata changes, exports snapshots to CSV, and supports compact responses that can be measured in Codex. Progress and known limits are documented in the [benchmarks](BENCHMARKS.md).

| Priority | Next task | Done when |
| --- | --- | --- |
| 1 | Publish the bilingual 1.1 desktop release | Complete. The public release includes the Windows installer, Claude extension, SHA-256 checksums, and corresponding third-party sources. |
| 2 | Gather early feedback | The Windows demo is recorded locally. Track reproducible release feedback in GitHub Issues. |
| 3 | Automate Windows validation and builds | Implemented on main. The push run passed and a manual Actions run produced verified Setup, Claude MCPB, checksums, and corresponding sources. The next release tag will exercise the hosted tag trigger. |
| 4 | Verify more MCP client workflows | Publish a compatibility matrix covering installation, folder approval, and snapshot resumption for each tested client. Measure model tokens only where comparable counters are available. |
| 5 | Evaluate trusted Windows signing and discovery | Identify an eligible publisher and a signing route. Verify Authenticode and publisher display before distributing a signed build. Review eligibility for Windows package catalogs. |

The [1.1.0 release](https://github.com/djubg/AgentBridge/releases/tag/v1.1.0) is public. See [the contributor status](AGENTS.md#110-release-preparation) for the tested scenarios.
