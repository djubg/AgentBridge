from importlib.metadata import distributions
from pathlib import Path
import sys
from sysconfig import get_platform

if get_platform() != "win-amd64":
    raise SystemExit("Use x64 Python for the Windows x64 package.")

packaging_dir = Path(SPECPATH).resolve()
project = packaging_dir.parent
icon = packaging_dir / "AgentBridge.ico"
notices = [(str(icon), "agentbridge"), (str(project / "LICENSE"), "licenses/AgentBridge"),
           (str(project / "THIRD_PARTY_NOTICES.md"), "licenses/AgentBridge")]
for package in distributions():
    for entry in package.files or ():
        if entry.name.lower().startswith(("license", "licence", "copying", "notice")):
            source = package.locate_file(entry)
            if source.is_file():
                notices.append((str(source.resolve()), f"licenses/{package.metadata['Name']}"))

python_license = Path(sys.base_prefix) / "LICENSE.txt"
if python_license.is_file():
    notices.append((str(python_license), "licenses/Python"))
for directory in (Path(sys.base_prefix) / "tcl").glob("*8.6"):
    license_file = directory / "license.terms"
    if license_file.is_file():
        notices.append((str(license_file), f"licenses/{directory.name}"))

analysis = Analysis(
    [str(packaging_dir / "launcher.py")],
    pathex=[str(project)],
    datas=notices,
)
archive = PYZ(analysis.pure)
window = EXE(archive, analysis.scripts, exclude_binaries=True,
             name="AgentBridge", console=False, icon=str(icon), upx=False)
stdio = EXE(archive, analysis.scripts, exclude_binaries=True,
            name="AgentBridgeMcp", console=True, icon=str(icon), upx=False)
COLLECT(window, stdio, analysis.binaries, analysis.datas, name="AgentBridge", upx=False)
