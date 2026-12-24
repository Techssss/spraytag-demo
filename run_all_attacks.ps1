$modes = @("spray", "brute", "slow", "poison", "waitout", "stuff")

foreach ($defense in @("v1", "v2")) {
    foreach ($mode in $modes) {
        Write-Host ""
        Write-Host ("=" * 72) -ForegroundColor Cyan
        Write-Host "Running $mode on $defense" -ForegroundColor Cyan
        Write-Host ("=" * 72) -ForegroundColor Cyan

        & python attack_tool.py `
            --target https://spraytag-demo.onrender.com `
            --mode $mode `
            --defense $defense `
            --timeout 20 `
            --no-color

        if ($LASTEXITCODE -ne 0) {
            Write-Error "Attack case failed: $mode / $defense"
            exit $LASTEXITCODE
        }
    }
}

Write-Host ""
Write-Host "All v1 and v2 attack cases completed." -ForegroundColor Green
