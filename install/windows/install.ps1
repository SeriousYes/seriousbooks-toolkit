# SeriousBooks Toolkit installer for Windows.
# Run from Install-SeriousBooks.bat, which starts this script with
# -ExecutionPolicy Bypass (it does not change your computer's script policy).
# Safe to run more than once. Compatible with Windows PowerShell 5.1 and later.

[CmdletBinding()]
param(
    [ValidateSet('Install', 'Update', 'Uninstall')]
    [string]$Action = 'Install',
    [switch]$Update,
    [switch]$Uninstall,
    [switch]$NoPause
)

Set-StrictMode -Version 2
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
try {
    [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
} catch { Write-Verbose $_ }

if ($Uninstall) { $Action = 'Uninstall' }
elseif ($Update -and $Action -eq 'Install') { $Action = 'Update' }

# Functions read these from script scope (PowerShell 5.1-safe).
$script:NoPause = [bool]$NoPause
$script:Action = $Action

$ToolkitZip = 'https://github.com/SeriousYes/seriousbooks-toolkit/archive/refs/heads/master.zip'
$IconUrl = 'https://raw.githubusercontent.com/SeriousYes/seriousbooks-toolkit/master/install/windows/seriousbooks.ico'
# Last 3.12 Windows build published by python.org (later 3.12 releases are source-only).
$PythonVer = '3.12.10'
$script:Failed = $false
$script:HomeDir = $null
$script:ClosedGui = $false

function Write-Banner {
    param([string]$Title)
    Write-Host ''
    Write-Host ('  ' + $Title)
    Write-Host ('  ' + ('-' * $Title.Length))
    Write-Host ''
}

function Write-Step { param([string]$Message) Write-Host ''; Write-Host ("  > " + $Message) }
function Write-Ok   { param([string]$Message) Write-Host ("    " + $Message) }
function Write-Note { param([string]$Message) Write-Host ("    " + $Message) }

function Wait-AtEnd {
    if ($script:NoPause) { return }
    Write-Host ''
    try {
        cmd /c pause
    } catch {
        Write-Host 'Press Enter to close this window.'
        try { [void](Read-Host) } catch { Write-Verbose $_ }
    }
}

function Update-SessionPath {
    $machine = [Environment]::GetEnvironmentVariable('Path', 'Machine')
    $user = [Environment]::GetEnvironmentVariable('Path', 'User')
    if (-not $machine) { $machine = '' }
    if (-not $user) { $user = '' }
    $env:Path = ($user.TrimEnd(';') + ';' + $machine.TrimStart(';')).Trim(';')
}

function Test-PythonAt {
    param([string]$Exe)
    if ([string]::IsNullOrWhiteSpace($Exe)) { return $null }
    if (-not (Test-Path -LiteralPath $Exe)) { return $null }
    if ($Exe -match '\\WindowsApps\\') { return $null }
    $prev = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        $out = & $Exe -c "import sys; v=sys.version_info; assert v>=(3,10); print('%d.%d.%d' % v[:3]); print(sys.executable)" 2>$null
        if ($LASTEXITCODE -ne 0) { return $null }
        $lines = @($out | ForEach-Object { "$_".Trim() } | Where-Object { $_ })
        if ($lines.Count -lt 2) { return $null }
        if ($lines[1] -match 'WindowsApps') { return $null }
        if (-not (Test-Path -LiteralPath $lines[1])) { return $null }
        return @{ Exe = $lines[1]; Version = $lines[0] }
    } catch {
        return $null
    } finally {
        $ErrorActionPreference = $prev
    }
}

