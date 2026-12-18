"""Contract tests for the k3d port map, Airflow Argo hook, and Argo CD App-of-Apps GitOps."""

from __future__ import annotations

from functools import cache
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
CLUSTER_YAML = REPO_ROOT / "infra" / "k3d" / "cluster.yaml"
AIRFLOW_VALUES_YAML = REPO_ROOT / "infra" / "airflow" / "values.yaml"
ARGOCD_UI_YAML = REPO_ROOT / "infra" / "argo" / "argocd-ui.yaml"
ARGO_WORKFLOWS_UI_YAML = REPO_ROOT / "infra" / "argo" / "argo-workflows-ui.yaml"
ARGO_WORKFLOWS_KUSTOMIZATION = (
    REPO_ROOT / "infra" / "argo" / "workflows-install" / "kustomization.yaml"
)
ROOT_APP_YAML = REPO_ROOT / "infra" / "argo" / "root-app.yaml"
APPS_DIR = REPO_ROOT / "infra" / "argo" / "apps"
PROJECT_YAML = APPS_DIR / "project.yaml"

REPO_URL = "https://github.com/1cadumagalhaes/orquestracao-em-escala-com-kubernetes.git"
AIRFLOW_REPO_URL = "https://airflow.apache.org"
GRAFANA_REPO_URL = "https://grafana.github.io/helm-charts"


@cache
def _load_docs(path: Path) -> tuple[dict[str, Any], ...]:
    docs = yaml.safe_load_all(path.read_text(encoding="utf-8"))
    return tuple(doc for doc in docs if isinstance(doc, dict))


def _find(docs: tuple[dict[str, Any], ...], *, kind: str, name: str) -> dict[str, Any]:
    matches = [
        doc
        for doc in docs
        if doc.get("kind") == kind and (doc.get("metadata") or {}).get("name") == name
    ]
    assert len(matches) == 1, f"expected 1 {kind}/{name}, found {len(matches)}"
    return matches[0]


def _all_apps() -> dict[str, dict[str, Any]]:
    apps: dict[str, dict[str, Any]] = {}
    for path in sorted(APPS_DIR.glob("*.yaml")):
        for doc in _load_docs(path):
            if doc.get("kind") == "Application":
                apps[doc["metadata"]["name"]] = doc
    return apps


def test_cluster_yaml_exposes_argocd_ui_port() -> None:
    cluster = yaml.safe_load(CLUSTER_YAML.read_text(encoding="utf-8"))
    ports = cluster["ports"]
    assert {"port": "127.0.0.1:18443:8443", "nodeFilters": ["loadbalancer"]} in ports
    assert {"port": "127.0.0.1:12746:2746", "nodeFilters": ["loadbalancer"]} in ports
    port_numbers = [entry["port"].split(":")[1] for entry in ports]
    assert port_numbers == ["18080", "18081", "13000", "19090", "18443", "12746"]


def test_airflow_migrate_job_is_argocd_sync_hook_with_delete_policy() -> None:
    values = yaml.safe_load(AIRFLOW_VALUES_YAML.read_text(encoding="utf-8"))
    migrate = values["migrateDatabaseJob"]
    assert migrate["enabled"] is True
    assert migrate["useHelmHooks"] is False
    annotations = migrate["jobAnnotations"]
    assert annotations["argocd.argoproj.io/hook"] == "Sync"
    assert annotations["argocd.argoproj.io/hook-delete-policy"] == "BeforeHookCreation"


def test_argocd_ui_manifest_exposes_insecure_server_on_8443() -> None:
    docs = _load_docs(ARGOCD_UI_YAML)
    assert len(docs) == 2
    cm = _find(docs, kind="ConfigMap", name="argocd-cmd-params-cm")
    assert cm["metadata"]["namespace"] == "argocd"
    assert cm["metadata"]["labels"] == {
        "app.kubernetes.io/part-of": "argocd",
        "app.kubernetes.io/owner": "cnpj-intel",
    }
    assert cm["data"]["server.insecure"] == "true"

    svc = _find(docs, kind="Service", name="argocd-ui")
    assert svc["metadata"]["namespace"] == "argocd"
    assert svc["metadata"]["labels"] == {
        "app.kubernetes.io/part-of": "argocd",
        "app.kubernetes.io/owner": "cnpj-intel",
    }
    assert svc["spec"]["type"] == "LoadBalancer"
    assert svc["spec"]["selector"] == {"app.kubernetes.io/name": "argocd-server"}
    assert svc["spec"]["ports"] == [
        {"name": "http", "port": 8443, "targetPort": 8080, "protocol": "TCP"}
    ]


