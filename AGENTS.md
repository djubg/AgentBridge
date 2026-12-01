# AgentBridge contributor instructions

## Work on the project

- Read the phase status below when you resume work. At the end of each phase, present a table in French with the checks and improvements, their status, and verified results. Name the first action for the next phase and update the tables in this file.
- Use AgentBridge for metadata checks that help maintain the project. Before citing a result publicly, record the scenario, number of trials, and measurement limits in [BENCHMARKS.md](BENCHMARKS.md).
- During development, take a snapshot of the affected subfolder before and after the change when metadata helps. Request counts for a summary, differences to identify files, and a full snapshot for an inventory. Verify code changes with Git diffs and relevant tests.
- See the [guide](docs/guide.md) for local testing, builds, and client setup. Follow the [roadmap](ROADMAP.md) for the next development phase.

## Project milestones through November 28, 2026

| Phase | Type | Task | Status | Verified result or criterion |
| --- | --- | --- | --- | --- |
| 1 · MVP | Validation | Windows application, MCP server, and Codex demo | Complete | 18 tests passed. A Codex chat found four CSV files and closed the task successfully. |
| 2 · Distribution | Validation | Standard installation on Windows 11 | Complete | Verified per-user Setup, launch from the Start menu, a Codex `status` call in a test profile, and removal of files, shortcut, and uninstall entry. |
| 2 · Integrations | Validation | Claude Desktop | Complete in 0.1.1 | The `.mcpb` extension was imported into Claude Desktop 6.28899.6 on Windows. Claude showed the server as active and available in the chat plugins. The installed server connected to the local database and exposed nine tools to the MCP SDK without a model prompt. The test extension was removed. |
| 2 · Integrations | Validation | Cursor CLI on Windows | Complete in 0.1.2 | The official CLI discovered ten tools after approval in a temporary profile. The check used neither an account nor a model turn. |
| 2 · Integrations | Validation | Cursor Desktop | Outside the active roadmap | The test machine lacked Cursor Desktop. The CLI validation remains documented. |
| 2 · Distribution | Compatibility | Windows 10 x64 | User-reported | Record versions and outcomes from user reports. Internal testing was excluded from the plan at the project owner's request. |
| 2 · Integrations | Improvement | Client diagnostics | Complete in 0.1.1 | The interface separated installation, configuration, and active MCP processes. The diagnostic button discovered nine tools for each of the three profiles. |
| 2 · Distribution | Validation | 0.1.1 package | Portable package verified | Verified the interface, extraction in portable mode, and an MCP audit of delivered files. The 0.1.0 distribution remained available. |
| 2 · Distribution | Validation | Claude 0.1.1 extension | Complete | Validated and audited `dist/0.1.1/AgentBridge-Claude.mcpb` through AgentBridge. The build script is `packaging/build_claude.py`. |
| 2 · Distribution | Validation | 0.1.2 package | Portable package verified | Rebuilt the Windows x64 application, Setup, and Claude extension under `dist/0.1.2`. AgentBridge exposed ten tools and audited four distribution files. |
| 3 · Measurement | Validation | Source inventory through Codex App Server | Complete | Nine source modules, five trials per variant, and matching metadata. Calls fell from 12 to 4, and median time fell from 110.97 to 41.39 ms. [Benchmarks](BENCHMARKS.md). |
| 3 · Measurement | Validation | Compare a maintenance task with a model turn | Complete | Two GPT-6.2-Sol sessions checked four 0.1.1 files with matching results. MCP calls fell from 4 to 1 and total tokens from 54,962 to 54,932. The single pair supplied no cost data. |
| 3 · Measurement | Improvement | Exportable reports | Complete in 0.1.2 | The desktop app exports task and benchmark CSVs, omitting file contents and personal paths. Workflow retries and client-reported retries are separate. |
| 4 · Workflows | Improvement | Reuse a validated workflow | Complete in 0.1.2 | `metadata_batch_v1` was tested on two datasets and can be enabled per profile. `run_workflow` retries failed entries individually while enforcing permissions. |
| 2 · Distribution | Validation | Windows package and Claude extension 0.1.3 | Complete | Verified the interface, server, portable Setup extraction, and MCPB. AgentBridge audited four release artifacts in Codex. |
| 2 · Integrations | Improvement | Approved working folders | Complete for Codex and tested with the MCP SDK | A temporary profile was created through the interface. Verified automatic access and rejection of an unapproved folder when the MCP launch `cwd` pointed to an approved folder. |
| 3 · Measurement | Validation | Compare search views with GPT-6.2-Sol | Complete | Two pairs with alternating order, the same 13 modules, and one call per trial. Text fell from 1,443 to 259 MCP bytes, and median total tokens from 30,901 to 30,358. [Benchmarks](BENCHMARKS.md#source-inventory-with-gpt-62-sol). |
| 4 · Workflows | Improvement | Automatically compare folder snapshots | Complete in 0.1.4 | Local snapshots persist across sessions. The server installed in Codex found one addition, one modification, and one removal, then returned the full snapshot. |
| 2 · Distribution | Improvement | Connect clients automatically during installation | Complete in 0.1.4 | Silent standard Setup was tested on three isolated profiles. It migrated the Codex portable entry, wrote the Claude and Cursor entries, and created zero permanent folder grants. Uninstall cleanup was verified. |
| 2 · Distribution | Validation | Windows package and Claude extension 0.1.4 | Complete | 61 tests passed. Verified standard and portable Setup, eleven tools through the SDK, and a four-artifact audit through the installed server in Codex. [Benchmarks](BENCHMARKS.md). |
| 2 · Integrations | Improvement | Session-folder diagnostics in Connections | Complete in 0.1.6 | Claude Desktop showed an active configuration, one running process, and no advertised roots capability. The count returned to zero after closing the client. 66 tests passed. |
| 3 · Measurement | Validation | Compare snapshot views in Codex | Complete in 0.1.6 | Two scenarios with 240 files and five pairs each. MCP text was 98.7% smaller for 3 changes and 75.9% smaller for 120. The check used App Server without a model turn. [Benchmarks](BENCHMARKS.md#differential-and-full-snapshots-in-codex). |
| 2 · Distribution | Validation | Standard Windows 11 x64 installation cycle | Complete | A 0.1.5 to 0.1.6 upgrade preserved settings, the folder grant, the task, and the snapshot. Uninstall kept the database and removed managed MCP entries. |
| 3 · Measurement | Validation | Tokens for differential snapshots in Codex | Complete | Four model turns on 72 files. MCP text fell from 7,312 to 320 bytes. The two total-token differences were −10 and +15,617. |
| 2 · Distribution | Improvement | Simplify the GitHub repository | Complete | The README linked to Setup 0.1.6, a prompt to try, and benchmark results. Usage and build details moved to the guide. |

## Token-reduction work in 0.1.3 and 0.1.4

The 0.1.1 release audit reduced MCP calls from four to one and total tokens by 30 in one pair. The 0.1.3 inventory and 0.1.6 snapshot experiments measured shorter responses across Codex turns. [Benchmark scenarios and results](BENCHMARKS.md).

| Version | Type | Task | Verification |
| --- | --- | --- | --- |
| 0.1.3 | Improvement | Add a paths-only view for MCP search | Verify that both views return the same files and paginate correctly. Compare response sizes. Keep the metadata view available for sizes and dates. |
| 0.1.3 | Addition | Reproduce the Codex comparison and export trial measurements | Run the same real task with metadata and paths-only responses in alternating order. Verify the results. Collect bytes, calls, duration, total tokens, and uncached input tokens when Codex exposes them. |
| 0.1.3 | Validation | Use the rebuilt version for AgentBridge maintenance in Codex | Inventory project sources and audit a release. Use the paths-only view when the task only needs file names. Record the method and any observed gains. |
| 0.1.4 | Addition | Compare two metadata snapshots | Verified addition, modification, removal, and full snapshot retrieval in Codex for a previously approved folder. |

### 0.1.3 verification on November 28, 2026

| Task | Status | Verified result |
| --- | --- | --- |
| `search_files(view="paths")` | Complete | Verified both views and pagination on the packaged server. The preflight read 13 modules across three pages per view. |
| Automatic working folders | Complete in Codex | Verified registration from the interface and Codex's per-turn folder metadata. App Server rejected the unapproved folder despite an approved MCP process `cwd`. |
| Claude and other MCP hosts | `roots/list` verified with the SDK | In the 0.1.3 Claude Desktop 6.28899.6 probe, three launches received zero initialization requests. Later Claude validation is recorded under versions 0.1.5 and 0.1.6 in [BENCHMARKS.md](BENCHMARKS.md). |
| Codex benchmark | Complete | Verified two pairs in alternating order through JSONL and SQLite. [Per-trial CSV](mesures/0.1.3-inventaire-tokens-codex.csv). |
| Distribution | 0.1.3 built and verified | Verified the interface, portable Setup extraction, MCPB, and four-artifact audit. Verified 0.1.3 registration in an isolated profile. |

55 source tests passed with the isolated live Codex test enabled. The existing Codex profile kept its MCP entry. Codex counters cover the entire model turn, and the 0.1.3 results apply to the source inventory tested.

### 0.1.4 release on November 28, 2026

| Task | Status | Verified result |
| --- | --- | --- |
| `compare_metadata` | Complete | The first call saves the baseline. Later calls return differences and can retrieve the full snapshot. Verified through the SDK and Codex. The unapproved folder had zero available roots. |
| Post-installation automation | Verified in Codex, with configurations written for Claude and Cursor | A standard Setup configured all three clients, migrated the portable entry in Codex, and created zero permanent grants. Uninstall restored the verified prior settings. |
| 0.1.4 distribution | Complete | Setup, portable bundle, and MCPB under `dist/0.1.4`. 61 tests, eleven tools, and a release audit in Codex. |

## 1.0.0 release on November 29, 2026

| Type | Task | Status | Verified result |
| --- | --- | --- | --- |
| Measurement | Resume the same folder across multiple Codex turns | Complete | Eight verified turns. Total tokens fell by 12.14% and 12.02% in the two paired scenarios. [Method and per-turn data](BENCHMARKS.md#two-consecutive-turns-in-codex). |
| Improvement | Reduce metadata response size | Complete | The counts view includes a continuation cursor for change details. With 120 changes and a counts-only request, the response dropped from 5,887 to 184 bytes and calls from 2 to 1. [Benchmark](BENCHMARKS.md#counts-only-without-a-model-turn). |
| Compatibility | Verify resumption and document MCP clients | Verified within the tested scope | Automatic resumption across two Codex chats. Claude and Cursor profile resumption verified with the SDK and manual authorization. The [guide](docs/guide.md#installation-and-connections) explains client coverage. |
| Addition | Export snapshots | Complete | Verified two dashboard CSVs. Full snapshots and changes can be exported, including from older snapshots. |
| Distribution | Decide on Windows code signing | Decision made | The 1.0.0 release provides an unsigned Setup and SHA-256 checksums. Trusted signing requires a verified code-signing certificate. |
| Release | Distribute 1.0.0 on GitHub | Verified | Verified the Windows 0.1.6 to 1.0.0 upgrade, portable extraction, Claude extension, and 69 tests. Setup, MCPB, and SHA-256 checksums are in the [1.0.0 release](https://github.com/djubg/AgentBridge/releases/tag/v1.0.0). |

### Measurements and development use on November 29, 2026

| Type | Task | Status | Verified result |
| --- | --- | --- | --- |
| Measurement | Compare counts and detailed changes on this repository | Complete | Eight Codex turns across two revision changes. MCP text fell from 1,759 to 361 bytes over two turns. Total tokens dropped by 0.71% and 0.49% per pair. Verified four continuations for change details. [Benchmark](BENCHMARKS.md#counts-and-differences-on-agentbridge-development). |
| Use | Maintain AgentBridge with AgentBridge | In use | A batch audited metadata for seven files. Version 1.0.0 identified the modification to `docs/guide.md` in the working tree. |

### Public launch on November 29, 2026

| Type | Task | Status | Verified result |
| --- | --- | --- | --- |
| Documentation | Make the repository accessible in English | Complete | English README, guide, benchmarks, release notes, and roadmap. The 1.0.0 desktop interface remains available in French. |
| Distribution | Document licensing and check public downloads | Complete | The project uses the MIT license. Verified the repository history and releases for accidental data exposure and attached the upstream sources for pystray and certifi. |
| Community | Make the repository easier to find and contribute to | Complete | Added GitHub topics, an issue form, contribution guidelines, and a security policy. |

## 1.1.0 release preparation

| Type | Task | Status | Verified result |
| --- | --- | --- | --- |
| Desktop | English interface and French preference | Verified locally | Fresh app profile opened in English. French was selected and appeared after restarting the app. Windows supplies the system-language controls in native dialogs. |
| Codex | Load the rebuilt and installed MCP server | Verified locally | Checked the executable paths and `--version` for the build, portable installation, and standard installation. In isolated App Server sessions each reported 1.1.0, exposed 11 tools, and returned metadata from the approved AgentBridge folder. |
| Workflow | Connect Codex, take the first snapshot, and export CSV | Verified locally | Connected from the English UI on Windows 11 using the portable installation and a fresh Codex profile. App Server recorded the five demo files without a model turn. The dashboard exported a full CSV with matching paths, sizes, and UTC timestamps. |
| Setup | Standard installation and removal on Windows 11 | Verified locally | The clean test profile connected Codex with zero permanent folder grants. Uninstall removed the test binaries, registry entry, and managed Codex connection. The test database was retained and existing client configuration hashes matched. |
| Development | Source snapshot, diff, and tests | Verified locally | `agentbridge/` before and after snapshots found three changed source files and one addition, plus generated Python caches. Source paths matched Git. 70 tests passed, including live Codex and first snapshot export. |

### 1.1.0 publication and demonstration

| Type | Task | Status | Verified result |
| --- | --- | --- | --- |
| Release | Publish 1.1.0 on GitHub | Complete | The public release points to the bilingual source tag. The seven uploaded assets matched their local SHA-256 digests. The public Setup download matched the verified package. [Release](https://github.com/djubg/AgentBridge/releases/tag/v1.1.0). |
| Distribution | Validate the Claude extension package | Complete in the SDK | The extracted 1.1.0 server exposed 11 tools with zero folder grants in a fresh test database. |
| Demo | Record a Windows snapshot across two Codex chats | Complete locally | `dist/1.1.0/AgentBridge-demo.mp4` shows the portable installation, the first snapshot of two files, and one added, modified, and removed file in a second Codex App Server chat. The recording ends on the installed dashboard. |

## Windows validation and package automation

| Type | Task | Status | Verified result |
| --- | --- | --- | --- |
| CI | Test and build on Windows | Verified | The workflow ran on a push to main. 69 tests passed and the opt-in live Codex test was skipped. All 70 tests passed locally with the live test enabled. The packaged MCP server exposed 11 tools after the portable Setup check. [Push run](https://github.com/djubg/AgentBridge/actions/runs/46678994173). |
| Distribution | Build Setup, Claude MCPB, and SHA-256 files | Verified through manual dispatch | Downloaded the seven files including corresponding sources and notices, and checked both binary digests. The downloaded Setup's 1.1.0 server exposed 11 tools in isolated Codex and read a file in the approved AgentBridge folder. The downloaded MCPB passed the SDK check. [Packaging run](https://github.com/djubg/AgentBridge/actions/runs/46679032978). |
| Release | Match release tag to package version | Verified locally | The packaging step accepted the matching version and rejected a mismatched tag before building. The first hosted tag run will occur when a new release is tagged. |

Next engineering action on the [roadmap](ROADMAP.md) is to verify additional MCP client workflows and expand the compatibility matrix.
