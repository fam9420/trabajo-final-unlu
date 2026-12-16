# Fase 5 - matriz de pruebas de carga del modelo (réplicas x carga concurrente).
# Corre k6 (imagen grafana/k6) como Job dentro del clúster contra http://model:8081.
#   .\scripts\loadtest-matrix.ps1 -Duration 30s
# Deja el resultado en loadtest/results/matrix.md y restaura el HPA a 2..8.

param(
  [string]$Duration = "30s",
  [int[]]$Replicas = @(1, 3, 5),
  [int[]]$Loads = @(1, 2, 5, 10)
)

$ErrorActionPreference = "Stop"
$deploy = "model"
$hpa = "model"
$outDir = "loadtest/results"

New-Item -ItemType Directory -Force -Path $outDir | Out-Null

function ToMs([string]$val, [string]$unit) {
  switch ($unit) {
    's'  { [double]$val * 1000 }
    'µs' { [double]$val / 1000 }
    default { [double]$val }
  }
}

function Wait-Pods([int]$n) {
  $deadline = (Get-Date).AddMinutes(6)
  while ((Get-Date) -lt $deadline) {
    $pods = kubectl get pods -l app=model -o json 2>$null | ConvertFrom-Json
    $ready = 0
    if ($pods -and $pods.items) {
      $ready = @($pods.items | Where-Object { $_.status.containerStatuses -and $_.status.containerStatuses[0].ready }).Count
    }
    if ($ready -ge $n) { Start-Sleep -Seconds 15; return }
    Start-Sleep -Seconds 5
  }
  throw "timeout esperando $n pods listos"
}

Write-Host "== configmap k6-script =="
kubectl create configmap k6-script --from-file=loadtest/k6-script.js --dry-run=client -o yaml | kubectl apply -f - | Out-Null

Write-Host "== desactivar HPA durante la prueba =="
kubectl delete hpa $hpa --ignore-not-found | Out-Null

$rows = @()
try {
  foreach ($n in $Replicas) {
    Write-Host "`n== réplicas: $n =="
    kubectl scale deployment $deploy --replicas=$n | Out-Null
    kubectl rollout status deployment/$deploy --timeout=300s | Out-Null
    Start-Sleep -Seconds 5

    foreach ($c in $Loads) {
      $job = @"
apiVersion: batch/v1
kind: Job
metadata:
  name: k6
spec:
  backoffLimit: 0
  ttlSecondsAfterFinished: 300
  template:
    spec:
      restartPolicy: Never
      containers:
        - name: k6
          image: grafana/k6:2.3.0
          args: ["run", "/scripts/k6-script.js"]
          env:
            - name: VUS
              value: "$c"
            - name: DURATION
              value: "$Duration"
            - name: SLEEP
              value: "0"
            - name: MODEL_URL
              value: "http://model:8081"
          volumeMounts:
            - name: script
              mountPath: /scripts
      volumes:
        - name: script
          configMap:
            name: k6-script
"@
      kubectl delete job k6 --ignore-not-found | Out-Null
      $job | kubectl apply -f - | Out-Null
      $secs = [int]($Duration -replace '[^0-9]', '')
      Start-Sleep -Seconds ($secs + 18)
      $log = kubectl logs job/k6 2>&1

      $dur = ($log | Select-String "http_req_duration.*avg=" | Select-Object -First 1).Line
      $avg = if ($dur -match "avg=([0-9.]+)(ms|s|µs)") { [math]::Round((ToMs $Matches[1] $Matches[2]), 2) } else { "-" }
      $p95 = if ($dur -match "p\(95\)=([0-9.]+)(ms|s|µs)") { [math]::Round((ToMs $Matches[1] $Matches[2]), 2) } else { "-" }
      $fail = ($log | Select-String "http_req_failed.*[0-9.]+%" | Select-Object -First 1).Line
      $failPct = if ($fail -match "([0-9.]+)%") { $Matches[1] } else { "-" }
      $reqs = ($log | Select-String "http_reqs.*[0-9.]+/s" | Select-Object -First 1).Line
      $rps = if ($reqs -match "([0-9.]+)/s") { $Matches[1] } else { "-" }

      $r = [pscustomobject]@{ Replicas = $n; VUs = $c; avg_ms = $avg; p95_ms = $p95; rps = $rps; fail_pct = $failPct }
      $rows += $r
      $r | Export-Csv -Path "$outDir/matrix.csv" -NoTypeInformation -Append
      Write-Host ("  réplicas={0} carga={1}: avg={2}ms p95={3}ms rps={4} fail={5}%" -f $n, $c, $avg, $p95, $rps, $failPct)
      kubectl delete job k6 --ignore-not-found | Out-Null
    }
  }
}
finally {
  Write-Host "`n== restaurar HPA =="
  $hpaYaml = @"
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: model
spec:
  scaleTargetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: model
  minReplicas: 2
  maxReplicas: 8
  metrics:
    - type: Resource
      resource:
        name: cpu
        target:
          type: Utilization
          averageUtilization: 60
"@
  $hpaYaml | kubectl apply -f - | Out-Null
  kubectl scale deployment $deploy --replicas=2 | Out-Null
}

$lines = @("| Réplicas | VUs | avg (ms) | p95 (ms) | rps | fail % |", "|---|---|---|---|---|---|")
foreach ($r in $rows) {
  $lines += "| $($r.Replicas) | $($r.VUs) | $($r.avg_ms) | $($r.p95_ms) | $($r.rps) | $($r.fail_pct) |"
}
$md = $lines -join "`n"
$md | Set-Content "$outDir/matrix.md" -Encoding utf8
Write-Host "`n$md"