def test_argo_workflows_ui_manifest_exposes_loadbalancer_on_2746() -> None:
    docs = _load_docs(ARGO_WORKFLOWS_UI_YAML)
    assert len(docs) == 1
    svc = _find(docs, kind="Service", name="argo-workflows-ui")
    assert svc["metadata"]["namespace"] == "argo"
    assert svc["metadata"]["labels"] == {
        "app.kubernetes.io/part-of": "argo-workflows",
        "app.kubernetes.io/owner": "cnpj-intel",
    }
    assert svc["spec"]["type"] == "LoadBalancer"
    assert svc["spec"]["selector"] == {"app": "argo-server"}
    assert svc["spec"]["ports"] == [
        {"name": "http", "port": 2746, "targetPort": 2746, "protocol": "TCP"}
    ]


def test_argo_workflows_kustomization_patches_argo_server_http_without_login() -> None:
    kustomization = yaml.safe_load(ARGO_WORKFLOWS_KUSTOMIZATION.read_text(encoding="utf-8"))
    patches = kustomization["patches"]
    assert len(patches) == 1
    patch_entry = patches[0]
    assert patch_entry["target"] == {
        "group": "apps",
        "version": "v1",
        "kind": "Deployment",
        "name": "argo-server",
    }
    patched_deploy = yaml.safe_load(patch_entry["patch"])
    containers = patched_deploy["spec"]["template"]["spec"]["containers"]
    server_container = next(c for c in containers if c["name"] == "argo-server")
    assert server_container["args"] == [
        "server",
        "--namespaced",
        "--auth-mode=server",
        "--secure=false",
    ]
    assert server_container["readinessProbe"]["httpGet"]["scheme"] == "HTTP"


def test_root_app_of_apps_points_to_apps_directory() -> None:
    app = _find(_load_docs(ROOT_APP_YAML), kind="Application", name="cnpj-platform")
    assert app["metadata"]["namespace"] == "argocd"
    assert app["metadata"]["labels"] == {
        "app.kubernetes.io/part-of": "argocd",
        "app.kubernetes.io/owner": "cnpj-intel",
    }
    spec = app["spec"]
    assert spec["project"] == "default"
    assert spec["source"] == {
        "repoURL": REPO_URL,
        "targetRevision": "main",
        "path": "infra/argo/apps",
    }
    assert spec["destination"] == {
        "server": "https://kubernetes.default.svc",
        "namespace": "argocd",
    }
    assert spec["syncPolicy"] == {
        "automated": {"prune": True, "selfHeal": True},
        "syncOptions": ["ServerSideApply=true"],
    }
    assert (REPO_ROOT / spec["source"]["path"]).is_dir()


def test_project_whitelists_repos_namespaces_and_cluster_resources() -> None:
    project = _find(_load_docs(PROJECT_YAML), kind="AppProject", name="cnpj-intel")
    assert project["metadata"]["namespace"] == "argocd"
    spec = project["spec"]
    assert spec["sourceRepos"] == [REPO_URL, AIRFLOW_REPO_URL, GRAFANA_REPO_URL]
    assert spec["destinations"] == [
        {"server": "https://kubernetes.default.svc", "namespace": ns}
        for ns in ("data", "airflow", "monitoring", "argo-demo", "argocd")
    ]
    assert spec["clusterResourceWhitelist"] == [
        {"group": "", "kind": "Namespace"},
        {"group": "rbac.authorization.k8s.io", "kind": "ClusterRole"},
        {"group": "rbac.authorization.k8s.io", "kind": "ClusterRoleBinding"},
    ]


