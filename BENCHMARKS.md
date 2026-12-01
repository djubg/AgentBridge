# AgentBridge benchmarks and validation

## Version 1.0.0 — Resuming folder work and Windows distribution

### Two consecutive turns in Codex

On November 29, 2026, four ephemeral conversations ran two turns each in Codex App Server 0.172.0 with the AgentBridge 0.1.6 binary. All used GPT-6.2-Sol with low reasoning effort and the standard service tier. Each conversation started from a baseline of 72 synthetic files and kept 72 files after each round of changes. The first turn asked for the counts after four changes, and the second after eight. The prompts differed only in the view argument. The two pairs ran in the orders `full`, `changes` and `changes`, `full`. The SDK updated the snapshot before each `full` turn.

All eight final responses contained the three expected counts. The Codex JSONL trace and SQLite log confirmed one successful call per turn. The full view used 7,312 bytes per turn. The differential view used 367 bytes on the first turn and 551 on the second. Across two turns, the MCP response text fell from **14,624 to 918 bytes** per conversation (93.7%). [Per-turn CSV](mesures/0.1.6-releves-multitour-codex.csv).

| Pair | Turn 1 total tokens, full → differential | Turn 2 total tokens, full → differential | Total tokens across both turns | Uncached input on turns 1 and 2 |
| --- | ---: | ---: | ---: | --- |
| 1 | 33,155 → 30,275 | 36,537 → 30,959 | 69,692 → 61,234 (−12.14%) | 18,088 → 1,796 and 340 → 673 |
| 2 | 33,147 → 30,289 | 36,505 → 30,991 | 69,652 → 61,280 (−12.02%) | 18,084 → 15,243 and 320 → 696 |

Total tokens include cached input and output for each turn. The sum therefore includes context carried into the next turn. Uncached input increased on the second turn in both pairs. These results cover four conversations in one controlled scenario. Chat length, quota consumption, and cost were outside the measurement.

```powershell
uv run --locked python packaging\benchmark_snapshot_turns.py --pairs 2 --csv mesures\reproduction-multitour-codex.csv
```

### Counts only without a model turn

The 1.0.0 Windows binary ran in Codex App Server against two 240-file synthetic scenarios, with five trials each. `view="counts"` updates the snapshot and returns counts for additions, modifications, and removals. The test used `changes_cursor` to retrieve the differences from that same snapshot, then read the full view. The benchmark checked all pages and paths against the folder and reconciled the byte counts with SQLite. [CSV for the 30 measured runs](mesures/1.0.0-vues-releves-codex.csv).

| Changes | Full snapshot | Differences | Counts only |
| --- | ---: | ---: | ---: |
| 3 | 3 calls, 24,376 bytes | 1 call, 321 bytes | 1 call, 181 bytes |
| 120 | 3 calls, 24,385 bytes | 2 calls, 5,887 bytes | 1 call, 184 bytes |

All three views returned identical, correct counts. The byte totals cover MCP response text only. The next section tests the counts view in a development scenario.

```powershell
uv run --locked python packaging\benchmark_snapshots_codex.py --counts --csv mesures\reproduction-vues-codex.csv
```

### Counts and differences on AgentBridge development

On November 29, 2026, the AgentBridge 1.0.0 binary compared three Git revisions of its own repository (`e8401c9`, `4d55e6e`, `16a8d3b`). Each revision was recreated in a temporary folder from Git paths, file sizes, and object IDs. The test files contain zero bytes as padding to match the Git sizes. The fixture sets modification times to distinguish changes between revisions. The first turn found 5 additions, 3 modifications, and 0 removals. The second found 3 additions, 15 modifications, and 0 removals. Both sets of counts match the Git diffs.

The benchmark used two pairs of conversations in Codex App Server 0.172.0, with two turns per conversation and GPT-6.2-Sol at low reasoning effort. The pairs ran in the orders `changes`, `counts` and `counts`, `changes`. Each turn asked the model for the same three counts. All eight results were correct. JSONL and SQLite confirmed one measured call per turn. [CSV for the eight turns](mesures/1.0.0-compteurs-developpement-codex.csv).

