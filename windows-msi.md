# Plan: Windows MSI installer (keep the ZIP)

Status: **implemented**; MSI built successfully locally with WiX Toolset 7.0.1
(`build/CodeBeagle.Windows.1.4.3.msi`, ~32 MB, `wix msi validate` passes). Not yet
published via CI.

Implemented: `build-scripts/CodeBeagle.wxs`, `build-scripts/build-windows-msi.ps1`,
the call in `build-scripts/build-windows.ps1`, the `windows-build.yml` steps, and the
`README.md` / `Release-Readme.md` notes. The two GUIDs below are now baked into the
`.wxs` and must stay stable.

## Goal

Every Windows build should produce **two** artifacts from the **same payload**
(`build/CodeBeagle`):

- `CodeBeagle.Windows.<version>.zip` — unchanged (portable, "runs without installation").
- `CodeBeagle.Windows.<version>.msi` — a proper Windows Installer package that
  installs to `Program Files`, adds a Start Menu shortcut, registers in
  Add/Remove Programs, and supports major upgrades.

Both are attached to the GitHub Release; the ZIP stays for people who want the
portable app.

## Decisions (proposed)

| # | Decision | Choice |
|---|----------|--------|
| 1 | Packaging tool | **WiX Toolset v7** (`dotnet tool install --global wix --version 7.*`). Open source, no Visual Studio needed. Requires a one-time OSMF EULA acceptance (`wix eula accept wix7`). |
| 2 | What is packaged | The existing frozen folder `build/CodeBeagle`, i.e. exactly what the ZIP contains. **Single source of truth.** |
| 3 | Harvesting | WiX v5 `<Files Include="…\**" />` (the Heat replacement); one component per of the ~339 files. |
| 4 | Scope | `perMachine` → `C:\Program Files\CodeBeagle`, one Start Menu shortcut. (Per-user is a one-attribute change, see "Open questions".) |
| 5 | Version | `VERSION.local` + `.0` → MSI `ProductVersion` (e.g. `1.4.3.0`; MSI needs 4 fields or 3 are allowed too, but the 4th is safest). |
| 6 | Upgrade | Stable `UpgradeCode` GUID + `<MajorUpgrade AllowDowngrades="no"/>`. |
| 7 | Icon | `resources.src\CodeBeagle.ico` for the shortcut and `ARPPRODUCTICON`. |
| 8 | UI | No MSI dialog UI (double-click installs with progress). WixUI is an optional extra extension later. |
| 9 | CI | `.github/workflows/windows-build.yml` installs WiX, builds the MSI, uploads it as an artifact, and attaches it to the tag release next to the ZIP. |
| 10 | User data | Never touched. The app writes to `%LOCALAPPDATA%\CodeBeagle`; the MSI only owns `Program Files\CodeBeagle`. |
| 11 | Self-update | The About dialog shows a highlighted update panel with an "Update now" button (MSI only). It downloads the MSI → runs `msiexec` → quits. No popup message box; the dialog opens automatically when a newer version is found. See "Self-update" below. |
| 12 | Auto-start | After a **fresh** install the MSI starts CodeBeagle (immediate custom action after `InstallFinalize`, non-elevated). It does **not** start on upgrade — the self-update helper restarts the app instead. See "Auto-start" below. |

## Why WiX and not cx_Freeze's built-in `bdist_msi`

