<#
.SYNOPSIS
    Read-only Siemens TIA Portal V18 Openness inspector & SimaticML XML exporter.

.DESCRIPTION
    Runs in Windows PowerShell 5.1 (.NET Framework 4.8) on a PC with TIA Portal V18
    and TIA Portal Openness V18 installed (user must belong to the "Siemens TIA Openness"
    Windows group). Supports:
      - .zap18 archives (retrieved headlessly into a temp folder, compiled in-memory if needed)
      - Unarchived .ap18 project files or project folders (opened read-only without saving)
      - -Attach to an already-open TIA Portal V18 session
    Writes summary.txt, a detailed export.log, and exports:
      - PLC Software (blocks, tag tables, UDTs, Technology Objects)
      - WinCC Comfort/Advanced HMI Software (screens, templates, popups, HMI tag tables,
        connections, VB scripts, text lists)
    Never modifies, saves, or downloads to a PLC or HMI.
#>

[CmdletBinding()]
param(
    [Alias("ProjectPath")]
    [string]$ZapPath = "",
    [switch]$Attach,
    [string]$OutDir = ".\tia_export",
    [string]$PublicApiPath = "C:\Program Files\Siemens\Automation\Portal V18\PublicAPI\V18\Siemens.Engineering.dll"
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$resolvedOut = [System.IO.Path]::GetFullPath($OutDir)
New-Item -ItemType Directory -Path $resolvedOut -Force | Out-Null
$script:LogFile = Join-Path $resolvedOut "export.log"

function Write-Log {
    param(
        [string]$Message,
        [string]$Level = "INFO"
    )
    $ts = (Get-Date).ToString("yyyy-MM-dd HH:mm:ss.fff")
    $line = "[$ts] [$Level] $Message"
    Add-Content -LiteralPath $script:LogFile -Value $line -Encoding UTF8
    if ($Level -eq "ERROR") {
        Write-Host $line -ForegroundColor Red
    } elseif ($Level -eq "WARN") {
        Write-Host $line -ForegroundColor Yellow
    } else {
        Write-Host $line
    }
}

Write-Log "=== TIA Portal V18 Openness Exporter started ==="
Write-Log "PSVersion=$($PSVersionTable.PSVersion) PSEdition=$($PSVersionTable.PSEdition) User=$env:USERNAME"
Write-Log "InputPath='$ZapPath' Attach=$Attach OutDir='$resolvedOut'"
Write-Log "PublicApiPath='$PublicApiPath'"

# 1. Verify Windows PowerShell 5.1 (.NET Framework 4.8 required by TIA Openness V18)
if ($PSVersionTable.PSEdition -ne "Desktop") {
    Write-Log "TIA Portal Openness V18 requires Windows PowerShell 5.1 (.NET Framework 4.8). Re-run with powershell.exe." "ERROR"
    exit 1
}

if (-not $Attach -and [string]::IsNullOrWhiteSpace($ZapPath)) {
    Write-Log "Provide either -ZapPath <file.zap18|file.ap18|project_folder> or -Attach." "ERROR"
    exit 1
}

if (-not (Test-Path -LiteralPath $PublicApiPath)) {
    Write-Log "Siemens.Engineering.dll not found at: $PublicApiPath" "ERROR"
    exit 1
}

# 2. Register a pure C# AssemblyResolve handler (PowerShell scriptblock delegates fail
#    with 0x80131501 when invoked from CLR threads inside TiaPortal..ctor) and search
#    PublicAPI\V18, Bin\PublicAPI (where Siemens.Engineering.Contract.dll lives), and Bin.
$publicApiDir = Split-Path -Parent $PublicApiPath
$portalRoot   = Split-Path -Parent (Split-Path -Parent $publicApiDir)

Add-Type -TypeDefinition @"
using System;
using System.Collections.Generic;
using System.IO;
using System.Reflection;

public static class TiaAssemblyResolver
{
    private static string[] _searchDirs;
    private static bool _installed;
    public static readonly List<string> Trace = new List<string>();

    public static void Install(string[] searchDirs)
    {
        _searchDirs = searchDirs;
        if (_installed) return;
        _installed = true;
        AppDomain.CurrentDomain.AssemblyResolve += OnResolve;
    }

    private static Assembly OnResolve(object sender, ResolveEventArgs args)
    {
        try
        {
            string shortName = new AssemblyName(args.Name).Name;
            if (string.IsNullOrEmpty(shortName) || shortName.EndsWith(".resources", StringComparison.OrdinalIgnoreCase))
            {
                return null;
            }
            string dllName = shortName + ".dll";

            foreach (string dir in _searchDirs)
            {
                if (string.IsNullOrEmpty(dir) || !Directory.Exists(dir)) continue;
                string direct = Path.Combine(dir, dllName);
                if (File.Exists(direct))
                {
                    Trace.Add("Resolved " + shortName + " -> " + direct);
                    return Assembly.LoadFrom(direct);
                }
            }

            foreach (string dir in _searchDirs)
            {
                if (string.IsNullOrEmpty(dir) || !Directory.Exists(dir)) continue;
                foreach (string sub in Directory.GetDirectories(dir))
                {
                    string nested = Path.Combine(sub, dllName);
                    if (File.Exists(nested))
                    {
                        Trace.Add("Resolved " + shortName + " -> " + nested);
                        return Assembly.LoadFrom(nested);
                    }
                }
            }
            Trace.Add("NOT FOUND: " + args.Name);
        }
        catch (Exception ex)
        {
            Trace.Add("Resolve ERROR for " + args.Name + ": " + ex.Message);
        }
        return null;
    }
}
"@

$searchDirs = @(
    $publicApiDir,
    (Join-Path $portalRoot "Bin\PublicAPI"),
    (Join-Path $portalRoot "Bin"),
    (Join-Path $portalRoot "PublicAPI")
)
Write-Log ("Assembly search dirs: " + ($searchDirs -join "; "))
[TiaAssemblyResolver]::Install($searchDirs)
[void][System.Reflection.Assembly]::LoadFrom($PublicApiPath)
Write-Log "Loaded Siemens.Engineering.dll successfully."

function Get-SafeFileName {
    param([string]$Name)
    $invalid = [System.IO.Path]::GetInvalidFileNameChars()
    $clean = $Name
    foreach ($ch in $invalid) {
        $clean = $clean.Replace($ch, "_")
    }
    return $clean
}

function Get-PropValue {
    param($Obj, [string]$PropName)
    if ($null -eq $Obj) { return $null }
    $prop = $Obj.PSObject.Properties[$PropName]
    if ($null -ne $prop) { return $prop.Value }
    return $null
}

function Get-EngineeringService {
    param($Target, [type]$ServiceType)
    if ($null -eq $Target) { return $null }
    try {
        $mi = $Target.GetType().GetMethod("GetService", [type[]]@())
        if ($null -eq $mi) { return $null }
        return $mi.MakeGenericMethod(@($ServiceType)).Invoke($Target, $null)
    } catch {
        return $null
    }
}

function Get-ChildGroups {
    param($GroupObj)
    $groups = Get-PropValue $GroupObj "Groups"
    if ($null -ne $groups) { return $groups }
    return @()
}

function Export-BlocksRecursive {
    param($BlockGroup, [string]$TargetDir, [System.Collections.Generic.List[string]]$Log)

    $blocks = Get-PropValue $BlockGroup "Blocks"
    if ($null -ne $blocks) {
        foreach ($blk in $blocks) {
            $safe = Get-SafeFileName $blk.Name
            $outFile = Join-Path $TargetDir "$safe.xml"
            try {
                if (Test-Path -LiteralPath $outFile) { Remove-Item -LiteralPath $outFile -Force }
                $blk.Export((New-Object System.IO.FileInfo($outFile)), [Siemens.Engineering.ExportOptions]::WithDefaults)
                $msg = "  [Block] $($blk.Name) ($($blk.ProgrammingLanguage)) -> $safe.xml"
                $Log.Add($msg)
                Write-Log $msg
            } catch {
                $msg = "  [Block SKIP] $($blk.Name): $($_.Exception.Message)"
                $Log.Add($msg)
                Write-Log $msg "WARN"
            }
        }
    }
    foreach ($sub in (Get-ChildGroups $BlockGroup)) {
        $subDir = Join-Path $TargetDir (Get-SafeFileName $sub.Name)
        New-Item -ItemType Directory -Path $subDir -Force | Out-Null
        Export-BlocksRecursive -BlockGroup $sub -TargetDir $subDir -Log $Log
    }
}

function Export-TagTablesRecursive {
    param($TagGroup, [string]$TargetDir, [System.Collections.Generic.List[string]]$Log)

    $tables = Get-PropValue $TagGroup "TagTables"
    if ($null -ne $tables) {
        foreach ($tbl in $tables) {
            $safe = Get-SafeFileName $tbl.Name
            $outFile = Join-Path $TargetDir "$safe.xml"
            try {
                if (Test-Path -LiteralPath $outFile) { Remove-Item -LiteralPath $outFile -Force }
                $tbl.Export((New-Object System.IO.FileInfo($outFile)), [Siemens.Engineering.ExportOptions]::WithDefaults)
                $msg = "  [TagTable] $($tbl.Name) -> $safe.xml"
                $Log.Add($msg)
                Write-Log $msg
            } catch {
                $msg = "  [TagTable SKIP] $($tbl.Name): $($_.Exception.Message)"
                $Log.Add($msg)
                Write-Log $msg "WARN"
            }
        }
    }
    foreach ($sub in (Get-ChildGroups $TagGroup)) {
        $subDir = Join-Path $TargetDir (Get-SafeFileName $sub.Name)
        New-Item -ItemType Directory -Path $subDir -Force | Out-Null
        Export-TagTablesRecursive -TagGroup $sub -TargetDir $subDir -Log $Log
    }
}

function Export-TypesRecursive {
    param($TypeGroup, [string]$TargetDir, [System.Collections.Generic.List[string]]$Log)

    $types = Get-PropValue $TypeGroup "Types"
    if ($null -ne $types) {
        foreach ($udt in $types) {
            $safe = Get-SafeFileName $udt.Name
            $outFile = Join-Path $TargetDir "$safe.xml"
            try {
                if (Test-Path -LiteralPath $outFile) { Remove-Item -LiteralPath $outFile -Force }
                $udt.Export((New-Object System.IO.FileInfo($outFile)), [Siemens.Engineering.ExportOptions]::WithDefaults)
                $msg = "  [UDT] $($udt.Name) -> $safe.xml"
                $Log.Add($msg)
                Write-Log $msg
            } catch {
                $msg = "  [UDT SKIP] $($udt.Name): $($_.Exception.Message)"
                $Log.Add($msg)
                Write-Log $msg "WARN"
            }
        }
    }
    foreach ($sub in (Get-ChildGroups $TypeGroup)) {
        $subDir = Join-Path $TargetDir (Get-SafeFileName $sub.Name)
        New-Item -ItemType Directory -Path $subDir -Force | Out-Null
        Export-TypesRecursive -TypeGroup $sub -TargetDir $subDir -Log $Log
    }
}

function Export-TechObjectsRecursive {
    param($ToGroup, [string]$TargetDir, [System.Collections.Generic.List[string]]$Log)

    $tos = Get-PropValue $ToGroup "TechnologicalObjects"
    if ($null -ne $tos) {
        foreach ($to in $tos) {
            $safe = Get-SafeFileName $to.Name
            $outFile = Join-Path $TargetDir "$safe.xml"
            try {
                if (Test-Path -LiteralPath $outFile) { Remove-Item -LiteralPath $outFile -Force }
                $to.Export((New-Object System.IO.FileInfo($outFile)), [Siemens.Engineering.ExportOptions]::WithDefaults)
                $msg = "  [TechObject] $($to.Name) -> $safe.xml"
                $Log.Add($msg)
                Write-Log $msg
            } catch {
                $msg = "  [TechObject SKIP] $($to.Name): $($_.Exception.Message)"
                $Log.Add($msg)
                Write-Log $msg "WARN"
            }
        }
    }
    foreach ($sub in (Get-ChildGroups $ToGroup)) {
        $subDir = Join-Path $TargetDir (Get-SafeFileName $sub.Name)
        New-Item -ItemType Directory -Path $subDir -Force | Out-Null
        Export-TechObjectsRecursive -ToGroup $sub -TargetDir $subDir -Log $Log
    }
}

function Export-HmiCollection {
    param(
        $Collection,
        [string]$Label,
        [string]$TargetDir,
        [System.Collections.Generic.List[string]]$Log
    )
    if ($null -eq $Collection) { return }
    foreach ($it in $Collection) {
        $safe = Get-SafeFileName $it.Name
        $outFile = Join-Path $TargetDir "$safe.xml"
        try {
            if (Test-Path -LiteralPath $outFile) { Remove-Item -LiteralPath $outFile -Force }
            $it.Export((New-Object System.IO.FileInfo($outFile)), [Siemens.Engineering.ExportOptions]::WithDefaults)
            $msg = "  [$Label] $($it.Name) -> $safe.xml"
            $Log.Add($msg)
            Write-Log $msg
        } catch {
            $msg = "  [$Label SKIP] $($it.Name): $($_.Exception.Message)"
            $Log.Add($msg)
            Write-Log $msg "WARN"
        }
    }
}

function Export-HmiItemsRecursive {
    param(
        $FolderObj,
        [string]$ItemsProp,
        [string]$Label,
        [string]$TargetDir,
        [System.Collections.Generic.List[string]]$Log,
        [string]$SingleProp = ""
    )
    if ($null -eq $FolderObj) { return }

    if (-not [string]::IsNullOrEmpty($SingleProp)) {
        $single = Get-PropValue $FolderObj $SingleProp
        if ($null -ne $single) {
            Export-HmiCollection -Collection @($single) -Label $Label -TargetDir $TargetDir -Log $Log
        }
    }

    $items = Get-PropValue $FolderObj $ItemsProp
    Export-HmiCollection -Collection $items -Label $Label -TargetDir $TargetDir -Log $Log

    $subFolders = Get-PropValue $FolderObj "Folders"
    if ($null -ne $subFolders) {
        foreach ($sub in $subFolders) {
            $subDir = Join-Path $TargetDir (Get-SafeFileName $sub.Name)
            New-Item -ItemType Directory -Path $subDir -Force | Out-Null
            Export-HmiItemsRecursive -FolderObj $sub -ItemsProp $ItemsProp -Label $Label -TargetDir $subDir -Log $Log
        }
    }
}

function Inspect-DeviceItemsRecursive {
    param(
        $DeviceItems,
        [string]$DeviceName,
        [string]$OutRoot,
        [System.Collections.Generic.List[string]]$Log,
        [bool]$AllowCompile = $false,
        [int]$Depth = 1
    )

    $indent = "  " * $Depth
    foreach ($item in $DeviceItems) {
        $itemLine = "${indent}Item: $($item.Name) [$($item.TypeIdentifier)]"
        $Log.Add($itemLine)
        Write-Log $itemLine

        $swContainer = Get-EngineeringService -Target $item -ServiceType ([Siemens.Engineering.HW.Features.SoftwareContainer])
        if ($null -ne $swContainer -and $null -ne $swContainer.Software) {
            $sw = $swContainer.Software

            if ($sw -is [Siemens.Engineering.SW.PlcSoftware]) {
                $plc = $sw
                $plcDir    = Join-Path $OutRoot (Get-SafeFileName $DeviceName)
                $blocksDir = Join-Path $plcDir "blocks"
                $tagsDir   = Join-Path $plcDir "tags"
                $udtsDir   = Join-Path $plcDir "udts"
                $toDir     = Join-Path $plcDir "tech_objects"
                New-Item -ItemType Directory -Path $blocksDir, $tagsDir, $udtsDir, $toDir -Force | Out-Null

                $plcLine = "${indent}-> PLC Software: $($plc.Name)"
                $Log.Add($plcLine)
                Write-Log $plcLine

                if ($AllowCompile) {
                    try {
                        $compilable = Get-EngineeringService -Target $plc -ServiceType ([Siemens.Engineering.Compiler.ICompilable])
                        if ($null -ne $compilable) {
                            Write-Log "${indent}   Compiling PLC software in memory (temp copy only)..."
                            $cr = $compilable.Compile()
                            Write-Log "${indent}   Compile result: State=$($cr.State) Errors=$($cr.ErrorCount) Warnings=$($cr.WarningCount)"
                        }
                    } catch {
                        Write-Log "${indent}   In-memory compile skipped/failed: $($_.Exception.Message)" "WARN"
                    }
                }

                Export-BlocksRecursive      -BlockGroup $plc.BlockGroup               -TargetDir $blocksDir -Log $Log
                Export-TagTablesRecursive   -TagGroup   $plc.TagTableGroup            -TargetDir $tagsDir   -Log $Log
                Export-TypesRecursive       -TypeGroup  $plc.TypeGroup                -TargetDir $udtsDir   -Log $Log
                Export-TechObjectsRecursive -ToGroup    $plc.TechnologicalObjectGroup -TargetDir $toDir     -Log $Log
            }
            elseif ($sw -is [Siemens.Engineering.Hmi.HmiTarget]) {
                $hmi = $sw
                $hmiDir     = Join-Path $OutRoot ((Get-SafeFileName $DeviceName) + "_" + (Get-SafeFileName $hmi.Name))
                $screensDir = Join-Path $hmiDir "screens"
                $tplDir     = Join-Path $hmiDir "screen_templates"
                $popupsDir  = Join-Path $hmiDir "screen_popups"
                $hmiTagsDir = Join-Path $hmiDir "hmi_tags"
                $connDir    = Join-Path $hmiDir "connections"
                $scriptsDir = Join-Path $hmiDir "vb_scripts"
                $textDir    = Join-Path $hmiDir "text_lists"
                New-Item -ItemType Directory -Path $screensDir, $tplDir, $popupsDir, $hmiTagsDir, $connDir, $scriptsDir, $textDir -Force | Out-Null

                $hmiLine = "${indent}-> HMI Software: $($hmi.Name)"
                $Log.Add($hmiLine)
                Write-Log $hmiLine

                Export-HmiItemsRecursive -FolderObj (Get-PropValue $hmi "ScreenFolder")         -ItemsProp "Screens"         -Label "HmiScreen"         -TargetDir $screensDir -Log $Log
                Export-HmiItemsRecursive -FolderObj (Get-PropValue $hmi "ScreenTemplateFolder") -ItemsProp "ScreenTemplates" -Label "HmiScreenTemplate" -TargetDir $tplDir     -Log $Log
                Export-HmiItemsRecursive -FolderObj (Get-PropValue $hmi "ScreenPopupFolder")    -ItemsProp "ScreenPopups"    -Label "HmiScreenPopup"    -TargetDir $popupsDir  -Log $Log
                Export-HmiItemsRecursive -FolderObj (Get-PropValue $hmi "TagFolder")            -ItemsProp "TagTables"       -Label "HmiTagTable"       -TargetDir $hmiTagsDir -Log $Log
                Export-HmiCollection     -Collection (Get-PropValue $hmi "Connections")                                      -Label "HmiConnection"     -TargetDir $connDir    -Log $Log
                Export-HmiItemsRecursive -FolderObj (Get-PropValue $hmi "VBScriptFolder")       -ItemsProp "VBScripts"       -Label "HmiVBScript"       -TargetDir $scriptsDir -Log $Log
                Export-HmiCollection     -Collection (Get-PropValue $hmi "TextLists")                                        -Label "HmiTextList"       -TargetDir $textDir    -Log $Log
            }
            else {
                $otherLine = "${indent}-> Other Software: $($sw.Name) [$($sw.GetType().FullName)]"
                $Log.Add($otherLine)
                Write-Log $otherLine
            }
        }

        if ($null -ne $item.DeviceItems -and $item.DeviceItems.Count -gt 0) {
            Inspect-DeviceItemsRecursive -DeviceItems $item.DeviceItems -DeviceName $DeviceName -OutRoot $OutRoot -Log $Log -AllowCompile $AllowCompile -Depth ($Depth + 1)
        }
    }
}

$tia = $null
$project = $null
$ownsTia = $false
$isTempCopy = $false
$tempRetrieveDir = $null
$summary = New-Object System.Collections.Generic.List[string]
$exitCode = 0

try {
    if ($Attach) {
        Write-Log "Looking for running TIA Portal V18 processes..."
        $procs = [Siemens.Engineering.TiaPortal]::GetProcesses()
        if ($procs.Count -eq 0) {
            throw "No running TIA Portal V18 process found. Open your project in TIA Portal first, or use -ZapPath."
        }
        $proc = $procs[0]
        Write-Log "Attaching to TIA Portal PID $($proc.Id) (approve Openness firewall prompt if shown)..."
        $tia = $proc.Attach()
        if ($tia.Projects.Count -eq 0) {
            throw "Attached to TIA Portal, but no project is currently open."
        }
        $project = $tia.Projects[0]
    } else {
        $inputFull = [System.IO.Path]::GetFullPath($ZapPath)
        if (-not (Test-Path -LiteralPath $inputFull)) {
            throw "Input path not found: $inputFull"
        }

        # If a project folder was passed, locate its .ap18 file
        if (Test-Path -LiteralPath $inputFull -PathType Container) {
            $apFiles = @(Get-ChildItem -LiteralPath $inputFull -Filter "*.ap18" -File)
            if ($apFiles.Count -eq 0) {
                throw "No .ap18 project file found inside folder: $inputFull"
            }
            $inputFull = $apFiles[0].FullName
            Write-Log "Detected project file in folder: $inputFull"
        }

        $ext = [System.IO.Path]::GetExtension($inputFull).ToLowerInvariant()

        Write-Log "Starting headless TIA Portal V18 (approve Openness firewall prompt if shown)..."
        $tia = New-Object Siemens.Engineering.TiaPortal([Siemens.Engineering.TiaPortalMode]::WithoutUserInterface)
        $ownsTia = $true
        Write-Log "Headless TIA Portal V18 started."

        if ($ext -eq ".zap18") {
            $tempRetrieveDir = Join-Path ([System.IO.Path]::GetTempPath()) ("tia_v18_inspect_" + [Guid]::NewGuid().ToString("N"))
            New-Item -ItemType Directory -Path $tempRetrieveDir -Force | Out-Null
            Write-Log "Retrieving archive: $inputFull -> $tempRetrieveDir"
            $project = $tia.Projects.Retrieve(
                (New-Object System.IO.FileInfo($inputFull)),
                (New-Object System.IO.DirectoryInfo($tempRetrieveDir))
            )
            $isTempCopy = $true
            Write-Log "Archive retrieved successfully: $($project.Name)"
        } elseif ($ext -eq ".ap18") {
            Write-Log "Opening project read-only (will not save): $inputFull"
            $project = $tia.Projects.Open((New-Object System.IO.FileInfo($inputFull)))
            Write-Log "Project opened successfully: $($project.Name)"
        } else {
            throw "Unsupported file type '$ext'. Expected .zap18 archive, .ap18 project file, or TIA project folder."
        }
    }

    $summary.Add("Project: $($project.Name)")
    $summary.Add("Path:    $($project.Path)")
    $summary.Add("Devices: $($project.Devices.Count)")
    $summary.Add("")

    foreach ($dev in $project.Devices) {
        $devLine = "Device: $($dev.Name) [$($dev.TypeIdentifier)]"
        $summary.Add($devLine)
        Write-Log $devLine
        Inspect-DeviceItemsRecursive -DeviceItems $dev.DeviceItems -DeviceName $dev.Name -OutRoot $resolvedOut -Log $summary -AllowCompile $isTempCopy -Depth 1
        $summary.Add("")
    }

    $summaryPath = Join-Path $resolvedOut "summary.txt"
    $summary | Set-Content -LiteralPath $summaryPath -Encoding UTF8
    Write-Log "Summary written to: $summaryPath"
}
catch {
    $exitCode = 1
    $ex = $_.Exception
    $depth = 0
    while ($null -ne $ex) {
        Write-Log ("Exception[$depth] ($($ex.GetType().FullName)): $($ex.Message)") "ERROR"
        if ($ex -is [System.Reflection.ReflectionTypeLoadException] -and $null -ne $ex.LoaderExceptions) {
            foreach ($le in $ex.LoaderExceptions) {
                Write-Log ("  LoaderException: $($le.Message)") "ERROR"
            }
        }
        $ex = $ex.InnerException
        $depth++
    }
    Write-Log ("ScriptStackTrace: " + $_.ScriptStackTrace) "ERROR"
}
finally {
    if ([TiaAssemblyResolver]::Trace.Count -gt 0) {
        Write-Log "--- AssemblyResolve Trace ---"
        foreach ($t in [TiaAssemblyResolver]::Trace) {
            Write-Log "  $t"
        }
    }
    if ($ownsTia) {
        if ($null -ne $project) {
            try { $project.Close() } catch {}
        }
        if ($null -ne $tia) {
            try { $tia.Dispose() } catch {}
        }
        if ($null -ne $tempRetrieveDir -and (Test-Path -LiteralPath $tempRetrieveDir)) {
            Remove-Item -LiteralPath $tempRetrieveDir -Recurse -Force -ErrorAction SilentlyContinue
        }
    } elseif ($null -ne $tia) {
        try { $tia.Dispose() } catch {}
    }
    Write-Log "=== Finished with exitCode=$exitCode (log: $script:LogFile) ==="
}

exit $exitCode
