# Third-party notices

AgentBridge is distributed under the [MIT License](LICENSE). Bundled components keep their own licenses and copyright notices. The Windows setup and Claude extension include license files under `_internal/licenses`.

The [1.1.0](https://github.com/djubg/AgentBridge/releases/tag/v1.1.0), [1.0.0](https://github.com/djubg/AgentBridge/releases/tag/v1.0.0), and [0.1.6](https://github.com/djubg/AgentBridge/releases/tag/v0.1.6) release pages provide the corresponding AgentBridge source archive, build scripts, and lockfile alongside these upstream source archives and the compiled downloads. The attached MIT license applies to the AgentBridge source for each tag.

| Component | License | Source for these releases |
| --- | --- | --- |
| pystray 0.19.5 | [LGPL 3.0 or later](https://www.gnu.org/licenses/lgpl-3.0.html) | `pystray-0.19.5-source.tar.gz` on the release pages, from [upstream commit 1907f86](https://github.com/moses-palmer/pystray/tree/1907f8681d6d421517c63d94f425f9cdd74d0034). |
| certifi 2026.11.20 | [MPL 2.0](https://www.mozilla.org/MPL/2.0/) | `certifi-2026.11.20.tar.gz` on the release pages, from [PyPI](https://pypi.org/project/certifi/2026.11.20/#files). |

## Rebuild with a modified copy of pystray

On Windows x64, extract the AgentBridge source archive for the installed version and unpack the pystray source archive. Modify pystray as needed. From the AgentBridge source directory with Python 3.12 and `uv`, run the following commands. Set the example path to the `lib` folder in the extracted pystray source.

```powershell
uv sync --locked --python 3.12 --group build
$pystraySource = 'C:\path\to\extracted-pystray\lib'
.\.venv\Scripts\python.exe -c "import sys; sys.path.insert(0, sys.argv[1]); from PyInstaller.__main__ import run; run(sys.argv[2:])" $pystraySource --noconfirm --workpath build --distpath dist packaging\AgentBridge.spec
```

Launch the rebuilt `dist\AgentBridge\AgentBridge.exe` directly. AgentBridge permits modification of the bundled library and reverse engineering for debugging modifications to that library under the LGPL. For Windows and Claude packaging steps, see the [build guide](docs/guide.md#development-and-verification).
