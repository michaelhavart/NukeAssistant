@echo off
setlocal
rem ===========================================================================
rem  NukeAssistant setup for Claude Code. Nothing is downloaded or installed.
rem
rem  Double-click: opens a small window to pick the Nuke and what to set up:
rem
rem   * Claude Code - the "nuke" server in .mcp.json next to this .bat, run
rem                   with the chosen Nuke's own python.exe (Nuke 15+)
rem   * Nuke bridge - one nuke.pluginAddPath(...) line in ~/.nuke/init.py, so
rem                   the Nuke you open yourself starts the bridge
rem
rem  The work is done by install.py, which also runs without the window:
rem
rem   install.bat --plugin | --no-plugin   newest Nuke 15+ in Program Files
rem   install.bat "D:\Apps\Nuke16.0v2"     a Nuke somewhere else
rem   install.bat --uninstall
rem ===========================================================================

set "NA_DIR=%~dp0"
if not "%~1"=="" goto :cli

powershell -NoProfile -ExecutionPolicy Bypass -STA -Command "$m='#PS'+'START'; $s=Get-Content -Raw -LiteralPath '%~f0'; Invoke-Expression ($s.Substring($s.IndexOf($m)+$m.Length))"
set "RC=%ERRORLEVEL%"
endlocal & exit /b %RC%

:cli
rem install.py needs Python 3.10+: Nuke 15+ ships one. Prefer the Nuke given as
rem argument, then the ones in Program Files, then a Python on PATH.
set "PY="
set "CHECK=import sys; sys.exit(sys.version_info[:2] < (3, 10))"
if exist "%~1\python.exe" (
    set "PY=%~1\python.exe"
) else if exist "%~dp1python.exe" (
    set "PY=%~dp1python.exe"
)
if not defined PY (
    for /d %%D in ("%ProgramFiles%\Nuke*") do (
        if exist "%%D\python.exe" (
            "%%D\python.exe" -c "%CHECK%" >nul 2>&1 && set "PY=%%D\python.exe"
        )
    )
)
if not defined PY (
    for %%P in (py python) do (
        if not defined PY (
            %%P -c "%CHECK%" >nul 2>&1 && set "PY=%%P"
        )
    )
)
if not defined PY (
    echo Could not find Nuke 15 or newer.
    echo Run it with your Nuke folder:  install.bat "D:\Apps\Nuke16.0v2"
    endlocal & exit /b 1
)
"%PY%" "%NA_DIR%install.py" %*
set "RC=%ERRORLEVEL%"
endlocal & exit /b %RC%

#PSSTART
$ErrorActionPreference = 'Stop'

# ===========================================================================
#  Native helpers
# ===========================================================================
$consoleHidden = $false
try {
    Add-Type -Name Win -Namespace Native -MemberDefinition @'
[DllImport("kernel32.dll")] public static extern System.IntPtr GetConsoleWindow();
[DllImport("user32.dll")] public static extern bool ShowWindow(System.IntPtr hWnd, int nCmdShow);
[DllImport("dwmapi.dll")] public static extern int DwmSetWindowAttribute(System.IntPtr hwnd, int attr, ref int val, int size);
'@
    $hwnd = [Native.Win]::GetConsoleWindow()
    if ($hwnd -ne [System.IntPtr]::Zero) { [void][Native.Win]::ShowWindow($hwnd, 0); $consoleHidden = $true }
} catch { }

function Restore-Console {
    if ($script:consoleHidden) {
        try { [void][Native.Win]::ShowWindow([Native.Win]::GetConsoleWindow(), 5) } catch { }
    }
}