def test_child_apps_waves_repos_charts_and_paths() -> None:
    apps_dir_names = sorted(path.name for path in APPS_DIR.glob("*.yaml"))
    assert apps_dir_names == [
        "airflow.yaml",
        "demo.yaml",
        "grafana.yaml",
        "monitoring.yaml",
        "project.yaml",
        "warehouse.yaml",
    ]
    apps = _all_apps()
    assert set(apps) == {
        "cnpj-warehouse",
        "cnpj-airflow",
        "cnpj-monitoring",
        "cnpj-grafana",
        "cnpj-argo-demo",
    }

    expected_waves = {
        "cnpj-warehouse": "0",
        "cnpj-airflow": "1",
        "cnpj-monitoring": "1",
        "cnpj-grafana": "1",
        "cnpj-argo-demo": "2",
    }
    for name, app in apps.items():
        assert app["metadata"]["namespace"] == "argocd"
        assert app["spec"]["project"] == "cnpj-intel"
        annotations = app["metadata"].get("annotations") or {}
        assert annotations["argocd.argoproj.io/sync-wave"] == expected_waves[name]
        assert app["spec"]["destination"]["server"] == "https://kubernetes.default.svc"

    # warehouse: plain directory with run-real patch excluded.
    warehouse = apps["cnpj-warehouse"]
    assert warehouse["spec"]["source"] == {
        "repoURL": REPO_URL,
        "targetRevision": "main",
        "path": "infra/warehouse",
        "directory": {"exclude": "*.patch.yaml"},
    }
    assert warehouse["spec"]["destination"]["namespace"] == "data"
    assert (REPO_ROOT / warehouse["spec"]["source"]["path"]).is_dir()

    # monitoring: plain directory with grafana-values.yaml excluded.
    monitoring = apps["cnpj-monitoring"]
    assert monitoring["spec"]["source"] == {
        "repoURL": REPO_URL,
        "targetRevision": "main",
        "path": "infra/observability",
        "directory": {"exclude": "grafana-values.yaml"},
    }
    assert monitoring["spec"]["destination"]["namespace"] == "monitoring"
    assert (REPO_ROOT / monitoring["spec"]["source"]["path"]).is_dir()

    # demo: plain directory.
    demo = apps["cnpj-argo-demo"]
    assert demo["spec"]["source"] == {
        "repoURL": REPO_URL,
        "targetRevision": "main",
        "path": "infra/argo/demo",
    }
    assert demo["spec"]["destination"]["namespace"] == "argo-demo"
    assert (REPO_ROOT / demo["spec"]["source"]["path"]).is_dir()

    # airflow & grafana: Helm chart + repo ref for values.
    for name, chart_repo, chart, version, release, values_path, namespace in (
        (
            "cnpj-airflow",
            AIRFLOW_REPO_URL,
            "airflow",
            "1.22.0",
            "airflow",
            "infra/airflow/values.yaml",
            "airflow",
        ),
        (
            "cnpj-grafana",
            GRAFANA_REPO_URL,
            "grafana",
            "8.11.3",
            "grafana",
            "infra/observability/grafana-values.yaml",
            "monitoring",
        ),
    ):
        app = apps[name]
        assert app["spec"]["destination"]["namespace"] == namespace
        sources = app["spec"]["sources"]
        assert len(sources) == 2
        assert sources[0] == {
            "repoURL": chart_repo,
            "chart": chart,
            "targetRevision": version,
            "helm": {
                "releaseName": release,
                "valueFiles": [f"$values/{values_path}"],
            },
        }
        assert sources[1] == {
            "repoURL": REPO_URL,
            "targetRevision": "main",
            "ref": "values",
        }
        assert (REPO_ROOT / values_path).is_file()

    for app in apps.values():
        sync_policy = app["spec"]["syncPolicy"]
        assert sync_policy["automated"] == {"prune": True, "selfHeal": True}
        assert sync_policy["syncOptions"] == ["CreateNamespace=true", "ServerSideApply=true"]


def test_gitops_stack_excludes_fundamentals_and_secrets() -> None:
    gitops_files = [ROOT_APP_YAML, PROJECT_YAML, *sorted(APPS_DIR.glob("*.yaml"))]
    for path in gitops_files:
        text = path.read_text(encoding="utf-8")
        assert "fundamentals" not in text
        assert "/secrets/" not in text
        assert "kind: Secret" not in text

    # Platform secrets remain imperative (cnpj-lab), never declared in GitOps paths.
    for directory in ("infra/warehouse", "infra/observability", "infra/airflow", "infra/argo/demo"):
        for path in (REPO_ROOT / directory).glob("*.yaml"):
            for doc in _load_docs(path):
                assert doc.get("kind") != "Secret", f"Secret manifest not allowed: {path}"
