Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$RootDir = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path

function Resolve-ProjectPython {
    if ($env:PYTHON_BIN) {
        if (Test-Path $env:PYTHON_BIN) {
            return [pscustomobject]@{
                Executable = (Resolve-Path $env:PYTHON_BIN).Path
                Args = @()
            }
        }
        return [pscustomobject]@{
            Executable = $env:PYTHON_BIN
            Args = @()
        }
    }

    $candidates = @(
        (Join-Path $RootDir ".venv\Scripts\python.exe"),
        (Join-Path $RootDir ".venv\Scripts\python"),
        (Join-Path $RootDir ".venv\bin\python")
    )

    foreach ($candidate in $candidates) {
        if (Test-Path $candidate) {
            return [pscustomobject]@{
                Executable = (Resolve-Path $candidate).Path
                Args = @()
            }
        }
    }

    $pyLauncher = Get-Command py -ErrorAction SilentlyContinue
    if ($pyLauncher) {
        return [pscustomobject]@{
            Executable = $pyLauncher.Source
            Args = @("-3")
        }
    }

    foreach ($name in @("python", "python3")) {
        $command = Get-Command $name -ErrorAction SilentlyContinue
        if ($command) {
            return [pscustomobject]@{
                Executable = $command.Source
                Args = @()
            }
        }
    }

    throw "No Python executable found. Set PYTHON_BIN or create .venv with uv."
}

function Invoke-Native {
    param(
        [Parameter(Mandatory = $true)]
        [string] $FilePath,
        [Parameter(Mandatory = $true)]
        [string[]] $Arguments
    )

    & $FilePath @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "Command failed with exit code ${LASTEXITCODE}: $FilePath $($Arguments -join ' ')"
    }
}

function Invoke-Python {
    param(
        [Parameter(Mandatory = $true)]
        [string[]] $Arguments
    )

    Invoke-Native -FilePath $script:Python.Executable -Arguments (@($script:Python.Args) + $Arguments)
}

function Invoke-PytestTarget {
    param(
        [Parameter(Mandatory = $true)]
        [string] $TargetDir
    )

    if (-not (Test-Path (Join-Path $TargetDir "tests"))) {
        return
    }

    Write-Host "==> pytest $TargetDir\tests"
    Push-Location $TargetDir
    try {
        Invoke-Python -Arguments @("-m", "pytest", "tests")
    }
    finally {
        Pop-Location
    }
}

$script:Python = Resolve-ProjectPython
Write-Host "Using Python: $($script:Python.Executable) $($script:Python.Args -join ' ')"

Write-Host "==> MS-00 System Scenario v0"
Invoke-Python -Arguments @(
    "tests\system_scenarios\test_ms00_baseline.py",
    "--output",
    "docs\exec-plans\validation\ms00-ss0-report.json"
)

$pytestTargets = @(
    $RootDir,
    (Join-Path $RootDir "services\central-agent"),
    (Join-Path $RootDir "services\edge-agent"),
    (Join-Path $RootDir "services\svm-filter-service"),
    (Join-Path $RootDir "services\console\backend"),
    (Join-Path $RootDir "services\central-edge-model-service"),
    (Join-Path $RootDir "services\central-edge-seqcls-service")

)

foreach ($target in $pytestTargets) {
    Invoke-PytestTarget -TargetDir $target
}

$frontendDir = Join-Path $RootDir "services\console\frontend"
Write-Host "==> npm test $frontendDir"
Invoke-Native -FilePath "npm" -Arguments @("--prefix", $frontendDir, "test", "--", "--run")

Write-Host "==> npm build $frontendDir"
Invoke-Native -FilePath "npm" -Arguments @("--prefix", $frontendDir, "run", "build")