function Find-Python {
    Update-SessionPath
    $candidates = New-Object System.Collections.Generic.List[string]
    $py = Get-Command py -ErrorAction SilentlyContinue
    if ($py) {
        foreach ($arg in @('-3.13', '-3.12', '-3.11', '-3.10', '-3')) {
            $prev = $ErrorActionPreference
            $ErrorActionPreference = 'Continue'
            try {
                $exe = & $py.Source $arg -c "import sys; print(sys.executable)" 2>$null
                if ($LASTEXITCODE -eq 0 -and $exe) { [void]$candidates.Add(("" + $exe).Trim()) }
            } catch { Write-Verbose $_ }
            finally { $ErrorActionPreference = $prev }
        }
    }
    foreach ($name in @('python', 'python3')) {
        $cmd = Get-Command $name -ErrorAction SilentlyContinue
        if ($cmd -and $cmd.Source) { [void]$candidates.Add($cmd.Source) }
    }
    foreach ($v in @('314', '313', '312', '311', '310')) {
        [void]$candidates.Add((Join-Path $env:LOCALAPPDATA (Join-Path 'Programs\Python' (Join-Path ("Python$v") 'python.exe'))))
        [void]$candidates.Add((Join-Path $env:ProgramFiles (Join-Path ("Python$v") 'python.exe')))
        if (${env:ProgramFiles(x86)}) {
            [void]$candidates.Add((Join-Path ${env:ProgramFiles(x86)} (Join-Path ("Python$v") 'python.exe')))
        }
    }
    $seen = @{}
    foreach ($c in $candidates) {
        if ([string]::IsNullOrWhiteSpace($c)) { continue }
        if ($seen.ContainsKey($c)) { continue }
        $seen[$c] = $true
        $hit = Test-PythonAt $c
        if ($hit) { return $hit }
    }
    return $null
}

function Get-PythonInstallerUrl {
    $arch = $env:PROCESSOR_ARCHITECTURE
    if ($arch -eq 'ARM64') {
        return "https://www.python.org/ftp/python/$PythonVer/python-$PythonVer-arm64.exe"
    }
    return "https://www.python.org/ftp/python/$PythonVer/python-$PythonVer-amd64.exe"
}

function Install-Python {
    Write-Step 'Python 3.10 or newer is needed. Installing Python 3.12 for you (current user only, no admin prompt)...'
    $winget = Get-Command winget -ErrorAction SilentlyContinue
    if ($winget) {
        Write-Note 'Trying Windows'' package manager (winget)...'
        $prev = $ErrorActionPreference
        $ErrorActionPreference = 'Continue'
        try {
            & $winget.Source install -e --id Python.Python.3.12 --scope user --accept-package-agreements --accept-source-agreements --disable-interactivity
        } catch { Write-Verbose $_ }
        $ErrorActionPreference = $prev
        Start-Sleep -Seconds 2
        Update-SessionPath
        $hit = Find-Python
        if ($hit) { return $hit }
        Write-Note 'winget did not finish installing Python. Trying the official installer from python.org...'
    } else {
        Write-Note 'Downloading the official installer from python.org...'
    }

    $url = Get-PythonInstallerUrl
    $tmp = Join-Path $env:TEMP ("python-$PythonVer-installer.exe")
    Write-Note "Downloading $url"
    Invoke-WebRequest -UseBasicParsing -Uri $url -OutFile $tmp
    Write-Note 'Running the Python installer (this takes a minute)...'
    $p = Start-Process -FilePath $tmp -ArgumentList @(
        '/quiet',
        'InstallAllUsers=0',
        'PrependPath=1',
        'Include_pip=1',
        'Include_tcltk=1',
        'Include_test=0',
        'Shortcuts=0'
    ) -Wait -PassThru
    if ($p.ExitCode -ne 0) {
        throw @"
The Python installer finished with code $($p.ExitCode).
You can install Python 3.10 or newer yourself from https://www.python.org/downloads/
On the first screen, tick "Add python.exe to PATH", then run this installer again.
"@
    }
    Start-Sleep -Seconds 2
    Update-SessionPath
    $hit = Find-Python
    if (-not $hit) {
        throw 'Python was installed, but this window cannot see it yet. Close this window and double-click the installer again; it should continue from here.'
    }
    return $hit
}

