# Shop: a two-tier app on Kubernetes, deployed with Helm and Argo CD

A small Python frontend and backend, containerised with Docker, deployed to Kubernetes three ways (plain manifests, a Helm chart, and GitOps with Argo CD), plus a record of the failures I caused on purpose and how I diagnosed them.

I built this to learn cloud-native DevOps hands-on, coming from 2.5 years of CI/CD work in Azure DevOps. Everything here was run and tested on a local [kind](https://kind.sigs.k8s.io/) cluster.

## Architecture

```mermaid
flowchart LR
    User[Browser] --> GW[Gateway + HTTPRoute]
    subgraph K8s["Kubernetes cluster (kind)"]
        GW -->|"/"| FS[frontend Service :80]
        GW -->|"/api"| BS[backend Service :8080]
        FS --> FP[frontend pods x2]
        BS --> BP[backend pods x2-3]
        FP -->|"http://backend:8080/api"| BS
    end
    Dev[git push] --> GH[GitHub: this repo]
    GH -->|watched by| Argo[Argo CD]
    Argo -->|renders chart, syncs| K8s
```

- **backend**: a Python HTTP API. `/api` returns JSON with a message, the name of the pod that answered, and the `APP_ENV` setting. `/healthz` is used by the probes.
- **frontend**: a Python web page that calls the backend by its Service name (`http://backend:8080/api`) through cluster DNS, and shows which frontend and backend pods served the request.
- Both use only the Python standard library, so the images need no dependencies.

## Repository layout

```
backend/            app.py + Dockerfile
frontend/           app.py + Dockerfile
k8s/                plain manifests: Deployment + Service per app, Gateway + HTTPRoute
chart/              Helm chart for both apps
  values.yaml       defaults (image, tag, replicas, APP_ENV)
  values-prod.yaml  prod overrides (APP_ENV=prod, 3 backend replicas)
argocd/             Argo CD Application pointing at chart/
```

## What each Deployment includes

- Readiness and liveness probes on `/healthz`
- CPU and memory requests and limits (QoS class `Burstable`)
- Pinned image tags, never `latest`
- Settings passed as environment variables, so the same image runs in every environment

## Run it locally

Requirements: Docker, kind, kubectl, Helm.

```bash
kind create cluster --name learn

docker build -t shop-backend:1.0 backend
docker build -t shop-frontend:1.0 frontend
kind load docker-image shop-backend:1.0 shop-frontend:1.0 --name learn
```

Then deploy it one of three ways:

```bash
# 1. Plain manifests
kubectl apply -f k8s/backend.yaml -f k8s/frontend.yaml

# 2. Helm
helm install shop chart -n shop --create-namespace -f chart/values-prod.yaml

# 3. GitOps with Argo CD (Argo CD must be installed first)
kubectl apply -f argocd/application.yaml
```

Test it:

```bash
kubectl port-forward svc/frontend 8080:80     # add -n <namespace> for options 2 and 3
# then open http://localhost:8080
```

`k8s/gateway.yaml` exposes the app through Gateway API, with `/api` routed to the backend and everything else to the frontend. On kind this needs [cloud-provider-kind](https://github.com/kubernetes-sigs/cloud-provider-kind) running as the Gateway implementation.

## GitOps with Argo CD

The Argo CD Application follows `main`, renders `chart/` with `values-prod.yaml`, and deploys to the `shop-argo` namespace with automated sync, pruning and self-heal.

- **Deploying is a commit.** Scaling the backend from 2 to 3 replicas was a one-line change to `values-prod.yaml` and a `git push`. Argo CD picked it up and the UI showed the exact commit the cluster was synced to.
- **Manual drift doesn't stick.** I scaled the backend to 6 by hand with `kubectl scale`; within seconds Argo CD scaled it back to 3, because Git says 3.

## Incidents I caused on purpose, and how I diagnosed them

| Symptom | Root cause | How I found it | Fix | Takeaway |
| --- | --- | --- | --- | --- |
| Rollout stuck, users unaffected | Image tag `1.1` was never built (`ImagePullBackOff`) | `kubectl describe pod`, Events: "pull access denied, repository does not exist" | Roll back, then build the image before deploying | Rolling updates keep old pods serving until new ones are ready |
| A second `rollout undo` re-broke it | `undo` goes to the previous revision, which was the broken one | `kubectl rollout history` | Re-apply the known-good manifest | Prefer Git, or an explicit revision, over `undo` |
| Pods `1/1` but the app returns "connection refused" | Service selector `app=backend-api` didn't match pod label `app=backend` | Empty EndpointSlice; compared the selector with `--show-labels` | `kubectl diff`, then re-apply the manifest | Check the EndpointSlice when pods look healthy but traffic fails |
| `CreateContainerConfigError` | `envFrom` referenced a ConfigMap that didn't exist | Events: `configmap "backend-config" not found` | Removed the field with a JSON patch | `kubectl apply` won't remove fields it never managed: manual changes cause drift |
| Pod stuck in `Pending` | Requested 10 CPU cores on a 2-core node | Events: `FailedScheduling ... Insufficient cpu` | Restored the requests from the manifest | Scale out with replicas, not up |
| `Running` but `0/1`, no restarts | Readiness probe pointed at port 8081; the app listens on 8080 | `describe` showed probe failures; logs showed only liveness checks arriving | Re-applied the manifest | A wrong readiness probe blocks a rollout safely; a wrong liveness probe can break a working app |
| Container restarting, exit code 137 | A test pod used more memory than its 100Mi limit (`OOMKilled`) | `describe`, Last State | Raise the limit or fix the leak | `CrashLoopBackOff` is a symptom; `logs --previous` and Last State give the cause |
| Helm said `deployed` while pods were in `ErrImagePull` | Helm reports success once manifests are accepted, not when pods are healthy | `helm list` vs `kubectl get pods` | `helm rollback` to an explicit revision | In pipelines, make Helm wait for readiness |

## Known gaps and next steps

- **Graceful shutdown:** the apps run as PID 1 and don't handle `SIGTERM`, so on scale-down Kubernetes waits the full 30-second grace period and then kills them. Next: handle `SIGTERM` in the apps, or run them under an init process such as `tini`.
- **CI pipeline:** build, test and push images to a registry on every commit, instead of `kind load`.
- **Gateway in the chart:** move the Gateway and HTTPRoute into the Helm chart.
- **Cloud:** provision the cluster with Terraform on AWS (EKS) instead of kind.
- **Observability:** Prometheus and Grafana dashboards, with an alert on failing probes.

## Tech used

Python · Docker · Kubernetes (kind) · Gateway API · Helm · Argo CD · Git