`build-windows-freeze.ps1` does a manual post-processing pass on the frozen tree
(copies the Qt/PySide6 plugins into a new `PySide6\` folder, deletes
`scintilla.dll`, prunes `themes\dark\qss` + `themes\dark\svg`, …). `bdist_msi`
would run `build_exe` itself and package that tree, bypassing the surgery. WiX
packages the *finished* `build/CodeBeagle` folder, so the ZIP and the MSI are
byte-for-byte the same payload and the surgery runs exactly once.

This mirrors the macOS decision (`mac-os-dmg.md`): package the frozen folder,
do not let cx_Freeze's packaging sub-commands move files around.

## File changes

### 1. New `build-scripts/CodeBeagle.wxs`

```xml
<?xml version="1.0" encoding="utf-8"?>
<Wix xmlns="http://wixtoolset.org/schemas/v4/wxs">
  <Package Name="CodeBeagle"
           Manufacturer="OTE"
           Version="$(var.Version)"
           UpgradeCode="REPLACE-WITH-STABLE-GUID"
           Scope="perMachine"
           InstallerVersion="500"
           Compressed="yes">

    <MajorUpgrade AllowDowngrades="no"
                  DowngradeErrorMessage="A newer version of CodeBeagle is already installed." />
    <MediaTemplate EmbedCab="yes" />

    <Icon Id="CodeBeagle.ico" SourceFile="$(var.IconPath)" />
    <Property Id="ARPPRODUCTICON" Value="CodeBeagle.ico" />
    <Property Id="ARPURLINFOABOUT" Value="https://github.com/otengler/CodeBeagle" />
    <Property Id="ARPNOREPAIR" Value="1" />

    <StandardDirectory Id="ProgramFiles64Folder">
      <Directory Id="INSTALLFOLDER" Name="CodeBeagle" />
    </StandardDirectory>

    <StandardDirectory Id="ProgramMenuFolder">
      <Directory Id="AppMenuFolder" Name="CodeBeagle" />
    </StandardDirectory>

    <!-- One component per file in the frozen folder. -->
    <ComponentGroup Id="AppFiles" Directory="INSTALLFOLDER">
      <Files Include="$(var.SrcRoot)\**" />
    </ComponentGroup>

    <!-- Stable GUID: must NOT change between releases. -->
    <DirectoryRef Id="AppMenuFolder">
      <Component Id="StartMenuShortcut" Guid="REPLACE-WITH-FIXED-GUID">
        <Shortcut Id="StartMenuShortcut" Name="CodeBeagle"
                  Target="[INSTALLFOLDER]CodeBeagle.exe"
                  WorkingDirectory="INSTALLFOLDER" Icon="CodeBeagle.ico" />
        <RemoveFolder Id="RemoveAppMenuFolder" Directory="AppMenuFolder" On="uninstall" />
        <RegistryValue Root="HKCU" Key="Software\OTE\CodeBeagle"
                       Name="StartMenuShortcut" Type="integer" Value="1" KeyPath="yes" />
      </Component>
    </DirectoryRef>

    <Feature Id="Main" Title="CodeBeagle" Level="1" AllowAbsent="no">
      <ComponentGroupRef Id="AppFiles" />
      <ComponentRef Id="StartMenuShortcut" />
    </Feature>
  </Package>
</Wix>
```

> The committed `.wxs` additionally contains the `InstallRegistry` component
> (see "Self-update" below), which is not shown in the listing above.

Generate the GUIDs once (they must stay stable forever):

```powershell
[guid]::NewGuid().ToString().ToUpper()   # UpgradeCode
[guid]::NewGuid().ToString().ToUpper()   # StartMenuShortcut component
```

> The `Files` element exists since WiX v5.0.0-rc.1 and supports `**` traversal
> and an `Exclude=` attribute (e.g. `Exclude="…\**\*.pdb"`). Pin the WiX major
> version (`7.*`) in CI so a new major release does not silently change behavior.
> WiX 6+ requires the OSMF EULA, so the CI step also runs `wix eula accept wix7`.

### 2. New `build-scripts/build-windows-msi.ps1`

Runs after `build-windows-freeze.ps1` (i.e. when `build/CodeBeagle` exists):

```powershell
# Resolve repository root and run from there so relative paths keep working.
Set-Location (Join-Path $PSScriptRoot '..')

if (-not (Test-Path "build\CodeBeagle")) {
    throw "build\CodeBeagle not found. Run build-windows-freeze.ps1 first."
}
if (-not (Get-Command wix -ErrorAction SilentlyContinue)) {
    throw "WiX not found. Install with: dotnet tool install --global wix --version 5.*"
}

$version    = (Get-Content VERSION | ConvertFrom-Json).local
$msiVersion = "$version.0"
$msi        = "build\CodeBeagle.Windows.$version.msi"
$srcRoot    = (Resolve-Path "build\CodeBeagle").Path
$iconPath   = (Resolve-Path "resources.src\CodeBeagle.ico").Path

if (Test-Path $msi) { Remove-Item $msi -Force }

wix build `
    -arch x64 `
    -d "Version=$msiVersion" `
    -d "SrcRoot=$srcRoot" `
    -d "IconPath=$iconPath" `
    -o $msi `
    "build-scripts\CodeBeagle.wxs"

if ($LASTEXITCODE -ne 0) { throw "wix build failed with exit code $LASTEXITCODE" }
echo "Created $msi"
```

### 3. `build-scripts/build-windows.ps1`

Append a call after the existing ZIP step so a local build produces both:

```powershell
& "$PSScriptRoot\build-windows-msi.ps1"
```

### 4. `.github/workflows/windows-build.yml`

Add WiX once, then build + upload + release the MSI. Keep every existing ZIP step.

```yaml
    - name: Install WiX Toolset
      run: dotnet tool install --global wix --version 5.*
    - name: Build MSI
      shell: pwsh
      run: .\build-scripts\build-windows-msi.ps1
    - name: Windows MSI artifact
      uses: actions/upload-artifact@v7
      with:
        name: CodeBeagle.Windows.${{ steps.get_version.outputs.version }}.msi
        path: build/CodeBeagle.Windows.${{ steps.get_version.outputs.version }}.msi
```

In the existing "Attach to release" step, upload both assets:

```bash
gh release upload "$GITHUB_REF_NAME" \
    "CodeBeagle.Windows.${{ steps.get_version.outputs.version }}.zip" \
    "CodeBeagle.Windows.${{ steps.get_version.outputs.version }}.msi" --clobber
```

`windows-latest` images already ship a .NET SDK, so `dotnet tool install` works
without extra setup.

### 5. `Release-Readme.md`

- Asset table: add `CodeBeagle.Windows.<ver>.msi` beside the Windows ZIP.
- Step 6 wording: mention both Windows assets (ZIP = portable, MSI = installed).
- "Things to watch": MSI is unsigned → SmartScreen/"Unknown publisher" on first
  download; the ZIP and MSI can be installed side by side; uninstalling the MSI
  keeps `%LOCALAPPDATA%\CodeBeagle` (indexes/settings).

### 6. `README.md`

Under the Visual C++ runtime prerequisite, mention the MSI option.

## Self-update (MSI installations only)

The MSI writes its installation directory to the registry so a running CodeBeagle
can tell an MSI install apart from a portable copy:

```
HKLM\SOFTWARE\OTE\CodeBeagle
    InstallDir = [INSTALLFOLDER]   (component keypath, removed on uninstall)
    Version    = [ProductVersion]
```

`build-scripts/CodeBeagle.wxs` contains a second component, `InstallRegistry`
(GUID `7F90E4FC-3FEF-4573-AA3D-CEEA996D5111`), for this. It is authored by hand
(not harvested by `<Files>`) and referenced from the `Main` feature.

`MsiUpdate.py` (repo root) implements the update:

| Function | Purpose |
|----------|---------|
| `isMsiInstall()` | True when `HKLM\SOFTWARE\OTE\CodeBeagle\InstallDir` equals `FileTools.getAppDir()` (Windows only, 64-bit registry view). |
| `msiDownloadUrl(version)` | `https://github.com/otengler/CodeBeagle/releases/download/v<version>/CodeBeagle.Windows.<version>.msi` |
| `downloadMsi(version, reportProgress, cancelEvent)` | Streams the asset to `%TEMP%\CodeBeagle-Update`, verifies the OLE/MSI magic, supports cancel. Returns `None` on HTTP 404 (asset not published yet) or cancel. |
| `installerScript(msiPath, exePath)` / `launchInstaller(msiPath)` | Writes a PowerShell helper and starts it detached. The helper waits up to one minute for the current PID to exit (so a hung CodeBeagle does not block the update forever), runs `msiexec /i <msi> /passive /norestart` elevated (`-Verb RunAs -Wait`), restarts `CodeBeagle.exe`, and deletes itself. Sets `_updateInProgress`, read by `isUpdating()`. |

The update is presented in the **About dialog** (there is no longer a popup
message box):

- `MainWindow.newerVersionFound` opens the About dialog via
  `SearchPageTabWidget.showAboutForUpdate(version)`.
- The dialog shows a highlighted panel (`frameUpdate`, styled via the
  `updatePanel=true` dynamic property in both themes) containing the
  "Update to version x.y.z available" label, the GitHub releases link, and — for
  MSI installs only — an **Update now** button.
- `AboutDialog.__updateNow` downloads with the existing
  `tools.AsynchronousTask.execute` progress dialog, then calls
  `launchInstaller`. On success the dialog sets `updateStarted` and accepts.
- `SearchPageTabWidget.__showAbout` then calls `QApplication.closeAllWindows()` /
  `quit()`. `MainWindow.closeEvent` checks `MsiUpdate.isUpdating()` and skips the
  agent-server prompt and the close confirmation, so the app terminates; the
  helper installs once the process is gone.

After the installation the helper restarts `CodeBeagle.exe` from the install
directory (also when the install failed/rolled back or UAC was cancelled, so the
user is not left without a running app). No signature is verified beyond HTTPS to
the fixed GitHub URL.

## Auto-start after installation

The MSI starts CodeBeagle once the install has finished, but only for a fresh
install:

```xml
<CustomAction Id="LaunchApplication"
              FileRef="CodeBeagleExe"
              ExeCommand="--foreground"
              Execute="immediate"
              Impersonate="yes"
              Return="asyncNoWait" />
<InstallExecuteSequence>
  <Custom Action="LaunchApplication" After="InstallFinalize"
          Condition="NOT Installed AND NOT WIX_UPGRADE_DETECTED" />
</InstallExecuteSequence>
```

- `CodeBeagle.exe` is **excluded from the `<Files>` harvest** (child
  `<Exclude Files="$(var.SrcRoot)\CodeBeagle.exe" />`) and authored by hand as
  component `MainExecutable` / `File Id="CodeBeagleExe"` so the custom action can
  reference it (`FileRef` → MSI type 2, full path, so `FileTools.getAppDir()`
  still resolves).
- `Immediate` custom actions always impersonate the invoking user, so the app is
  started **non-elevated**.
- The `--foreground` argument tells CodeBeagle that it was started by the
  installer. Windows' foreground lock would otherwise leave the new window behind
  the installer (only the taskbar button flashes), so on startup the app calls
  `ShowWindow`/`SetForegroundWindow` from a short timer, attaching to the
  foreground thread (`tools/WindowTools.py: bringWindowToForeground`).
- The condition skips upgrades (`WIX_UPGRADE_DETECTED` is set by `MajorUpgrade`
  when an older version is present) and uninstall/repair (`Installed`). During a
  self-update the installer helper (`MsiUpdate.py`) restarts the app instead, so
  there is no double launch.

## Offline update test (two MSIs)

`MsiUpdate.downloadMsi` honors the environment variable
`CODEBEAGLE_MSI_UPDATE_DIR`. When it points to a directory, the MSI is copied
from there instead of downloaded from GitHub (the file must be named
`CodeBeagle.Windows.<version>.msi`). This exercises the full update without
publishing a release.

Build the two versions (the frozen payload must contain the update code):

```powershell
# 1. VERSION.local must be 1.4.2, then build the frozen payload.
#    Activate the venv first: build-windows-freeze.ps1 does not do it itself and
#    the system Python produces a payload without PySide6.
& .\.venv\Scripts\Activate.ps1
.\build-scripts\build-windows-freeze.ps1          # -> build\CodeBeagle (VERSION 1.4.2)
.\build-scripts\build-windows-msi.ps1             # -> build\CodeBeagle.Windows.1.4.2.msi

# 2. Second payload with VERSION 1.4.3 and its MSI
Copy-Item build\CodeBeagle build\CodeBeagle-1.4.3 -Recurse
'{ "local": "1.4.3", "version": "1.4.3" }' | Set-Content build\CodeBeagle-1.4.3\VERSION
wix build -arch x64 -d Version=1.4.3.0 `
    -d "SrcRoot=$((Resolve-Path build\CodeBeagle-1.4.3).Path)" `
    -d "IconPath=$((Resolve-Path resources.src\CodeBeagle.ico).Path)" `
    -o build\CodeBeagle.Windows.1.4.3.msi build-scripts\CodeBeagle.wxs

# 3. Local update source for the running 1.4.2 app
New-Item -ItemType Directory -Force build\update-test
Copy-Item build\CodeBeagle.Windows.1.4.3.msi build\update-test\
```

Test:

```powershell
# 1. Install the OLD version (UAC prompt). It auto-starts CodeBeagle when done;
#    close that instance (it does not see the local update source below).
msiexec /i build\CodeBeagle.Windows.1.4.2.msi

# 2. Force the update check to run on the next start (otherwise it only runs
#    every updateCheckPeriod days)
reg delete "HKCU\Software\OTE\CodeBeagle" /v lastUpdateCheck /f

# 3. Launch the installed app with the local update source. The MSI-started app
#    does not inherit a variable set in this shell, so launch the exe from here.
$env:CODEBEAGLE_MSI_UPDATE_DIR = "C:\src\CodeBeagle\build\update-test"
& "$env:ProgramFiles\CodeBeagle\CodeBeagle.exe"
```

The 1.4.2 app checks the remote `VERSION` (GitHub `main`, currently `1.4.3`),
opens the About dialog automatically with the highlighted update panel, and
"Update now" copies the local 1.4.3 MSI, runs `msiexec` (UAC) and restarts
CodeBeagle as 1.4.3 (which then finds no newer version). Uninstall with
`msiexec /x build\CodeBeagle.Windows.1.4.3.msi`.

## Build flow (local, on Windows)

```powershell
# one-time, needs approval (new tool)
dotnet tool install --global wix --version 7.*
wix eula accept wix7

# produces build\CodeBeagle, the ZIP and the MSI
.\build-scripts\build-windows.bat
```

## Verification

```powershell
$v = (Get-Content VERSION | ConvertFrom-Json).local

# install with a full log
msiexec /i "build\CodeBeagle.Windows.$v.msi" /l*v msi.log
# silent install / uninstall
msiexec /i "build\CodeBeagle.Windows.$v.msi" /qn
msiexec /x "build\CodeBeagle.Windows.$v.msi" /qn

# sanity checks
Test-Path "$env:ProgramFiles\CodeBeagle\CodeBeagle.exe"
Test-Path "$env:ProgramData\Microsoft\Windows\Start Menu\Programs\CodeBeagle\CodeBeagle.lnk"
Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*' |
    Where-Object DisplayName -eq 'CodeBeagle'
```

Checklist:

1. App launches from `Program Files` (relative paths / `getAppDir()` still resolve).
2. Start Menu entry launches the app.
3. Install v1.0.0, then v1.0.1 → files replaced, one ARP entry, no duplicate.
4. Uninstall removes `Program Files\CodeBeagle` and the shortcut, keeps
   `%LOCALAPPDATA%\CodeBeagle`.
5. The ZIP still unpacks and runs as before (unchanged payload).
6. `powershell -f .\check.ps1` and `.\.venv\Scripts\python.exe .\UnitTests.py`
   are unaffected (no Python change).

CI: run `windows-build.yml` via `workflow_dispatch` → both artifacts exist; push a
`v*` tag → release has `.zip` **and** `.msi`.

## Risks / things to watch

- **New build dependency.** WiX must be installed (local + CI). It is a global
  .NET tool; requires approval per the repo guardrails. Pin the major version.
- **VC++ runtime is not bundled.** `build/CodeBeagle` contains no
  `vcruntime140*.dll`; the app relies on the VC++ x64 redistributable
  (already documented in `README.md`). Options, pick one:
  1. Add a `LaunchCondition` + registry search so the MSI fails with a link
     when the redist is missing (simplest).
  2. Set `"include_msvcr": True` in `setup.py`'s `build_exe` options so the DLLs
     ship in both ZIP and MSI (self-contained, bigger payload).
  3. Wrap the MSI in a Burn bundle that installs `vc_redist.x64.exe` first
     (most robust, most work).
  Recommendation: (2) if a self-contained payload is acceptable, otherwise (1).
- **One component per file.** ~339 components is fine for MSI, but the
  generated database is verbose. No manual authoring needed thanks to `Files`.
- **ProductVersion upgrades** only trigger when the first three fields change
  (`1.4.3` → `1.4.3.0`); bumping only the MSI's 4th field will not upgrade.
  CodeBeagle only ever uses 3-part versions, so this is fine.
- **Per-machine install raises UAC.** If that is unwanted, set
  `Scope="perUser"` and install under `%LOCALAPPDATA%\Programs\CodeBeagle`
  (`LocalAppDataFolder`). Do **not** use `%LOCALAPPDATA%\CodeBeagle` — that is
  the user-data directory.
- **Unsigned MSI.** Users see a SmartScreen "Unknown publisher" prompt. Code
  signing is out of scope here but the WiX output can be signed later with
  `signtool`/`wix build -bindpath` steps.
- **Long paths / locked files.** Upgrading while CodeBeagle is running will need
  a reboot or will be blocked; consider `MajorUpgrade` + `RestartManager` (MSI
  already uses Restart Manager by default) or an `util:CloseApplication`.
- **Portable ZIP and MSI coexist.** Removing the ZIP copy does not uninstall the
  MSI and vice versa; that is intentional and should be documented.
- **`Files` semantics.** It only generates components/files (`File` and
  `Component` **attributes cannot be set** on harvested files). Anything needing
  custom authoring (e.g. a service) must be excluded from `<Files>` and
  authored by hand — not currently needed here.

## Open questions (resolved)

1. Per-machine (admin, `Program Files`) or per-user (no UAC,
   `LocalAppData\Programs`)? Plan assumes **per-machine**.
>>> Per machine is fine — implemented as `Scope="perMachine"`.
2. Desktop shortcut in addition to the Start Menu one? Plan assumes Start Menu only.
>>> Fine — Start Menu shortcut only.
3. Handle the VC++ runtime via option (1), (2) or (3) above?
>>> launch condition with link — implemented with a `RegistrySearch` for
>>> `HKLM\SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\x64` and a `Launch`
>>> condition pointing at https://aka.ms/vc14/vc_redist.x64.exe.
4. Should the MSI also set up `.cb`/file associations? Plan assumes none.
>>> No

## Generated GUIDs (do not change)

```
UpgradeCode            = 3D424583-B391-41DA-9C17-8D48F6D7F564
StartMenuShortcut GUID = 9C2CCE52-01BE-4F2B-879E-F341A550BFBF
InstallRegistry GUID   = 7F90E4FC-3FEF-4573-AA3D-CEEA996D5111
MainExecutable GUID    = 9AB5B23F-F503-4DD5-BFC0-C0D7FE68C415
```

## Build result / notes

```powershell
dotnet tool install --global wix --version 7.*
wix eula accept wix7                              # one-time (OSMF EULA, eulaId=wix7)
.\build-scripts\build-windows-msi.ps1
# -> Created build\CodeBeagle.Windows.1.4.3.msi
```

- Local build and CI both use **WiX 7** (`7.0.1` locally). WiX 6+ requires the
  one-time `wix eula accept wix7` before `wix build` works; the workflow runs it
  right after installing WiX (CI runners are ephemeral, so it runs every build).
  `build-windows-msi.ps1` prints this as a hint when `wix build` fails.
- `wix msi validate` reports one benign warning:
  `ICE60: The file ... is not a Font, and its version is not a companion file
  reference. It should have a language specified in the Language column.`
  This comes from a harvested file that carries a version resource but no
  language; it is harmless for install/uninstall. Suppress with `-sice:ICE60` if
  a clean CI log is wanted.
- Verified MSI properties: `ProductName=CodeBeagle`, `ProductVersion=1.4.3.0`,
  `Manufacturer=OTE`, `UpgradeCode={3D424583-B391-41DA-9C17-8D48F6D7F564}`,
  `ALLUSERS=1`, `ARPPRODUCTICON=CodeBeagle.ico`.
- Install/uninstall was **not** run (it writes to `Program Files` / the registry,
  outside the sandbox working folder). Run the checks in "Verification" on a
  test machine or VM.