| Pair | Two-turn MCP text, differences → counts | Two-turn total tokens | Two-turn uncached input |
| --- | ---: | ---: | ---: |
| 1 | 1,759 → 361 bytes | 85,076 → 84,474 (−602, −0.71%) | 22,081 → 21,710 |
| 2 | 1,759 → 361 bytes | 84,822 → 84,403 (−419, −0.49%) | 42,908 → 21,918 |

MCP text fell by 79.5%. After each of the four `counts` turns, the SDK retrieved the paths without rescanning the folder or running a model turn. Counting two additional detail requests, a conversation used 2,120 bytes and four calls. Requesting differences directly returned the same paths in 1,759 bytes and two calls. Tokens are the totals reported for the whole turn. Cached and uncached input varied between pairs. The benchmark covers these two revision transitions. It provides no measurements of quota consumption, cost, or maximum chat length.

```powershell
uv run --locked python packaging\benchmark_snapshot_turns.py --development --pairs 2 --csv mesures\reproduction-compteurs-codex.csv
```

While developing this benchmark, the Codex AgentBridge connection checked metadata for seven target files in one batch call. The 1.0.0 binary also established a baseline in the repository’s actual `docs/` folder. After an edit to the guide, the next snapshot reported one modified file (179 bytes), and the cursor identified `guide.md` in one call (222 bytes). Both checks used a temporary grant and database.

### Resuming work by client

| Client | Validation and limits |
| --- | --- |
| Codex App Server 0.172.0 | Two chats in the same approved folder resumed the snapshot without an additional AgentBridge grant. A third chat in an unapproved folder received zero roots. This isolated 0.1.6 test ran without a model and was separate from the benchmark above. |
| Claude Desktop 6.28899.6, Chat mode | The native app launched the MCP server and advertised no session roots. In the SDK, the Claude profile with a manual grant established a baseline and completed two correct follow-up snapshots across three connections on 72 synthetic files. Each follow-up used one call per view, with 7,816 → 320 bytes. Comparable token counters are unverified in this mode. |
| Cursor | Cursor CLI 2026.11.22-e9042b2 discovered the 0.1.2 tools after approval. SDK tests with the 0.1.6 Cursor profile reproduced the parameters and response sizes from the Claude SDK test. The snapshot test used the SDK throughout. |

### CSV export and Windows package

| Check | Result |
| --- | --- |
| CSV export | The dashboard exported both views to separate CSV files using a temporary database. Tests also cover older snapshots, relative paths, filenames a spreadsheet might interpret as formulas, and preservation of the previous CSV if its snapshot is revoked during export. |
| Windows 11 x64 lifecycle, build 26300 | Two isolated cycles with the standard installer. The first upgraded 0.1.6 to 1.0.0 and preserved settings, a grant, a task, and a snapshot. The second installed 1.0.0 directly. The server detected one addition, one modification, and one removal and retrieved their details through the cursor. Both uninstalls removed the managed files, registrations, shortcut, and Windows entry and preserved the database and third-party entries. |
| Distribution | Portable extraction of the x64 installer exposed eleven tools and started with zero grants. The Claude extension contained 1,126 valid entries and its server matched by SHA-256. AgentBridge audited seven files, including binaries of 8,096,500 and 8,101,620 bytes, the Setup at 22,879,746 bytes, and the MCPB at 28,973,065 bytes. All 69 tests pass, including the isolated Codex test. |
| Signing | The Setup ships without an Authenticode signature. The local certificate stores had no trusted code signing certificate. The release publishes SHA-256 hashes for the Setup and MCPB so users can verify the downloads. Windows publisher verification requires a verified publisher identity from a trusted service. [Microsoft signing options](https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/code-signing-options). |

## Version 0.1.6 — Session folder diagnostics

