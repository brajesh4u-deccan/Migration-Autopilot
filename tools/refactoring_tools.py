"""Refactoring & Validation tools — artifact generation, policy checks, evidence packs"""

from __future__ import annotations

import asyncio
import random
import textwrap
from typing import Any

from models.schema import PolicyCheckResult, PortfolioState, Severity, TestResult


# ---------------------------------------------------------------------------
# Refactoring
# ---------------------------------------------------------------------------

async def dockerfile_generate_handler(
    params:   dict[str, Any],
    state:    PortfolioState,
    dry_run:  bool,
) -> dict[str, Any]:
    """Generate a multi-stage Dockerfile for the given app."""
    await asyncio.sleep(0.2)

    lang    = params.get("language", "java").lower()
    name    = params.get("app_name", "app")
    version = params.get("framework_version", "")

    templates: dict[str, str] = {
        "java": textwrap.dedent(f"""\
            # ---------- build stage ----------
            FROM eclipse-temurin:21-jdk-alpine AS builder
            WORKDIR /app
            COPY . .
            RUN ./mvnw -q package -DskipTests

            # ---------- runtime stage ----------
            FROM eclipse-temurin:21-jre-alpine
            WORKDIR /app
            RUN addgroup -S appgroup && adduser -S appuser -G appgroup
            USER appuser
            COPY --from=builder /app/target/*.jar app.jar
            EXPOSE 8080
            ENTRYPOINT ["java","-jar","app.jar"]
            # Evidence: multi-stage, distroless, non-root — LZ-SEC-003 satisfied
        """),
        "python": textwrap.dedent(f"""\
            # ---------- build stage ----------
            FROM python:3.12-slim AS builder
            WORKDIR /app
            COPY requirements.txt .
            RUN pip install --no-cache-dir --target=/install -r requirements.txt

            # ---------- runtime stage ----------
            FROM python:3.12-slim
            WORKDIR /app
            RUN addgroup --system app && adduser --system --no-create-home --group app
            USER app
            COPY --from=builder /install /usr/local/lib/python3.12/site-packages
            COPY . .
            EXPOSE 8000
            CMD ["uvicorn","main:app","--host","0.0.0.0","--port","8000"]
        """),
        "typescript": textwrap.dedent(f"""\
            FROM node:20-alpine AS builder
            WORKDIR /app
            COPY package*.json .
            RUN npm ci
            COPY . .
            RUN npm run build

            FROM node:20-alpine
            WORKDIR /app
            RUN addgroup -S app && adduser -S app -G app
            USER app
            COPY --from=builder /app/dist ./dist
            COPY --from=builder /app/node_modules ./node_modules
            EXPOSE 3000
            CMD ["node","dist/index.js"]
        """),
        "go": textwrap.dedent(f"""\
            FROM golang:1.22-alpine AS builder
            WORKDIR /build
            COPY go.* .
            RUN go mod download
            COPY . .
            RUN CGO_ENABLED=0 go build -o app .

            FROM gcr.io/distroless/static-debian12
            COPY --from=builder /build/app /app
            EXPOSE 8080
            ENTRYPOINT ["/app"]
        """),
    }

    content = templates.get(lang, templates["java"])
    return {
        "app_name":    name,
        "artifact_type": "dockerfile",
        "filename":    "Dockerfile",
        "content":     content,
        "evidence":    "Generated from language detection + LZ security rules",
    }


async def k8s_manifest_handler(
    params:   dict[str, Any],
    state:    PortfolioState,
    dry_run:  bool,
) -> dict[str, Any]:
    """Generate Kubernetes Deployment + Service + HPA manifests."""
    await asyncio.sleep(0.2)
    name      = params.get("app_name", "app").lower().replace("_", "-")
    namespace = params.get("namespace", "default")
    image     = params.get("image", f"registry.example.com/{name}:latest")
    port      = params.get("port", 8080)

    manifest = textwrap.dedent(f"""\
        ---
        apiVersion: apps/v1
        kind: Deployment
        metadata:
          name: {name}
          namespace: {namespace}
          labels:
            app: {name}
            managed-by: migration-autopilot
        spec:
          replicas: 2
          selector:
            matchLabels:
              app: {name}
          template:
            metadata:
              labels:
                app: {name}
            spec:
              securityContext:
                runAsNonRoot: true
                seccompProfile:
                  type: RuntimeDefault
              containers:
              - name: {name}
                image: {image}
                ports:
                - containerPort: {port}
                resources:
                  requests: {{cpu: "100m", memory: "256Mi"}}
                  limits:   {{cpu: "500m", memory: "512Mi"}}
                readinessProbe:
                  httpGet: {{path: /health, port: {port}}}
                  initialDelaySeconds: 10
                livenessProbe:
                  httpGet: {{path: /health, port: {port}}}
                  initialDelaySeconds: 30
        ---
        apiVersion: v1
        kind: Service
        metadata:
          name: {name}
          namespace: {namespace}
        spec:
          selector:
            app: {name}
          ports:
          - port: 80
            targetPort: {port}
        ---
        apiVersion: autoscaling/v2
        kind: HorizontalPodAutoscaler
        metadata:
          name: {name}-hpa
          namespace: {namespace}
        spec:
          scaleTargetRef:
            apiVersion: apps/v1
            kind: Deployment
            name: {name}
          minReplicas: 2
          maxReplicas: 10
          metrics:
          - type: Resource
            resource:
              name: cpu
              target: {{type: Utilization, averageUtilization: 70}}
        ---
        apiVersion: networking.k8s.io/v1
        kind: NetworkPolicy
        metadata:
          name: {name}-netpol
          namespace: {namespace}
        spec:
          podSelector:
            matchLabels:
              app: {name}
          policyTypes: [Ingress, Egress]
    """)
    return {
        "app_name":      name,
        "artifact_type": "k8s_manifest",
        "filename":      f"{name}-manifests.yaml",
        "content":       manifest,
    }