function Get-HomeDir {
    if ($env:SERIOUSBOOKS_HOME) {
        return [System.IO.Path]::GetFullPath($env:SERIOUSBOOKS_HOME)
    }
    return (Join-Path $env:USERPROFILE 'seriousbooks')
}

function Get-VenvPython {
    param([string]$HomeDir)
    return (Join-Path $HomeDir (Join-Path '.venv' (Join-Path 'Scripts' 'python.exe')))
}

function Ensure-Venv {
    param([string]$HomeDir, [string]$PythonExe)
    $venvDir = Join-Path $HomeDir '.venv'
    $venvPy = Get-VenvPython $HomeDir
    if (Test-Path -LiteralPath $venvPy) {
        $ok = Test-PythonAt $venvPy
        if ($ok) { return $venvPy }
        Write-Note 'The existing toolkit program folder looks broken. Recreating it...'
        Remove-Item -LiteralPath $venvDir -Recurse -Force
    }
    Write-Step ("Setting up the toolkit in " + $HomeDir)
    if (-not (Test-Path -LiteralPath $HomeDir)) {
        New-Item -ItemType Directory -Path $HomeDir -Force | Out-Null
    }
    & $PythonExe -m venv $venvDir
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $venvPy)) {
        throw 'Could not set up the toolkit folder. Please try again, or ask for help and send a screenshot of this window.'
    }
    return $venvPy
}

function Stop-ToolkitProcesses {
    param([string]$HomeDir)
    # pip cannot replace seriousbooks-gui.exe / pythonw.exe while the app is open (WinError 32).
    $venvDir = Join-Path $HomeDir '.venv'
    if (-not (Test-Path -LiteralPath $venvDir)) { return }
    $venvPrefix = [System.IO.Path]::GetFullPath($venvDir).TrimEnd('\', '/') + '\'

    $ids = New-Object System.Collections.Generic.List[int]
    $prev = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        foreach ($p in @(Get-Process -ErrorAction SilentlyContinue)) {
            $path = $null
            try { $path = $p.Path } catch { $path = $null }
            if ($path -and $path.StartsWith($venvPrefix, [System.StringComparison]::OrdinalIgnoreCase)) {
                [void]$ids.Add($p.Id)
            }
        }
    } catch { Write-Verbose $_ }
    finally { $ErrorActionPreference = $prev }

    if ($ids.Count -eq 0) { return }

    Write-Step 'Closing SeriousBooks Toolkit so it can update...'
    $script:ClosedGui = $true
    foreach ($id in $ids) {
        try { Stop-Process -Id $id -Force -ErrorAction Stop } catch { Write-Verbose $_ }
    }
    Start-Sleep -Seconds 2
}

function Install-Toolkit {
    param([string]$VenvPython)
    Write-Step 'Installing the toolkit (this may take a minute)...'
    $prev = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        & $VenvPython -m pip install --upgrade pip
        if ($LASTEXITCODE -ne 0) {
            throw 'Could not update the installer tools (pip). Check your internet connection and try again.'
        }
        $pipOut = & $VenvPython -m pip install --upgrade $ToolkitZip 2>&1 | Out-String
        if ($LASTEXITCODE -ne 0) {
            if ($pipOut -match 'WinError 32|being used by another process') {
                throw 'Could not update because SeriousBooks Toolkit is still open. Close the app, then run Update again.'
            }
            throw 'Could not download and install the toolkit. Check your internet connection and try again. If the app is open, close it and retry.'
        }
    } finally {
        $ErrorActionPreference = $prev
    }
    Write-Ok 'The toolkit is installed.'
}

function Get-SeriousbooksExe {
    param([string]$HomeDir)
    return (Join-Path $HomeDir (Join-Path '.venv' (Join-Path 'Scripts' 'seriousbooks.exe')))
}