| Check on Windows 11 x64 | Result on November 28, 2026 |
| --- | --- |
| AgentBridge Connections screen | The screen shows the configured MCP entry, active process count, most recently observed folder state per process, and manual grant count. |
| Claude Desktop 6.28899.6 | Claude Desktop launched the temporary 0.1.6 server when an empty chat opened. The packaged Windows UI showed a configured connection, one active process, and no advertised session folder capability. It returned to zero processes when Claude closed. The test used zero tool calls, zero manual grants, and no model turn. It restored the original Claude configuration byte for byte. |
| Session compatibility | All 66 tests pass, including isolated Codex App Server, the Claude SDK case, and coexistence with an older SQLite session. Diagnostics record a state per process and omit paths and chat IDs. |
| Distribution | Eleven tools verified after portable Setup extraction and MCPB extraction. The MCPB binary matched the Windows server by SHA-256. One `batch_metadata` call in Codex confirmed sizes for the UI, server, Setup, and MCPB of 8,092,993, 8,098,113, 22,878,734, and 28,973,071 bytes, respectively. |

The UI shows the latest observation for each process connected to the same local database. AgentBridge checks the current permission on every read call. The native test covers one Claude Desktop launch in Chat mode. The local startup check uses its own temporary database.

### Installation, upgrade, and uninstall

On November 28, 2026, one complete lifecycle ran on Windows 11 x64 (build 26300). The 0.1.5 and 0.1.6 standard installers ran silently under the same account and into the same temporary folder. The test clients were closed during installation. The installer used isolated profiles. The test checked the Windows uninstall entry before the first installation, between installations, and after removal.

| Step | Verified result |
| --- | --- |
| Install 0.1.5 | The 0.1.5 binary, Start menu shortcut, Windows entry, and Codex, Claude Desktop, and Cursor registrations were present. All three test profiles already contained third-party MCP entries. |
| Upgrade to 0.1.6 | The 0.1.6 binary, one Windows entry, and an additive SQLite migration. Settings, a manual grant, a closed task, the log, and a snapshot survived. All three MCP configuration files matched byte for byte across the upgrade. |
| Resume after upgrading | The installed binary read the three files from the 0.1.5 snapshot. The next scan detected exactly one addition, one modification, and one removal. |
| Uninstall 0.1.6 | The uninstall removed the binaries, shortcut, and Windows entry and ran connection cleanup once. It restored the test TOML byte for byte and preserved the third-party JSON entries. The database passed its integrity check, and the snapshot, history, settings, and an extra file in the installation directory were preserved. |

The benchmark compared the three clients’ usual configurations before and after the test. This lifecycle covers on-disk registration. Separate tests in this report cover runtime behavior in each client. The 0.1.6 Setup ships without an Authenticode signature.

### Differential and full snapshots in Codex

The test used Codex App Server 0.172.0 and the AgentBridge 0.1.6 Windows server. One temporary, authorized folder contained 240 synthetic files. The benchmark recreated a baseline before every trial and kept 240 files after applying the changes. The small scenario applied one addition, one modification, and one removal. The larger scenario applied 40 of each. Fixed filenames, sizes, and timestamps make the scenario reproducible.

Each scenario used five paired trials. `compare_metadata(view="changes")` updated the snapshot and returned the changes. `compare_metadata(view="full")` then read the same updated snapshot. Both views used a limit of 100 items per page. The benchmark checked every page, each change category, and the full snapshot against the folder. SQLite confirmed calls and bytes of MCP response text. [Trial CSV](mesures/0.1.6-releves-codex.csv).

| Changes across 240 files | Calls, full → differential | UTF-8 bytes, full → differential | Text reduction |
| --- | ---: | ---: | ---: |
| 3 | 3 → 1 | 24,376 → 321 | 98.7% |
| 120 | 3 → 2 | 24,385 → 5,887 | 75.9% |

All five pairs in each scenario produced identical figures. An independent repeat produced a byte-for-byte identical CSV. The measurements exclude baseline creation. The full view returns metadata for every file. The differential view returns paths and change categories. Byte counts cover UTF-8 response text and exclude the protocol envelope. The benchmark runs without model turns and measures only calls and bytes. Results depend on the number of changes and path lengths.

Run this command from the 0.1.6 source tree with its packaged binary.

```powershell
uv run --locked python packaging\benchmark_snapshots_codex.py --csv mesures\reproduction-releves-codex.csv
```

### Snapshot token usage in Codex