try {

Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
[System.Windows.Forms.Application]::EnableVisualStyles()

# ===========================================================================
#  Theme - follows HKCU ... \Themes\Personalize\AppsUseLightTheme
# ===========================================================================
$darkMode = $false
try {
    $v = (Get-ItemProperty -LiteralPath 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize' `
                           -Name 'AppsUseLightTheme' -ErrorAction Stop).AppsUseLightTheme
    $darkMode = ($v -eq 0)
} catch { }

function C { param([string]$Hex) [System.Drawing.ColorTranslator]::FromHtml($Hex) }

if ($darkMode) {
    $T = @{
        Form   = C '#1F1F1F'; Panel  = C '#2A2A2A'; Field  = C '#181818'
        Text   = C '#E8E8E8'; Sub    = C '#9B9B9B'; Border = C '#5A5A5A'
        Button = C '#333333'; BtnHov = C '#3E3E3E'
        Head   = C '#6FB8FF'; Ok     = C '#6FD08C'; Warn   = C '#E0A458'; Err = C '#FF7B72'
    }
} else {
    $T = @{
        Form   = C '#F0F0F0'; Panel  = C '#FAFAFA'; Field  = C '#FFFFFF'
        Text   = C '#1A1A1A'; Sub    = C '#666666'; Border = C '#8A8A8A'
        Button = C '#E1E1E1'; BtnHov = C '#D0D0D0'
        Head   = C '#0B4F9E'; Ok     = C '#1E7A34'; Warn   = C '#9A5B00'; Err = C '#B3261E'
    }
}

function Style-Button {
    param([System.Windows.Forms.Button]$B)
    $B.FlatStyle = 'Flat'
    $B.BackColor = $T.Button
    $B.ForeColor = $T.Text
    $B.FlatAppearance.BorderColor        = $T.Border
    $B.FlatAppearance.MouseOverBackColor = $T.BtnHov
}

# ===========================================================================
#  Paths - everything is relative to the folder holding this .bat
# ===========================================================================
$BatDir    = $env:NA_DIR.TrimEnd('\')
$InstallPy = Join-Path $BatDir 'install.py'
$McpJson   = Join-Path $BatDir '.mcp.json'
$InitPy    = Join-Path $env:USERPROFILE '.nuke\init.py'
$Marker    = '# NukeAssistant MCP bridge'

# ===========================================================================
#  Nuke installs: Nuke 15+ ships Python 3.10, which the MCP server needs
# ===========================================================================
function Get-NukeInfo {
    param([string]$Folder)
    $folder = $Folder.TrimEnd('\')
    $py = Join-Path $folder 'python.exe'
    if (-not (Test-Path -LiteralPath $py -PathType Leaf)) { return $null }
    $exe = Get-ChildItem -LiteralPath $folder -File -Filter 'Nuke*.exe' -ErrorAction SilentlyContinue |
           Where-Object { $_.Name -match '^Nuke\d+\.\d+\.exe$' } | Select-Object -First 1
    $name = Split-Path $folder -Leaf
    $ver = [version]'0.0.0'
    if ($name -match 'Nuke(\d+)\.(\d+)v(\d+)') { $ver = [version]"$($Matches[1]).$($Matches[2]).$($Matches[3])" }
    @{ Folder = $folder; Name = $name; Python = $py; Version = $ver
       Exe = $(if ($exe) { $exe.FullName } else { $null }) }
}

function Find-Nukes {
    $found = @()
    foreach ($d in @(Get-ChildItem -LiteralPath $env:ProgramFiles -Directory -Filter 'Nuke*' -ErrorAction SilentlyContinue)) {
        $info = Get-NukeInfo $d.FullName
        if ($info -and $info.Version.Major -ge 15) { $found += $info }
    }
    @($found | Sort-Object { $_.Version } -Descending)
}

function Norm { param([string]$P) if ($P) { ($P -replace '\\', '/').TrimEnd('/').ToLowerInvariant() } else { '' } }

# ===========================================================================
#  Current state
# ===========================================================================
function Get-McpServer {
    if (-not (Test-Path -LiteralPath $McpJson -PathType Leaf)) { return $null }
    try {
        $j = Get-Content -Raw -Encoding UTF8 -LiteralPath $McpJson | ConvertFrom-Json
        if ($j.mcpServers -and $j.mcpServers.nuke) { return $j.mcpServers.nuke }
    } catch { }
    $null
}

function Get-PluginLine {
    if (-not (Test-Path -LiteralPath $InitPy -PathType Leaf)) { return $null }
    $line = Get-Content -Encoding UTF8 -LiteralPath $InitPy | Where-Object { $_ -like "*$Marker*" } | Select-Object -First 1
    if ($line -and $line -match 'pluginAddPath\(r?"([^"]+)"') { return $Matches[1] }
    $line
}

# ===========================================================================
#  Logging helper - roles instead of raw colors, so both themes stay readable
# ===========================================================================
function Write-Log {
    param([string]$Text, [ValidateSet('Text','Sub','Head','Ok','Warn','Err')][string]$Role = 'Text')
    $script:logBox.SelectionStart  = $script:logBox.TextLength
    $script:logBox.SelectionLength = 0
    $script:logBox.SelectionColor  = $T[$Role]
    $script:logBox.AppendText($Text + "`r`n")
    $script:logBox.SelectionColor  = $T.Text
    $script:logBox.ScrollToCaret()
    $script:logBox.Refresh()
}

# ===========================================================================
#  install.py runner - a Process rather than "& python 2>&1", so stderr
#  doesn't turn into PowerShell errors and no console window flashes
# ===========================================================================
function Invoke-Installer {
    param([string]$Python, [string[]]$Arguments)
    $quoted = @($InstallPy) + $Arguments | ForEach-Object { '"' + $_ + '"' }
    $shown = $Arguments | ForEach-Object { if ($_ -match ' ') { '"' + $_ + '"' } else { $_ } }
    Write-Log ("> " + (Split-Path $Python -Leaf) + " install.py " + ($shown -join ' ')) 'Sub'
    try {
        $psi = New-Object System.Diagnostics.ProcessStartInfo
        $psi.FileName               = $Python
        $psi.Arguments              = $quoted -join ' '
        $psi.WorkingDirectory       = $BatDir
        $psi.UseShellExecute        = $false
        $psi.CreateNoWindow         = $true
        $psi.RedirectStandardOutput = $true
        $psi.RedirectStandardError  = $true
        $psi.RedirectStandardInput  = $true
        $psi.StandardOutputEncoding = [System.Text.Encoding]::UTF8
        $psi.StandardErrorEncoding  = [System.Text.Encoding]::UTF8
        $psi.EnvironmentVariables['PYTHONIOENCODING'] = 'utf-8'
        $p = [System.Diagnostics.Process]::Start($psi)
        $p.StandardInput.Close()
        $errTask = $p.StandardError.ReadToEndAsync()
        $out = $p.StandardOutput.ReadToEnd()
        $p.WaitForExit()
        $err = $errTask.Result
    } catch {
        Write-Log "  FAILED to run $Python : $($_.Exception.Message)" 'Err'
        return $false
    }
    foreach ($line in ($out -split "`r?`n")) {
        if ($line -eq '') { continue }
        $role = 'Text'
        if ($line -match '^(Wrote|Added|Removed|Done|Uninstall done)') { $role = 'Ok' }
        elseif ($line -match '^\s|^Using|^\(') { $role = 'Sub' }
        Write-Log $line $role
    }
    foreach ($line in ($err -split "`r?`n")) { if ($line -ne '') { Write-Log $line 'Err' } }
    return ($p.ExitCode -eq 0)
}

# ===========================================================================
#  UI
# ===========================================================================
$form                 = New-Object System.Windows.Forms.Form
$form.Text            = 'NukeAssistant setup'
$form.ClientSize      = New-Object System.Drawing.Size(560, 520)
$form.StartPosition   = 'CenterScreen'
$form.FormBorderStyle = 'Sizable'
$form.MaximizeBox     = $true
$form.MinimumSize     = $form.Size
$form.Font            = New-Object System.Drawing.Font('Segoe UI', 9)
$form.BackColor       = $T.Form
$form.ForeColor       = $T.Text

if ($darkMode) {
    # dark title bar (Windows 10 20H1+ / 11); ignored elsewhere
    $form.Add_HandleCreated({
        try { $on = 1; [void][Native.Win]::DwmSetWindowAttribute($form.Handle, 20, [ref]$on, 4) } catch { }
    })
}

function New-Label {
    param([string]$Text, [int]$X, [int]$Y, [int]$W, [int]$H = 18, [string]$Role = 'Text')
    $l = New-Object System.Windows.Forms.Label
    $l.Text = $Text
    $l.Location = New-Object System.Drawing.Point($X, $Y)
    $l.Size = New-Object System.Drawing.Size($W, $H)
    $l.ForeColor = $T[$Role]
    $l.BackColor = [System.Drawing.Color]::Transparent
    $l.AutoEllipsis = $true
    $l.Anchor = 'Top, Left, Right'
    $l
}

function New-Panel {
    param([string]$Title, [int]$Y, [int]$H)
    $p           = New-Object System.Windows.Forms.Panel
    $p.Location  = New-Object System.Drawing.Point(15, $Y)
    $p.Size      = New-Object System.Drawing.Size(530, $H)
    $p.BackColor = $T.Panel
    $p.Anchor    = 'Top, Left, Right'
    $hdr = New-Label $Title 12 8 300 16 'Sub'
    $hdr.Font = New-Object System.Drawing.Font('Segoe UI', 8, [System.Drawing.FontStyle]::Bold)
    $p.Controls.Add($hdr)
    $form.Controls.Add($p)
    $p
}

function New-Check {
    param([System.Windows.Forms.Panel]$Panel, [string]$Text, [int]$Y)
    $cb           = New-Object System.Windows.Forms.CheckBox
    $cb.Text      = $Text
    $cb.Location  = New-Object System.Drawing.Point(12, $Y)
    $cb.Size      = New-Object System.Drawing.Size(506, 22)
    $cb.Checked   = $true
    $cb.ForeColor = $T.Text
    $cb.BackColor = [System.Drawing.Color]::Transparent
    $cb.Anchor    = 'Top, Left, Right'
    $Panel.Controls.Add($cb)
    $cb
}

$form.Controls.Add((New-Label 'Set up NukeAssistant for Claude Code. Nothing is downloaded or installed.' 15 12 530))

# --- Nuke ---------------------------------------------------------------------
$nukePanel = New-Panel 'NUKE (15 OR NEWER)' 38 84

$combo               = New-Object System.Windows.Forms.ComboBox
$combo.DropDownStyle = 'DropDownList'
$combo.Location      = New-Object System.Drawing.Point(12, 30)
$combo.Size          = New-Object System.Drawing.Size(400, 24)
$combo.FlatStyle     = 'Flat'
$combo.BackColor     = $T.Field
$combo.ForeColor     = $T.Text
$combo.Anchor        = 'Top, Left, Right'
$nukePanel.Controls.Add($combo)

$btnBrowse          = New-Object System.Windows.Forms.Button
$btnBrowse.Text     = 'Browse...'
$btnBrowse.Location = New-Object System.Drawing.Point(420, 29)
$btnBrowse.Size     = New-Object System.Drawing.Size(98, 26)
$btnBrowse.Anchor   = 'Top, Right'
Style-Button $btnBrowse
$nukePanel.Controls.Add($btnBrowse)

$nukeSub = New-Label '' 12 60 506 16 'Sub'
$nukePanel.Controls.Add($nukeSub)

# --- what to set up -------------------------------------------------------------
$setupPanel = New-Panel 'SET UP' 130 128

$cbMcp  = New-Check $setupPanel 'Claude Code: register the "nuke" server in .mcp.json' 30
$mcpSub = New-Label '' 32 52 486 16 'Sub'
$setupPanel.Controls.Add($mcpSub)

$cbPlugin  = New-Check $setupPanel 'Load the bridge in the Nuke you open yourself (~/.nuke/init.py)' 76
$pluginSub = New-Label '' 32 98 486 16 'Sub'
$setupPanel.Controls.Add($pluginSub)

$form.Controls.Add((New-Label 'Afterwards: restart Nuke, and in Claude Code run /mcp or reload the window.' `
                    15 266 530 18 'Warn'))

# --- console -----------------------------------------------------------------
$conBar           = New-Object System.Windows.Forms.Panel
$conBar.Location  = New-Object System.Drawing.Point(15, 292)
$conBar.Size      = New-Object System.Drawing.Size(530, 22)
$conBar.BackColor = $T.Panel
$conBar.Anchor    = 'Top, Left, Right'
$form.Controls.Add($conBar)

$conTitle = New-Label 'CONSOLE OUTPUT' 8 4 300 15 'Sub'
$conTitle.Font = New-Object System.Drawing.Font('Consolas', 8, [System.Drawing.FontStyle]::Bold)
$conBar.Controls.Add($conTitle)

$script:logBox             = New-Object System.Windows.Forms.RichTextBox
$script:logBox.Location    = New-Object System.Drawing.Point(15, 314)
$script:logBox.Size        = New-Object System.Drawing.Size(530, 158)
$script:logBox.ReadOnly    = $true
$script:logBox.BorderStyle = 'None'
$script:logBox.BackColor   = $T.Field
$script:logBox.ForeColor   = $T.Text
$script:logBox.Font        = New-Object System.Drawing.Font('Consolas', 9)
$script:logBox.Anchor      = 'Top, Bottom, Left, Right'
$form.Controls.Add($script:logBox)

# --- buttons ------------------------------------------------------------------
function New-Button {
    param([string]$Text, [int]$X, [string]$Anchor)
    $b          = New-Object System.Windows.Forms.Button
    $b.Text     = $Text
    $b.Location = New-Object System.Drawing.Point($X, 482)
    $b.Size     = New-Object System.Drawing.Size(100, 30)
    $b.Anchor   = $Anchor
    Style-Button $b
    $form.Controls.Add($b)
    $b
}
$btnUninstall = New-Button 'Uninstall' 15  'Bottom, Left'
$btnRun       = New-Button 'Install'   340 'Bottom, Right'
$btnClose     = New-Button 'Close'     445 'Bottom, Right'
$form.AcceptButton = $btnRun
$form.CancelButton = $btnClose

# ===========================================================================
#  Behaviour
# ===========================================================================
$script:nukes = @(Find-Nukes)

function Add-NukeChoice {
    param([hashtable]$Info)
    foreach ($n in $script:nukes) { if ((Norm $n.Folder) -eq (Norm $Info.Folder)) { return [array]::IndexOf($script:nukes, $n) } }
    $script:nukes += $Info
    [void]$combo.Items.Add("$($Info.Name)    $($Info.Folder)")
    return $script:nukes.Count - 1
}

function Get-SelectedNuke {
    if ($combo.SelectedIndex -lt 0) { return $null }
    $script:nukes[$combo.SelectedIndex]
}

function Update-State {
    $server = Get-McpServer
    if ($server) {
        $mcpSub.Text = "now: $($server.command)"
        $mcpSub.ForeColor = $T.Sub
        $here = Norm (Join-Path $BatDir 'nuke_mcp_server.py')
        if ($server.args -and (Norm $server.args[0]) -ne $here) {
            $mcpSub.Text = "now: points at another folder: $($server.args[0])"
            $mcpSub.ForeColor = $T.Warn
        }
    } else {
        $mcpSub.Text = 'now: not set - Claude Code will not see NukeAssistant'
        $mcpSub.ForeColor = $T.Warn
    }

    $plugin = Get-PluginLine
    if ($plugin) {
        $pluginSub.Text = "now: loaded from $plugin"
        $pluginSub.ForeColor = $T.Sub
        if ((Norm $plugin) -ne (Norm (Join-Path $BatDir 'nuke_plugin'))) { $pluginSub.ForeColor = $T.Warn }
    } else {
        $pluginSub.Text = 'now: not loaded - not needed if Claude only uses Nukes it starts itself'
        $pluginSub.ForeColor = $T.Sub
    }
    return $server
}

function Update-NukeSub {
    $n = Get-SelectedNuke
    if ($n) {
        $nukeSub.Text = "python: $($n.Python)"
        $nukeSub.ForeColor = $T.Sub
    } else {
        $nukeSub.Text = 'No Nuke 15+ found in Program Files - use Browse...'
        $nukeSub.ForeColor = $T.Err
    }
}

foreach ($n in $script:nukes) { [void]$combo.Items.Add("$($n.Name)    $($n.Folder)") }

# preselect the Nuke .mcp.json already uses, else the newest
$current = Update-State
$sel = 0
if ($current -and $current.command) {
    $info = Get-NukeInfo (Split-Path ($current.command -replace '/', '\') -Parent)
    if ($info) { $sel = Add-NukeChoice $info }
}
if ($combo.Items.Count -gt 0) { $combo.SelectedIndex = $sel }
Update-NukeSub

# the window icon is the chosen Nuke's own
foreach ($n in @(Get-SelectedNuke) + $script:nukes) {
    if ($n -and $n.Exe) {
        try { $form.Icon = [System.Drawing.Icon]::ExtractAssociatedIcon($n.Exe); break } catch { }
    }
}

$combo.Add_SelectedIndexChanged({ Update-NukeSub })

$btnBrowse.Add_Click({
    $dlg = New-Object System.Windows.Forms.FolderBrowserDialog
    $dlg.Description = 'Nuke installation folder (the one holding Nuke*.exe and python.exe)'
    $dlg.ShowNewFolderButton = $false
    $n = Get-SelectedNuke
    if ($n) { $dlg.SelectedPath = $n.Folder }
    if ($dlg.ShowDialog($form) -ne [System.Windows.Forms.DialogResult]::OK) { return }
    $info = Get-NukeInfo $dlg.SelectedPath
    if (-not $info) {
        [void][System.Windows.Forms.MessageBox]::Show("No python.exe in:`r`n$($dlg.SelectedPath)`r`n`r`nPick the Nuke installation folder (Nuke 15 or newer).",
            'Not a Nuke folder', [System.Windows.Forms.MessageBoxButtons]::OK, [System.Windows.Forms.MessageBoxIcon]::Warning)
        return
    }
    $combo.SelectedIndex = Add-NukeChoice $info
})

function Set-Busy { param([bool]$Busy)
    foreach ($b in $btnRun, $btnUninstall, $btnBrowse, $combo) { $b.Enabled = -not $Busy }
    $form.Cursor = $(if ($Busy) { [System.Windows.Forms.Cursors]::WaitCursor } else { [System.Windows.Forms.Cursors]::Default })
}

$btnRun.Add_Click({
    if (-not ($cbMcp.Checked -or $cbPlugin.Checked)) {
        [void][System.Windows.Forms.MessageBox]::Show('Select at least one thing to set up.', 'Nothing selected',
            [System.Windows.Forms.MessageBoxButtons]::OK, [System.Windows.Forms.MessageBoxIcon]::Information)
        return
    }
    $n = Get-SelectedNuke
    if (-not $n) {
        [void][System.Windows.Forms.MessageBox]::Show('Pick a Nuke 15+ installation first (Browse...).', 'No Nuke',
            [System.Windows.Forms.MessageBoxButtons]::OK, [System.Windows.Forms.MessageBoxIcon]::Information)
        return
    }
    Set-Busy $true
    $script:logBox.Clear()
    $arguments = @($n.Folder)
    if (-not $cbMcp.Checked) { $arguments += '--no-mcp' }
    $arguments += $(if ($cbPlugin.Checked) { '--plugin' } else { '--no-plugin' })
    $ok = Invoke-Installer $n.Python $arguments
    if (-not $ok) { Write-Log 'Finished with errors.' 'Err' }
    [void](Update-State)
    Set-Busy $false
})

$btnUninstall.Add_Click({
    if (-not ($cbMcp.Checked -or $cbPlugin.Checked)) {
        [void][System.Windows.Forms.MessageBox]::Show('Select at least one thing to remove.', 'Nothing selected',
            [System.Windows.Forms.MessageBoxButtons]::OK, [System.Windows.Forms.MessageBoxIcon]::Information)
        return
    }
    $python = $null
    foreach ($n in @(Get-SelectedNuke) + $script:nukes) { if ($n) { $python = $n.Python; break } }
    if (-not $python) {
        [void][System.Windows.Forms.MessageBox]::Show('Pick a Nuke 15+ installation first (Browse...): its Python runs the uninstall.', 'No Nuke',
            [System.Windows.Forms.MessageBoxButtons]::OK, [System.Windows.Forms.MessageBoxIcon]::Information)
        return
    }
    $names = @()
    if ($cbMcp.Checked)    { $names += 'the "nuke" server from .mcp.json' }
    if ($cbPlugin.Checked) { $names += 'the bridge line from ~/.nuke/init.py' }
    $answer = [System.Windows.Forms.MessageBox]::Show(
        "Remove:`r`n`r`n  - " + ($names -join "`r`n  - ") + "`r`n`r`nEverything else in those files is kept.",
        'Confirm uninstall',
        [System.Windows.Forms.MessageBoxButtons]::YesNo,
        [System.Windows.Forms.MessageBoxIcon]::Warning)
    if ($answer -ne [System.Windows.Forms.DialogResult]::Yes) { return }

    Set-Busy $true
    $script:logBox.Clear()
    $arguments = @('--uninstall')
    if (-not $cbMcp.Checked)    { $arguments += '--no-mcp' }
    if (-not $cbPlugin.Checked) { $arguments += '--no-plugin' }
    $ok = Invoke-Installer $python $arguments
    if (-not $ok) { Write-Log 'Finished with errors.' 'Err' }
    [void](Update-State)
    Set-Busy $false
})

$btnClose.Add_Click({ $form.Close() })

[void]$form.ShowDialog()
$form.Dispose()
exit 0

}
catch {
    Restore-Console
    Write-Host "FATAL: $($_.Exception.Message)" -ForegroundColor Red
    Write-Host $_.ScriptStackTrace
    Write-Host ''
    Read-Host 'Press Enter to close'
    exit 1
}