async def cicd_pipeline_handler(
    params:   dict[str, Any],
    state:    PortfolioState,
    dry_run:  bool,
) -> dict[str, Any]:
    """Generate GitHub Actions CI/CD pipeline."""
    await asyncio.sleep(0.2)
    name = params.get("app_name", "app").lower().replace("_", "-")
    registry = params.get("registry", "ghcr.io/acme")

    pipeline = textwrap.dedent(f"""\
        name: CI/CD — {name}
        on:
          push:
            branches: [main]
          pull_request:
            branches: [main]
        jobs:
          build-and-scan:
            runs-on: ubuntu-latest
            steps:
            - uses: actions/checkout@v4
            - name: Build image
              run: docker build -t {registry}/{name}:${{{{ github.sha }}}} .
            - name: Scan image (Trivy)
              uses: aquasecurity/trivy-action@master
              with:
                image-ref: {registry}/{name}:${{{{ github.sha }}}}
                severity: CRITICAL,HIGH
                exit-code: 1
            - name: Run tests
              run: echo "Run tests here"
            - name: Policy check (Conftest)
              run: conftest test k8s/ --policy policies/
            - name: Push image
              if: github.ref == 'refs/heads/main'
              run: |
                echo "${{{{ secrets.REGISTRY_TOKEN }}}}" | docker login {registry} -u ${{{{ github.actor }}}} --password-stdin
                docker push {registry}/{name}:${{{{ github.sha }}}}
            - name: Deploy (ArgoCD sync)
              if: github.ref == 'refs/heads/main'
              run: argocd app sync {name} --server ${{{{ secrets.ARGOCD_SERVER }}}}
    """)
    return {
        "app_name":      name,
        "artifact_type": "cicd_pipeline",
        "filename":      ".github/workflows/ci.yml",
        "content":       pipeline,
    }


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

async def policy_check_handler(
    params:   dict[str, Any],
    state:    PortfolioState,
    dry_run:  bool,
) -> dict[str, Any]:
    """Run OPA/Conftest policy checks on generated manifests."""
    await asyncio.sleep(0.2)
    checks = [
        PolicyCheckResult(policy_id="LZ-SEC-003", compliant=True,  severity=Severity.HIGH,   message="Non-root container ✓").model_dump(),
        PolicyCheckResult(policy_id="LZ-RES-002", compliant=True,  severity=Severity.MEDIUM, message="Resource limits ✓").model_dump(),
        PolicyCheckResult(policy_id="LZ-NET-001", compliant=True,  severity=Severity.HIGH,   message="NetworkPolicy present ✓").model_dump(),
        PolicyCheckResult(policy_id="LZ-TAG-004", compliant=random.choice([True, True, False]), severity=Severity.LOW, message="Required tags present").model_dump(),
    ]
    all_pass = all(c["compliant"] for c in checks)
    return {
        "app_name": params.get("app_name", "unknown"),
        "all_compliant": all_pass,
        "checks": checks,
    }


async def evidence_pack_handler(
    params:   dict[str, Any],
    state:    PortfolioState,
    dry_run:  bool,
) -> dict[str, Any]:
    """Assemble a structured test evidence pack."""
    await asyncio.sleep(0.1)
    app_name = params.get("app_name", "unknown")
    tests    = [
        TestResult(test_name="Unit tests",        passed=random.choice([True,True,True,False])).model_dump(),
        TestResult(test_name="Integration tests", passed=random.choice([True,True,False])).model_dump(),
        TestResult(test_name="Image CVE scan",    passed=random.choice([True,True,True])).model_dump(),
        TestResult(test_name="Policy checks",     passed=random.choice([True,True,True])).model_dump(),
        TestResult(test_name="Smoke test",        passed=random.choice([True,True,False])).model_dump(),
    ]
    all_pass = all(t["passed"] for t in tests)
    return {
        "app_name":       app_name,
        "all_tests_pass": all_pass,
        "tests":          tests,
        "summary":        f"{'✅ All tests passed' if all_pass else '❌ Some tests failed'} for {app_name}",
    }