Two pairs of isolated turns ran in Codex CLI 0.172.0 with GPT-6.2-Sol at low reasoning effort. AgentBridge 0.1.6 read snapshots of an authorized folder with 72 synthetic files, one addition, one modification, and one removal. The view order was `full`, `changes`, then `changes`, `full`. Each turn asked for the same three change counts. Only the call’s view argument changed.

To reproduce the scenario, create a baseline per turn in a temporary database and disable the AgentBridge cache. Use the files `fichier-000.txt` through `fichier-071.txt`, all with the same modification time. Remove the first file, change the size of `fichier-001.txt`, and add `fichier-072.txt`. For every `full` trial, update the snapshot through the SDK before the turn. The `changes` call performs that update during the turn. Allow only `compare_metadata`, limit the page to 100, and ask for a JSON object with the three counts. All four responses were correct. JSONL and SQLite confirmed one successful call and the size of the MCP text per turn. The CSV includes input tokens, the cached portion, and elapsed time. [Four trials](mesures/0.1.6-releves-tokens-codex.csv).

| Pair | MCP text, `full` → `changes` | Total tokens, `full` → `changes` | Difference | Uncached input, `full` → `changes` |
| --- | ---: | ---: | ---: | ---: |
| 1 | 7,312 → 320 bytes | 45,902 → 45,892 | −10 | 15,559 → 15,554 |
| 2 | 7,312 → 320 bytes | 30,295 → 45,912 | +15,617 | 1,745 → 15,604 |

MCP response text fell by 95.6% in both pairs. Codex reports tokens for the entire turn. Total and uncached input tokens varied substantially in the second pair. These two pairs are insufficient to isolate that variation or establish token savings for the scenario. The test measured no cost, quota gain, or change in chat length. The measurements cover Codex alone.

## Version 0.1.5 — Claude Desktop profile and session folders

| Check on Windows 11 x64 | Result on November 28, 2026 |
| --- | --- |
| Claude Desktop 6.28899.6 profile | **Edit config** opens `%LOCALAPPDATA%\Claude-Data\claude_pzs8sxrjxfjjc\claude_desktop_config.json`. A probe in the older `Claude-3p` profile received zero requests. |
| Native initialization in Chat mode | A temporary local probe in the active profile received `initialize` with protocol `2025-11-25`, followed by `tools/list`. The client omitted the `roots` capability. One probe request to `roots/list` returned `-32601` (method not found). The test restored the original file byte for byte. |
| Configuration fix | The installer and diagnostics use the `Claude-Data` profile when the MSIX app has initialized it. Uninstall also checks for exact entries added by AgentBridge in older profiles. The legacy fallback remains available. |
| Installation and distribution | All 63 tests pass. A silent standard installation wrote to `Claude-Data` and preserved a separate older configuration byte for byte. Uninstall removed the new entry. Portable Setup exposes eleven tools. One `batch_metadata` call in Codex confirmed sizes for the UI, server, Setup, and MCPB of 8,089,482, 8,094,602, 22,873,057, and 28,974,635 bytes, respectively. |

