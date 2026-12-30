# Compare a fixed worker with KEDA

Run these commands in PowerShell from the project root. Use an isolated Docker Desktop Kubernetes cluster with the two locally built images available to the nodes. Install kubectl, Helm, k6 and Python 3.12 beforehand. Stop the Compose lab to free port 8080.

## Launch the baseline

Check that the context is docker-desktop before making changes. Use a fresh lab namespace and release. With IfNotPresent, existing nodes must have the updated images. Use fresh image tags for upgrades.

```powershell
docker compose build fastapi-ms agent-ms
kubectl config current-context
kubectl get nodes
$ns = "agentops-ms"
helm lint ./support/chart
helm upgrade --install lab ./support/chart -n $ns --create-namespace --set monitoring=true --set benchmarkDetails=true --wait --timeout 8m
kubectl get pods -n $ns
kubectl port-forward -n $ns svc/fastapi-ms 8080:8000
```

Keep this terminal open. The optional benchmarkDetails flag includes the final worker ID in job responses for this private lab. The default is off. In another terminal, forward Grafana and open http://127.0.0.1:3000 to view the AgentOps Queue dashboard.

```powershell
kubectl port-forward -n agentops-ms svc/grafana 3000:3000
```

## Run the same workload twice

In a third terminal, check that workers is 1 and ready and retry are 0 before each trial. Keep other traffic out of the lab.

```powershell
$ns = "agentops-ms"
. ./support/tools/Invoke-BlogBurst.ps1
Invoke-RestMethod http://127.0.0.1:8080/health
Invoke-BlogBurst -Label fixed
```

k6 submits 30 normal POST requests concurrently. The helper saves the returned IDs in a local results log, polls unfinished jobs and writes a JSON summary. Each label exists only on the load generator. The k6 response times measure submission. The summary measures end-to-end job processing. Source timestamps assume synchronized clocks.

If KEDA is absent, install it on the local cluster.

```powershell
helm repo add kedacore https://kedacore.github.io/charts
helm repo update kedacore
helm upgrade --install keda kedacore/keda -n keda --create-namespace --wait
```

Enable the supplied ScaledObject. It watches blog.jobs with a target of three waiting jobs per worker and one to five replicas.

```powershell
helm upgrade lab ./support/chart -n $ns --reuse-values --set scaling.enabled=true --wait
kubectl wait -n $ns --for=condition=Ready scaledobject/blog-agent --timeout=120s
Invoke-RestMethod http://127.0.0.1:8080/health
Invoke-BlogBurst -Label scaled
py -3.12 support/tools/compare.py results
```

If the API pod restarts, restart its port forward. Watch workers and backlog in Grafana. Compare the same number of completed trials on each side, ideally three or more. Let KEDA return to one worker before each scaled burst. Keep independent experiments in separate results folders. The included fixed-worker examples are historical data from the original lab.

To remove this lab when finished, verify the context and run `helm uninstall lab -n agentops-ms`. This removes the lab and its ephemeral data. The separately installed KEDA operator stays in place.
