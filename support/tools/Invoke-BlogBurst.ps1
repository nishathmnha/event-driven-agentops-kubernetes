$base = "http://127.0.0.1:8080"
New-Item -ItemType Directory -Force results | Out-Null
function Invoke-BlogBurst {
    param([ValidateSet("fixed","scaled")][string]$Label)
    $delay = kubectl exec -n agentops-ms deploy/agent-ms -- printenv MOCK_SECONDS
    if ($LASTEXITCODE -ne 0 -or $delay -ne "5") {
        throw "Expected a five-second simulated worker."
    }
    $run = "$Label-" + (Get-Date -Format yyyyMMddHHmmssfff)
    k6 run --console-output "results/$run.log" -e "BASE=$base" ./support/load/burst.js
    if ($LASTEXITCODE -ne 0) { throw "Submission failed. Inspect k6 and the API." }
    py -3.12 support/tools/wait_run.py $run $base
    if ($LASTEXITCODE -ne 0) { throw "Incomplete or failed run." }
    Get-Content "results/$run.json" -Raw | ConvertFrom-Json | Format-List
}