The roots result covers one successful launch of Claude Desktop in Chat mode. The probe ran without a model request and exposed no personal folder. In this version of Claude, grant a folder for AgentBridge tools from the **Security** screen. Cowork, Claude Code, and the first launch of a new Claude profile were outside the test. [Claude local MCP server documentation](https://support.claude.com/en/articles/10949351-getting-started-with-local-mcp-servers-on-claude-desktop).

## Version 0.1.4 — Automatic setup and metadata snapshots

| Check on Windows 11 x64 | Result on November 28, 2026 |
| --- | --- |
| Automated suite | All 61 tests pass with Codex App Server 0.172.0 in an isolated profile. Tests cover comparison across processes, stable pagination, revocation, and configuration conflicts. |
| Standard Setup | A silent installation of the final package in a temporary profile registered all three detected clients without interaction with the UI. An existing Codex connection to portable 0.1.3 migrated to the installed server and retained its options. The installer populated the Claude and Cursor JSON entries. The AgentBridge database started with zero permanent grants. |
| Standard uninstall | The same trial removed the Windows uninstall entry, restored the temporary Codex TOML byte for byte, and removed the added JSON entries. Existing entries were preserved. The usual Codex TOML hash matched before and after the test. |
| Snapshots in Codex | The installed server recorded three files in an approved folder. The second snapshot found exactly one addition, one modification, and one removal. The full view contained the three files present. An unapproved folder received zero roots. |
| Release audit | One `batch_metadata` call to 0.1.4 in Codex confirmed four artifact sizes. The UI was 8,088,852 bytes, the server 8,093,972, the Setup 22,873,904, and the Claude extension 28,974,110. |
| Distribution | Portable Setup extraction also passed. The SDK found eleven tools, including `compare_metadata`, in the server extracted from the MCPB. Native Claude Desktop roots were still unverified at this stage. |

The comparison scenario created a baseline, compared after three changes, and read the full view. The three MCP calls returned 182, 405, and 589 bytes of text, respectively. This test covers one three-file scenario through App Server without a model turn. Snapshots compare sizes and modification times. A change that preserves both can go undetected. Files can change while a directory tree is being scanned.

The installer writes Claude and Cursor entries to the user configuration. These tests cover writing and removing those entries, plus the tool catalog via the MCP SDK. Approval and tool availability depend on each client’s settings. [Claude Desktop configuration](https://py.sdk.modelcontextprotocol.io/get-started/real-host/) · [Cursor tool approval](https://cursor.com/docs/mcp#tool-approval).

## Version 0.1.3 — Approved folders and Codex inventory

| Check on Windows 11 x64 | Result on November 28, 2026 |
| --- | --- |
| Automated suite | All 55 tests pass, including Codex App Server 0.172.0 in an isolated profile. The SDK also verifies that a call without a session folder receives zero roots. |
| UI and registration | The packaged 0.1.3 UI exposes an explicit permission to read metadata. Registering from **Connections** wrote the compiled server and isolated profile marker to the TOML. The usual Codex TOML hash matched before and after the tests. |
| Automatic access in Codex | The binary registered from the UI detected the session’s approved folder. A second session in an unapproved folder received zero roots even though the MCP server’s `cwd` pointed to the approved folder. Both sessions ended with zero persistent grants. |
| Release audit in Codex | One `batch_metadata` call to the 0.1.3 binary in the approved folder confirmed four release file sizes. The UI was 8,075,489 bytes, the server 8,080,609, the Setup 22,862,233, and the Claude extension 28,961,001. The task closed successfully without a model turn. |
| Windows and Claude packages | Portable extraction passed with ten tools. The full MCPB archive was checked, covering 1,126 entries, a 0.1.3 manifest, and a server matching the Windows binary by SHA-256. The MCP SDK found ten tools in the extracted extension and confirmed zero initial roots. |
| Claude Desktop roots | The result on Claude Desktop 6.28899.6 was inconclusive. Across three launches of the local probe, including one through the MSIX package, zero `initialize` requests arrived. Temporary configuration entries were removed. The SDK verified `roots/list`. |

When a client advertises `roots/list`, AgentBridge checks the local session roots and the profile’s permission. The Codex fallback reads the turn’s folder from `codex/sandbox-state` and checks approval in the registered profile. Calls that omit the folder can use manual grants. [Session metadata in Codex 0.172.0](https://github.com/openai/codex/blob/rust-v0.172.0/codex-rs/core/src/mcp_tool_call.rs#L1028-L1085).

### Source inventory with GPT-6.2-Sol

The compiled 0.1.3 server inventoried the 13 Python modules in `agentbridge/` using `search_files`. The preflight ran without a model and compared three pages per view, with at most five results per page. Paths, order, totals, exclusions, and end of pagination matched. Response text across all three pages fell from 1,673 to 489 bytes (70.8%).

Four ephemeral Codex CLI 0.172.0 sessions ran two pairs in the orders `metadata`, `paths` and `paths`, `metadata`. Each session used GPT-6.2-Sol at low reasoning effort, a temporary database, AgentBridge caching disabled, and a single page of at most 100 results. JSONL and SQLite confirmed one successful `agentbridge.search_files` call per turn. All four final responses matched the sorted local inventory. [CSV for all four trials](mesures/0.1.3-inventaire-tokens-codex.csv).

| Measure | `metadata` view | `paths` view | Observed difference |
| --- | ---: | ---: | ---: |
| Verified inventories | 2 / 2 | 2 / 2 | 13 files per trial |
| MCP calls per inventory | 1 | 1 | 0 |
| MCP response text bytes per call | 1,443 | 259 | −82.1% |
| Median end-to-end duration | 8.824 s | 6.949 s | −1.875 s |
| Cached input tokens per trial | 14,976 | 14,976 | 0 |
| Median uncached input tokens | 15,776 | 15,259 | −517 (−3.3%) |
| Median input and output tokens | 30,901 | 30,358 | −543 (−1.8%) |

The two pairs used 531 and 555 fewer total tokens, respectively. The bytes measure UTF-8 text from AgentBridge. Token counts cover the full turn, including client instructions and the model response. Durations include CLI startup and the model. These two pairs cover one inventory scenario. The account provided no cost data for these turns.

Run this command from the 0.1.3 source tree with its packaged binary.

```powershell
uv run --locked python packaging\benchmark_codex.py --scope agentbridge --pattern '*.py' --pairs 2 --csv dist\0.1.3\banc-codex.csv
```

## Version 0.1.2 — CSV exports and validated workflow

| Feature | Verification |
| --- | --- |
| Task export | One CSV per export and one row per task. It includes calls, errors, durations, bytes, cache hits, reported retries, and workflow retries. Tests cover open tasks, empty exports, omission of paths and IDs, and preservation of an existing CSV after a write failure. |
| Benchmark export | Two rows when both variants have run. The CSV keeps available measures, reports whether results match, and leaves unavailable costs and tokens blank. |
| `metadata_batch_v1` workflow | Each profile can enable it after comparing the results with individual reads on two temporary datasets. The workflow retries failed items individually, respects revocation, and counts retries in SQLite. Requested paths are omitted from the log. |
| Windows UI | A UI test with a temporary database exported one task with three calls and both benchmark variants. The **Optimization** screen enabled, tested, and disabled the workflow for Codex. |
| History compatibility | Verified an additive migration from the 0.1.1 database, including concurrent opens. Older tasks remain exportable and new counters start at zero. |
| Release audit | The packaged 0.1.2 server verified its four release files with `run_workflow`. One intentionally missing file triggered a retry and a persistent error. The export shows one workflow retry, zero reported retries, and no personal paths. |
| Codex and Cursor CLI | Codex called `status` on the 0.1.2 binary in a temporary profile. Cursor CLI for Windows 2026.11.22-e9042b2 found all ten tools, including `run_workflow`, after approval of the temporary MCP entry. The Cursor test requested the catalog without an account or a model turn. [Cursor CLI MCP documentation](https://prod.cursor.com/docs/cli/mcp). |
| Windows x64 distribution | The 0.1.2 Setup passed portable extraction on Windows 11. The version and ten tools were verified. The Claude `.mcpb` was extracted and its server tested with the SDK. The native Claude Desktop test is documented under 0.1.1. |

All 41 automated tests pass, including a live Codex test in an isolated profile. The Cursor Desktop connection remains unverified.

## Version 0.1.1 — Connection diagnostics

| Check | Result |
| --- | --- |
| Connections screen | Application installation, user configuration, active processes, and profile activation appear separately. Cursor’s `mcp.json` remains detectable even when the application cannot be found. |
| Local MCP check | Codex, Claude Desktop, and Cursor each discover nine tools and respond to `status`. The check uses a temporary database and adds zero calls to the user’s log. |
| Test suite | All 28 automated tests pass, including the live Codex test in a temporary profile. |
| Windows x64 package | The 0.1.1 UI starts with a temporary database. The 0.1.1 Setup passed portable extraction under Windows 11. AgentBridge 0.1.1 verified three of its own distribution files in one batch call, with zero errors. |

Versions 0.1.0 and 0.1.1 occupy separate folders. The 0.1.0 distribution hashes matched before and after the check and its UI stayed open during testing. The standard installer lifecycle was tested on 0.1.0.

### Claude Desktop extension 0.1.1

| Check | Result on November 23, 2026 |
| --- | --- |
| MCPB package | The manifest conforms to MCPB schema 0.3. All 1,126 entries were checked and the server binary matches the Windows distribution binary. |
| Claude Desktop 6.28899.6 on Windows | Local import succeeded. Claude displayed **Running** under local MCP servers and offered **AgentBridge** in the chat **Plugins** menu. |
| SQLite database and grants | The process launched by Claude shares the database used by the AgentBridge app. Claude had zero folder grants during the test. |
| Tool catalog | An MCP SDK client found the nine expected tools and called `status` on the executable extracted by Claude. The test ran without a model prompt. |
| Cleanup | Removal of the test extension was verified in Claude Desktop. |

An authorized workspace supported a maintenance check through AgentBridge in Codex. A targeted search inventoried the ten Python modules. One batch call checked six documents, configuration files, or 0.1.1 artifacts. A separate batch call checked the Claude build script, `.mcpb`, and source binary. Both tasks closed successfully. These checks cover release validation only.

## Version 0.1.0 — Initial release coverage

| Feature | Verification |
| --- | --- |
| Application and four Windows screens | The packaged binary opened and rendered all four screens with a temporary database. |
| Windows x64 installation | Portable extraction verified the bundled runtime and zero initial grants. A standard per-user installation in a temporary folder launched from the Start menu shortcut. Uninstall removed the binaries, shortcut, and Windows uninstall entry. |
| MCP and Codex | Nine MCP tools were found. Initialization, account-free tool calls, errors, and reconnection were verified. Codex called `status` from a temporary profile with the source server, the packaged binary, and the standard installation. |
| Claude Desktop and Cursor | The generated snippets launched the MCP binary with an independent SDK client. The SDK verified nine tools and grant isolation in each profile. The initial Claude test with an isolated profile and JSON configuration produced no MCP session. The 0.1.1 test above validates the extension. A Cursor configuration was present and the executable was unavailable on the test machine. |
| Security | Tests cover path traversal and a Windows junction, profile isolation, revocation during a call, pausing access, and erasing history. |
| Optimization and learning | Tests cover equivalent results, caching, pagination, errors within a batch, and sequence detection across separate tasks. |

All 18 automated tests pass with the Codex test enabled. Validation used Windows 11 x64 (build 26300) and Python 3.12.10. Windows 10 x64 compatibility relies on user reports. The executables ship without a distribution signature.

## Local benchmark

Both variants search for the same files in a set of 180 synthetic files and retrieve metadata for eight files. The baseline reads each file separately and returns indented JSON. The optimized variant uses the cache, one batch call, and compact JSON. Counts include calls to open and close the task. All returned metadata was compared.

| Measure | Baseline | Optimized |
| --- | ---: | ---: |
| Successful / completed tasks | 12 / 12 | 12 / 12 |
| Tool calls | 132 | 48 |
| UTF-8 tool response text | 29,196 bytes | 23,388 bytes |
| Responses served from cache | 0 | 11 |
| Median local time per task | 106.75 ms | 38.48 ms |
| Errors / retries | 0 / 0 | 0 / 0 |
| Tokens and cost per successful task | Unavailable | Unavailable |

In this run the number of calls fell by 63.6% and response text by 19.9%. Durations include Python execution, metadata reads, and SQLite. They vary by machine and exclude Codex, the MCP transport, and model latency. The test repeats the same lookup to measure warm-cache behavior.

## AgentBridge source inventory in Codex

On November 22, 2026, the packaged AgentBridge server inventoried the project’s own `agentbridge/` folder through Codex App Server. The inventory confirmed nine nonempty Python modules totaling 71,154 bytes. The Codex profile and measurement database were temporary. Source SHA-256 hashes matched before and after the trial.

Each variant inventoried the same files five times, alternating the variant order. Each inventory searched for `*.py`, then made nine `file_metadata` calls or one `batch_metadata` call. Both variants used compact JSON with caching disabled. Call counts include `task_open` and `task_close`. Initial folder discovery was outside the measurement.

| Measure | Individual reads | Batch reads |
| --- | ---: | ---: |
| Successful inventories | 5 / 5 | 5 / 5 |
| MCP calls per inventory | 12 | 4 |
| Median inventory time through Codex App Server | 110.97 ms | 41.39 ms |
| Response text bytes per inventory | 2,060 | 2,091 |
| Errors / retries | 0 / 0 | 0 / 0 |

Both variants returned identical metadata. On this machine, batching reduced calls by 66.7% and median duration by 62.7%. Batch response framing added 31 bytes per inventory. The test called MCP tools in Codex without a model turn. It measures local execution and provides no token or API cost figures.

## Model-assisted 0.1.1 release audit

On November 23, 2026, two ephemeral Codex CLI sessions checked four 0.1.1 release files. Each session used GPT-6.2-Sol at the same reasoning effort for one turn. The prompt requested the presence and sizes of `AgentBridge.exe`, `AgentBridgeMcp.exe`, `AgentBridge-Setup-x64.exe`, and `AgentBridge-Claude.mcpb`. The baseline called `file_metadata` once per file. The batch variant called `batch_metadata` once. Both variants used AgentBridge with local caching disabled.

| Measure | Individual reads | Batch reads |
| --- | ---: | ---: |
| Files present with exact sizes | 4 / 4 | 4 / 4 |
| Observed MCP calls | 4 | 1 |
| MCP errors | 0 | 0 |
| End-to-end duration including CLI startup | 11.199 s | 10.977 s |
| MCP response text | 491 bytes | 517 bytes |
| Input tokens reported by Codex | 54,765 | 54,739 |
| Of which cached input tokens | 35,840 | 35,840 |
| Output tokens reported by Codex | 197 | 193 |
| Total input and output tokens | 54,962 | 54,932 |

Both variants returned the exact on-disk size of all four files. Batching reduced MCP calls by 75%. One pair showed a difference of 30 total tokens (about 0.05%) and 0.222 s. A single pair cannot establish a reproducible gain. The ChatGPT account used for the test provided no cost measurements for these two turns.

## 1.1.0 release verification

The Windows 11 x64 check used one standard install and uninstall in temporary app profiles and one portable Setup run for the desktop workflow. In the portable run, an isolated Codex App Server session wrote a first snapshot of five sample files. The dashboard CSV contained their exact relative paths, sizes, and UTC timestamps. The built, portable, and standard MCP executables each supplied version 1.1.0 and 11 tools in separate Codex sessions. The source suite ran 70 tests with the opt-in Codex case enabled. The checks cover one Windows machine and the specified profiles. They used no model turns and supply no token, cost, or latency comparison.

The Windows demonstration uses one completed run of the public Setup in portable mode. Two distinct ephemeral Codex App Server chats used the same saved state and explicitly approved sample folder. The first chat recorded two files. After edits in the fixture, the second chat returned one addition, one modification, and one removal. This is a functional demonstration without a model turn.

## Windows workflow verification

One [push run](https://github.com/djubg/AgentBridge/actions/runs/46678994173) and one [manual run](https://github.com/djubg/AgentBridge/actions/runs/46679032978) completed on GitHub's Windows Server 2025 runner. Each passed 69 tests and skipped the opt-in Codex integration test. The local suite passed all 70 tests with Codex enabled. The manual run produced seven downloadable files. The Setup and Claude MCPB matched their SHA-256 sums. One Codex App Server check of the downloaded Setup on Windows 11 discovered 11 tools and read metadata in the approved repository. The downloaded MCPB also exposed 11 tools to the SDK. A local build accepted a matching version tag and rejected a mismatch. The hosted check used manual dispatch for artifact upload and exercised no new release tag. These checks supplied no token or cost measurements.

## Verified limits

- AgentBridge measures calls to its tools after argument validation. The client may perform other operations outside that scope. The MCP responses omit billing, quota, and token data.
- AgentBridge recognizes repeated tool sequences and recommends deterministic workflows. Version 0.1.2 introduced validation and reuse of the built-in metadata workflow. Differential responses are available since 0.1.4. Automatic creation of new workflows and execution through application APIs or the Windows UI remain open.
- Each process caches metadata for up to 12 seconds. AgentBridge reads the emergency stop state and permissions from SQLite. An operation that detects a settings change discards its result before sending it.
- Grants apply per configured profile. Windows account and client security still apply, including when a client shares metadata with its model provider.