function Init-MasterFolder {
    param([string]$HomeDir)
    Write-Step 'Creating your shared master folder (author info, copyright, and so on)...'
    $sb = Get-SeriousbooksExe $HomeDir
    $master = Join-Path $HomeDir '_master'
    $prev = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    $ok = $false
    try {
        # Newer toolkit: "master init" with no path uses ~/seriousbooks/_master.
        & $sb master init
        if ($LASTEXITCODE -eq 0) { $ok = $true }
    } catch { Write-Verbose $_ }
    if (-not $ok) {
        try {
            & $sb master init $master
            if ($LASTEXITCODE -eq 0) { $ok = $true }
        } catch { Write-Verbose $_ }
    }
    $ErrorActionPreference = $prev
    if (-not $ok) {
        if (-not (Test-Path -LiteralPath $master)) {
            New-Item -ItemType Directory -Path $master -Force | Out-Null
        }
        Write-Note ("Created " + $master + " (you can add your author info there later).")
    } else {
        if (Test-Path -LiteralPath $master) {
            Write-Ok ("Ready: " + $master)
        } else {
            Write-Ok 'The shared master folder is ready.'
        }
    }
}

function Test-SamePath {
    param([string]$A, [string]$B)
    try {
        $fa = [System.IO.Path]::GetFullPath($A).TrimEnd([char[]]@('\','/'))
        $fb = [System.IO.Path]::GetFullPath($B).TrimEnd([char[]]@('\','/'))
        return [string]::Equals($fa, $fb, [System.StringComparison]::OrdinalIgnoreCase)
    } catch { return $false }
}

function Install-AppIcon {
    param([string]$HomeDir, [string]$VenvPython)
    $dest = Join-Path $HomeDir 'seriousbooks.ico'
    $local = $null
    if ($PSScriptRoot) {
        $candidate = Join-Path $PSScriptRoot 'seriousbooks.ico'
        if (Test-Path -LiteralPath $candidate) { $local = $candidate }
    }
    if ($local) {
        if (-not (Test-SamePath $local $dest)) {
            Copy-Item -LiteralPath $local -Destination $dest -Force
        }
        return $dest
    }
    $prev = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        Invoke-WebRequest -UseBasicParsing -Uri $IconUrl -OutFile $dest
        if ((Test-Path -LiteralPath $dest) -and ((Get-Item -LiteralPath $dest).Length -gt 100)) {
            $ErrorActionPreference = $prev
            return $dest
        }
    } catch { Write-Verbose $_ }
    $ErrorActionPreference = $prev
    try {
        & $VenvPython -c "from seriousbooks_toolkit.app_icon import write_icon; import sys; write_icon(sys.argv[1])" $dest
        if (Test-Path -LiteralPath $dest) { return $dest }
    } catch { Write-Verbose $_ }
    return $null
}

function Write-LaunchVbs {
    param([string]$HomeDir)
    $vbs = Join-Path $HomeDir 'launch-gui.vbs'
    $content = @"
' Launch the SeriousBooks Toolkit GUI without a console window.
Option Explicit
Dim sh, fso, here, gui, pyw
Set sh = CreateObject("Wscript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
here = fso.GetParentFolderName(WScript.ScriptFullName)
gui = here & "\.venv\Scripts\seriousbooks-gui.exe"
pyw = here & "\.venv\Scripts\pythonw.exe"
sh.CurrentDirectory = here
If fso.FileExists(gui) Then
  sh.Run """" & gui & """", 0, False
ElseIf fso.FileExists(pyw) Then
  sh.Run """" & pyw & """ -c ""from seriousbooks_toolkit.gui_launch import main; main()""", 0, False
Else
  MsgBox "The SeriousBooks Toolkit is not installed correctly. Please run the installer again.", 16, "SeriousBooks Toolkit"
End If
"@
    $utf8 = New-Object System.Text.UTF8Encoding $false
    [System.IO.File]::WriteAllText($vbs, $content, $utf8)
    return $vbs
}

function New-Shortcut {
    param(
        [string]$Path,
        [string]$Target,
        [string]$Arguments = '',
        [string]$WorkDir,
        [string]$Icon,
        [string]$Description,
        [int]$WindowStyle = 1
    )
    $folder = Split-Path -Parent $Path
    if (-not (Test-Path -LiteralPath $folder)) {
        New-Item -ItemType Directory -Path $folder -Force | Out-Null
    }
    $shell = New-Object -ComObject WScript.Shell
    $lnk = $shell.CreateShortcut($Path)
    $lnk.TargetPath = $Target
    $lnk.Arguments = $Arguments
    $lnk.WorkingDirectory = $WorkDir
    $lnk.WindowStyle = $WindowStyle
    $lnk.Description = $Description
    if ($Icon -and (Test-Path -LiteralPath $Icon)) {
        $lnk.IconLocation = $Icon
    }
    $lnk.Save()
}

function Install-Shortcuts {
    param([string]$HomeDir, [string]$IconPath)
    Write-Step 'Adding shortcuts to your Desktop and Start menu...'
    $copied = Join-Path $HomeDir 'install.ps1'
    if ($PSCommandPath -and -not (Test-SamePath $PSCommandPath $copied)) {
        Copy-Item -LiteralPath $PSCommandPath -Destination $copied -Force
    }
    $vbs = Write-LaunchVbs $HomeDir

    $guiExe = Join-Path $HomeDir (Join-Path '.venv' (Join-Path 'Scripts' 'seriousbooks-gui.exe'))
    $pythonw = Join-Path $HomeDir (Join-Path '.venv' (Join-Path 'Scripts' 'pythonw.exe'))
    $wscript = Join-Path $env:SystemRoot 'System32\wscript.exe'

    $guiTarget = $null
    $guiArgs = ''
    $guiStyle = 1
    if (Test-Path -LiteralPath $guiExe) {
        $guiTarget = $guiExe
        $guiArgs = ''
        $guiStyle = 1
    } elseif (Test-Path -LiteralPath $pythonw) {
        $guiTarget = $pythonw
        $guiArgs = '-c "from seriousbooks_toolkit.gui_launch import main; main()"'
        $guiStyle = 1
    } else {
        $guiTarget = $wscript
        $guiArgs = '"' + $vbs + '"'
        $guiStyle = 1
    }

    $desktop = [Environment]::GetFolderPath('Desktop')
    $startDir = Join-Path ([Environment]::GetFolderPath('StartMenu')) (Join-Path 'Programs' 'SeriousBooks Toolkit')
    $powershell = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
    if (-not (Test-Path -LiteralPath $powershell)) {
        $cmd = Get-Command powershell.exe -ErrorAction SilentlyContinue
        if ($cmd) { $powershell = $cmd.Source }
    }

    $desktopLnk = Join-Path $desktop 'SeriousBooks Toolkit.lnk'
    $startLnk = Join-Path $startDir 'SeriousBooks Toolkit.lnk'
    $updateLnk = Join-Path $startDir 'Update SeriousBooks Toolkit.lnk'
    $uninstallLnk = Join-Path $startDir 'Uninstall SeriousBooks Toolkit.lnk'

    New-Shortcut -Path $desktopLnk -Target $guiTarget -Arguments $guiArgs -WorkDir $HomeDir -Icon $IconPath -Description 'Open the SeriousBooks Toolkit' -WindowStyle $guiStyle
    New-Shortcut -Path $startLnk -Target $guiTarget -Arguments $guiArgs -WorkDir $HomeDir -Icon $IconPath -Description 'Open the SeriousBooks Toolkit' -WindowStyle $guiStyle
    New-Shortcut -Path $updateLnk -Target $powershell -Arguments ('-NoProfile -ExecutionPolicy Bypass -File "' + $copied + '" -Action Update') -WorkDir $HomeDir -Icon $IconPath -Description 'Update the SeriousBooks Toolkit' -WindowStyle 1
    New-Shortcut -Path $uninstallLnk -Target $powershell -Arguments ('-NoProfile -ExecutionPolicy Bypass -File "' + $copied + '" -Action Uninstall') -WorkDir $HomeDir -Icon $IconPath -Description 'Remove the SeriousBooks Toolkit program (keeps your books)' -WindowStyle 1
    Write-Ok 'Shortcuts are ready.'
}

function Test-JavaNote {
    Write-Step 'Checking for Java (optional; used to double-check EPUBs)...'
    $prev = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    $found = $false
    try {
        $cmd = Get-Command java -ErrorAction SilentlyContinue
        if ($cmd) {
            & java -version *> $null
            if ($LASTEXITCODE -eq 0) { $found = $true }
        }
    } catch { Write-Verbose $_ }
    $ErrorActionPreference = $prev
    if ($found) {
        Write-Ok 'Java is installed. You can use the optional EPUB checker.'
    } else {
        Write-Note 'Java was not found. That is fine. If you later want the toolkit to double-check EPUBs with epubcheck, install Java 11 or newer from https://adoptium.net and you are done. You do not need to run this installer again for that.'
    }
}

function Uninstall-Toolkit {
    $HomeDir = Get-HomeDir
    $desktop = [Environment]::GetFolderPath('Desktop')
    $startDir = Join-Path ([Environment]::GetFolderPath('StartMenu')) (Join-Path 'Programs' 'SeriousBooks Toolkit')
    Write-Banner 'Uninstall SeriousBooks Toolkit'
    Write-Host '  This removes the toolkit program and its shortcuts.'
    Write-Host '  Your books and your master folder (author info, copyright,'
    Write-Host '  Also By) will NOT be deleted.'
    Write-Host ''
    Write-Host ('  Program folder: ' + (Join-Path $HomeDir '.venv'))
    Write-Host ''
    if ($script:NoPause) {
        throw 'Uninstall needs a confirmation. Run it from the Start menu and type YES.'
    }
    Write-Host '  Type YES and press Enter to uninstall, or press Enter to cancel.'
    $ans = Read-Host ' '
    if ($ans -ne 'YES') {
        Write-Host ''
        Write-Host '  Nothing was changed.'
        return
    }
    $remove = @(
        (Join-Path $HomeDir '.venv'),
        (Join-Path $HomeDir 'install.ps1'),
        (Join-Path $HomeDir 'seriousbooks.ico'),
        (Join-Path $HomeDir 'launch-gui.vbs'),
        (Join-Path $desktop 'SeriousBooks Toolkit.lnk')
    )
    foreach ($p in $remove) {
        if (Test-Path -LiteralPath $p) {
            Remove-Item -LiteralPath $p -Recurse -Force
            Write-Ok ("Removed " + $p)
        }
    }
    if (Test-Path -LiteralPath $startDir) {
        Remove-Item -LiteralPath $startDir -Recurse -Force
        Write-Ok ("Removed " + $startDir)
    }
    Write-Host ''
    Write-Host '  The program is removed. Your books and _master folder were left alone.'
    if (Test-Path -LiteralPath $HomeDir) {
        Write-Host ('  They are still in: ' + $HomeDir)
    }
}

function Install-Or-Update {
    param([string]$Kind)
    if ($Kind -eq 'Update') {
        Write-Banner 'Update SeriousBooks Toolkit'
        Write-Host '  This will download the latest toolkit and refresh your shortcuts.'
        Write-Host '  Your books and master folder will not be touched.'
    } else {
        Write-Banner 'SeriousBooks Toolkit installer'
        Write-Host '  This sets up the toolkit on this computer.'
        Write-Host '  You can close this window to cancel.'
    }

    $HomeDir = Get-HomeDir
    $script:HomeDir = $HomeDir
    if (-not (Test-Path -LiteralPath $HomeDir)) {
        New-Item -ItemType Directory -Path $HomeDir -Force | Out-Null
    }

    Write-Step 'Checking for Python...'
    $py = Find-Python
    if (-not $py) {
        $py = Install-Python
    }
    Write-Ok ("Found Python " + $py.Version)

    Stop-ToolkitProcesses -HomeDir $HomeDir
    $venvPy = Ensure-Venv -HomeDir $HomeDir -PythonExe $py.Exe
    Install-Toolkit -VenvPython $venvPy
    Init-MasterFolder -HomeDir $HomeDir
    $icon = Install-AppIcon -HomeDir $HomeDir -VenvPython $venvPy
    Install-Shortcuts -HomeDir $HomeDir -IconPath $icon
    Test-JavaNote

    $master = Join-Path $HomeDir '_master'
    Write-Host ''
    Write-Host '  All set!'
    Write-Host ''
    Write-Host ('  The toolkit is ready in:')
    Write-Host ('    ' + $HomeDir)
    Write-Host ''
    Write-Host '  A shortcut called "SeriousBooks Toolkit" is on your Desktop'
    Write-Host '  and in the Start menu. Double-click it to open the toolkit'
    Write-Host '  in your browser.'
    Write-Host ''
    if (Test-Path -LiteralPath $master) {
        Write-Host '  Your shared master folder (author info, copyright, and so on) is:'
        Write-Host ('    ' + $master)
        Write-Host ''
    }
    Write-Host '  To update later, open the Start menu and choose'
    Write-Host '  "Update SeriousBooks Toolkit".'

    if (($Kind -eq 'Update') -or $script:ClosedGui) {
        Start-ToolkitGui -HomeDir $HomeDir
    }
}

function Start-ToolkitGui {
    param([string]$HomeDir)
    $vbs = Join-Path $HomeDir 'launch-gui.vbs'
    $guiExe = Join-Path $HomeDir (Join-Path '.venv' (Join-Path 'Scripts' 'seriousbooks-gui.exe'))
    $wscript = Join-Path $env:SystemRoot 'System32\wscript.exe'
    Write-Step 'Opening SeriousBooks Toolkit...'
    $prev = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        if (Test-Path -LiteralPath $vbs) {
            Start-Process -FilePath $wscript -ArgumentList ('"' + $vbs + '"') -WorkingDirectory $HomeDir | Out-Null
        } elseif (Test-Path -LiteralPath $guiExe) {
            Start-Process -FilePath $guiExe -WorkingDirectory $HomeDir | Out-Null
        } else {
            Write-Note 'The toolkit was updated. Open the SeriousBooks Toolkit shortcut to start it.'
            return
        }
        Write-Ok 'The toolkit is opening in your browser.'
    } catch {
        Write-Note 'The toolkit was updated. Open the SeriousBooks Toolkit shortcut to start it.'
    } finally {
        $ErrorActionPreference = $prev
    }
}

try {
    if ($Action -eq 'Uninstall') {
        Uninstall-Toolkit
    } else {
        Install-Or-Update -Kind $Action
    }
} catch {
    $script:Failed = $true
    Write-Host ''
    Write-Host '  Something went wrong.'
    Write-Host ''
    if ($_.Exception -and $_.Exception.Message) {
        Write-Host ('  ' + $_.Exception.Message)
    } else {
        Write-Host ('  ' + $_)
    }
    Write-Host ''
    Write-Host '  Nothing else will be changed. You can run this installer again at any time.'
    $errText = ''
    if ($_.Exception -and $_.Exception.Message) { $errText = $_.Exception.Message } else { $errText = "$_" }
    if ($errText -match 'still open|WinError 32|being used by another process' -or $script:ClosedGui) {
        Write-Host '  If SeriousBooks Toolkit is still open, close it and run Update again.'
    }
    Write-Host '  If you need help, send a screenshot of this window.'
}

Wait-AtEnd
if ($script:Failed) { exit 1 }
exit 0
