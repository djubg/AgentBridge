# AgentBridge

AgentBridge is a local Windows MCP server for tracking file changes with Codex and compatible AI clients. Give an assistant the paths, metadata, or change counts it needs from folders you approve. Snapshots stay in a local database and can be reused in a new chat.

[**Download for Windows x64**](https://github.com/djubg/AgentBridge/releases/latest/download/AgentBridge-Setup-x64.exe) · [Installation guide](docs/guide.md) · [Roadmap](ROADMAP.md)

## Get started with Codex

1. Run the Windows installer. Keep **Connect installed AI clients and use their already approved folders** selected.
2. Open or restart Codex and start a chat in a folder Codex already trusts.
3. Try this prompt.

> Use AgentBridge to tell me which files were added, modified, or removed in this folder. If there is no previous snapshot, create one.

On the next check, ask for the changed paths or just the number of changes. For an inventory, ask for paths only when sizes and timestamps are unnecessary. The server reads file metadata. Your AI client can pass the resulting metadata to its model.

## Supported workflows

| Client | Verified setup |
| --- | --- |
| Codex | Automatic access to the approved folder in the tested Windows setup. Snapshots carried over between two chats. |
| Claude Desktop | The installer configures the tested desktop profile. In Chat mode, approve each folder once in AgentBridge under **Sécurité** (Security). An [MCPB extension](https://github.com/djubg/AgentBridge/releases/latest/download/AgentBridge-Claude.mcpb) is also available. |
| Cursor CLI | Tool discovery verified after client approval in 0.1.2. Snapshot resumption tested separately through the MCP SDK. |

The installer offers English and French. The 1.0.0 desktop interface is in French. Installation and upgrades were verified on Windows 11 x64. The installer is unsigned and its SHA-256 checksum is published with the release.

## Measured in Codex

In two paired runs of two-turn conversations, returning file changes instead of full snapshots used about **12% fewer total tokens** in the tested scenario. Across two AgentBridge Git revision transitions, counts alone reduced MCP output from **1,759 to 361 bytes** compared with changed paths, with a **0.49% to 0.71%** reduction in total tokens. These are results for the tested tasks. Model context and usage limits depend on the provider. [Methods, raw data, and limitations](BENCHMARKS.md).

[Contribute](CONTRIBUTING.md) · [Report a bug](https://github.com/djubg/AgentBridge/issues/new/choose) · [MIT License](LICENSE) · [Third-party notices](THIRD_PARTY_NOTICES.md)
