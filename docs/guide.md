# AgentBridge guide

[Project home and downloads](../README.md)

AgentBridge 1.1 opens in English. To use French, select **Français** under **Language**, exit AgentBridge from its notification area icon, and reopen it. The choice is saved locally. Native Windows dialog controls follow the system language. The 1.0 desktop app uses French labels.

## Installation and connections

The standard Setup detects Codex, Claude Desktop, and Cursor and prepares their local configurations. For the MSIX edition of Claude Desktop, it uses the `Claude-Data` profile once Claude has created it. Restart a running client so it can load the updated settings. With a portable installation, configure each client yourself. For Cursor's per-tool approvals, see [Cursor's MCP documentation](https://cursor.com/docs/mcp#tool-approval).

Closing the AgentBridge window sends it to the Windows notification area. The tray icon opens the window, pauses tools, or exits the interface. The MCP process belongs to the client that launched it. **Emergency stop** pauses tools even if the client keeps its MCP process running. **Disconnect Codex…** removes AgentBridge's matching Codex entry and suspends that profile. For manual setup in Claude Desktop or Cursor, merge the snippet shown in **Connections** into the client's configuration. You can suspend either profile in AgentBridge and remove a manually configured MCP entry in the client configuration.

In **Connections**, select a profile to see its MCP configuration, number of active processes, last observed session-folder status, and number of manual grants. Session-folder statuses distinguish an unadvertised capability, an empty response, rejected folders, and a failed request. **Test local MCP** checks whether the server starts with a temporary database and no folder grants. The Cursor configuration check reads `%USERPROFILE%\.cursor\mcp.json`.

During an upgrade, Setup reuses the standard MCP entry or migrates a recognized portable AgentBridge entry for Codex when it uses the same database. Uninstalling removes entries added by Setup and restores a portable Codex entry that Setup migrated. The local database preserves settings and history across upgrades.

In **Security**, select **Allow metadata reads for approved working folders in this profile** to let the profile use session folders announced by the MCP host. When Codex omits the MCP roots capability, AgentBridge can use the per-turn folder supplied by Codex after checking its approval in the profile registered through **Connect Codex…**. If Codex supplies neither, use a manual grant. If the interface shows **Reconnect required**, disconnect and reconnect Codex from AgentBridge.

### Try your first snapshot in Codex

1. In **Connections**, choose **Connect Codex…** if Setup has not connected the profile. Restart Codex to load the entry.
2. Select **Create demo folder…**, then **Copy snapshot prompt**. Paste the prompt in a Codex chat to create a snapshot of the five sample files.
3. In **Dashboard**, select **Export snapshot (CSV)…**. Select the demo snapshot, keep **Full snapshot**, and save the CSV.

### Install the local extension in Claude Desktop

For the extension installation option, open **Settings → Desktop app → Manage** next to **Extensions**, then open **Advanced settings → Install Extension…**. Select the [AgentBridge-Claude.mcpb download](https://github.com/djubg/AgentBridge/releases/latest/download/AgentBridge-Claude.mcpb). Claude asks you to confirm the installation of the local extension. Once installed, AgentBridge should show **Running** under **Local MCP servers**. The bundle includes the Windows x64 server and its runtime. [Claude Desktop documentation](https://support.claude.com/en/articles/10949351-getting-started-with-local-mcp-servers-on-claude-desktop).

The **Claude Desktop** profile uses the local AgentBridge database. The tested Chat mode in Claude Desktop 6.28899.6 omitted the `roots` capability and rejected `roots/list`. To grant metadata access, choose Claude Desktop in **Security** and use **Allow a folder…**. To rebuild the extension from the compiled Windows package, run `py -3.12 packaging\build_claude.py`.

| Client | Setup connection | Folder access and verification |
| --- | --- | --- |
| Codex | Verified in an isolated Windows profile | Resuming work across two chats in the same previously approved folder worked without a manual grant. The unapproved folder remained inaccessible. |
| Claude Desktop | Setup wrote to the MSIX profile. Claude Desktop launched the server in Chat mode. | Grant the folder in AgentBridge. Resuming work on the Claude profile was verified through the MCP SDK. |
| Cursor CLI | Setup wrote the local configuration. | Tool discovery after approval was verified in 0.1.2. Resuming work was verified through the SDK with a manual grant for the Cursor profile. |
| Other stdio MCP hosts | Configure the server in the client. | Automatic access depends on the session folders announced by the client. |

## Data, permissions, and measurements

- MCP uses `stdio` over the child process streams. Paths passed to tools are relative to an authorized folder. The server skips network drives, links, junctions, and ambiguous Windows names. It reads file metadata only. The launch command determines the profile. All profiles run under the current Windows account, and processes on that account keep their existing Windows permissions.
- Directory listings and searches return up to 100 results per page, a total, exclusion counts, and a continuation cursor. They scan up to 5,000 entries across 12 directory levels. If you reach the scan limit, use a subfolder. Each server process has a 12-second in-memory cache. Use `fresh=true` for a fresh read. If a cursor expires because the results changed, start again from the first page.
- `search_files(view="paths")` returns paths in `items`. The default `metadata` view also returns the type, size, and modification date.
- The SQLite journal is at `%LOCALAPPDATA%\AgentBridge\state.sqlite3`. It records tool names, outcomes, durations, and response sizes. Logged calls omit arguments and response bodies. **Clear history** clears calls, tasks, learned sequences, and snapshots from the active database. Database copies and backups are managed separately by the system that keeps them.
- `task_open` and `task_close` group calls that carry the `task_id` returned by `task_open`. The client reports success and the number of retries, if any. A task remains open until closed, and the success rate excludes open tasks.
- **Optimization** detects tool pairs that recur in at least two tasks reported as successful. Call `batch_metadata` to read multiple paths in one request. The response reports errors by path. **Run local benchmark** compares a sample dataset with and without caching, compact JSON, and batching.
- The dashboard's byte savings compare two serializations of the same JSON result. Codex reports the token counts used by the Codex model benchmark. [Benchmark scenarios and results](../BENCHMARKS.md).

### Export measurements

In **Dashboard**, click **Export tasks (CSV)…** to write one row per task with its profile, outcome, duration, and counters. An open task has a blank finish time. The CSV distinguishes client-reported retries from individual fallback reads in a workflow. It includes measurements for calls linked to each task and omits paths, arguments, and responses. In **Optimization**, run the local benchmark and use **Export benchmark (CSV)…** to save both variants. Missing measurements appear as blank cells.

### Track changes in a folder

Ask your agent for changes in an authorized folder. The first `compare_metadata` call establishes a baseline. Later calls return added, modified, and removed files and advance the baseline. `view="counts"` updates the snapshot and returns change counts. Use its `changes_cursor` with `view="changes"` to fetch the detail without a fresh scan. `view="full"` reads the last complete snapshot. To continue a paginated response, use `next_cursor` with the same parameters before starting another comparison.

Snapshot format v1 stores relative paths, sizes, modification dates, and differences in SQLite. For newly recorded snapshots, the export list shows a local folder label. Snapshots persist across sessions, with up to 16 folders or subfolders per profile. **Clear history** clears them. Revoking a manual folder grant removes snapshots associated with that grant. The comparison scans file metadata. A rename appears as a removal and an addition. A content change can go undetected if its size and modification time stay the same.

In **Dashboard → Export snapshot (CSV)…**, pick a snapshot. **Full snapshot** is selected by default and includes relative paths, sizes, and UTC modification dates. **Changes** includes relative paths and the `added`, `modified`, and `removed` categories. The CSV prefixes names that could be read as formulas in some spreadsheets with an apostrophe.

The Codex benchmarks measure calls and response sizes when you need the list of changes. [Reproducible benchmark and results](../BENCHMARKS.md#differential-and-full-snapshots-in-codex).

### Reuse a batch metadata workflow

In **Optimization → Workflow · Batch metadata v1**, select a client profile and click **Test and validate**. AgentBridge checks results against two sample datasets and saves the validation for that profile. The client can then call `run_workflow` with an authorized folder's `root_id` and relative paths. The workflow retries failed entries individually. The response includes counts for initial errors, retries, and remaining errors. To revoke validation, click **Disable this workflow** in the same section.

## Development and verification

To track a change, open Codex in the approved repository and ask AgentBridge to take a snapshot of the affected subfolder, such as `agentbridge/` or `docs/`. When you resume, ask for differences if you need file names, or counts for a summary. Each comparison advances the baseline. Use Git diffs and tests to verify the code changes.

The [Windows workflow](../.github/workflows/windows.yml) runs the unit suite, builds the installer, and checks its portable extraction and MCP server on pull requests and pushes to `main`. On a matching release tag such as `v1.2.0`, or a manual run, download the Setup, Claude MCPB, `SHA256SUMS.txt`, and corresponding third-party sources from the run's **Artifacts** section. Publishing a GitHub Release is a separate step. The opt-in live Codex test runs locally with an installed Codex CLI.

With Python 3.12 and `uv` installed, run these commands in PowerShell from the project root.

```powershell
uv sync --locked --python 3.12
uv run --locked python -m agentbridge
uv run --locked python -m agentbridge benchmark
uv run --locked python -m unittest discover -s tests -v
```

Set `AGENTBRIDGE_TEST_CODEX=1` temporarily to test against the installed Codex client. The test configures a temporary profile and calls a tool through the local App Server API without invoking a model.

```powershell
$env:AGENTBRIDGE_TEST_CODEX='1'
uv run --locked python -m unittest discover -s tests -v
Remove-Item Env:AGENTBRIDGE_TEST_CODEX
```

The interface shows absolute paths to copy into your MCP configuration. The equivalent server command is `python -m agentbridge --db <absolute-SQLite-path> mcp --client codex`. Use Python from the `uv` environment. To isolate grants and history, supply the same `--db` to the interface and server.

On Windows x64, the first command builds the portable application. The `-Installer` variant uses the Inno Setup compiler `ISCC.exe`. The third command smoke-tests the installer.

```powershell
.\build.ps1
.\build.ps1 -Installer -IsccPath 'C:\path\to\ISCC.exe'
py -3.12 packaging\smoke_test.py
```

To build into a versioned directory while another package is open, use the same destination for PyInstaller and Inno Setup.

```powershell
$releasePath = Join-Path $PWD.ProviderPath 'dist\1.1.0'
uv run --locked --group build python -m PyInstaller --noconfirm --workpath build\1.1.0 --distpath $releasePath packaging\AgentBridge.spec
$innoCompiler = 'C:\path\to\ISCC.exe'
& $innoCompiler '-q' "-dBuildOutput=$releasePath" 'packaging\AgentBridge.iss'
py -3.12 packaging\smoke_test.py --setup dist\1.1.0\AgentBridge-Setup-x64.exe
```

| File | Responsibility |
| --- | --- |
| `agentbridge/server.py`, `agentbridge/connection.py` | MCP server built on the official SDK and client integrations |
| `agentbridge/engine.py`, `agentbridge/files.py` | Tool execution, folder permission checks, caching, and filtering |
| `agentbridge/store.py` | Persistent permissions, journal, tasks, and repeated tool sequences |
| `agentbridge/ui.py` | Desktop interface and notification area icon |
| `agentbridge/benchmark.py` | Local benchmark with synthetic data and no model calls |

See the [benchmark and validation report](../BENCHMARKS.md) for results and test coverage. Integration documentation is available for [Codex](https://learn.chatgpt.com/docs/extend/mcp?surface=cli), the [MCP transport](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports), the [MCP Python SDK](https://py.sdk.modelcontextprotocol.io/v1/), [Claude Desktop](https://support.claude.com/en/articles/10949351-getting-started-with-local-mcp-servers-on-claude-desktop), and [Cursor](https://cursor.com/docs/mcp).
