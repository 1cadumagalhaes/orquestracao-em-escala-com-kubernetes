"""Isolated unit tests for cnpj_intel.lab.{preflight,cluster,secrets,deploy}."""

from __future__ import annotations

import base64
import json
import re
import stat
import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from cnpj_intel.lab import cli as lab_cli
from cnpj_intel.lab import cluster as lab_cluster
from cnpj_intel.lab import deploy as lab_deploy
from cnpj_intel.lab import smoke as lab_smoke
from cnpj_intel.lab import tailnet as lab_tailnet
from cnpj_intel.lab.cluster import build_and_push_image, render_k3d_config
from cnpj_intel.lab.config import LOCAL_URLS, LabError, LabPaths, repo_identity
from cnpj_intel.lab.deploy import VALID_MODULES, deploy_airflow, deploy_argo, resolve_modules
from cnpj_intel.lab.preflight import (
    DEFAULT_PORTS,
    check_binaries,
    check_docker_daemon,
    check_inotify,
    check_ports,
    check_repo_filesystem,
    detect_wsl2,
)
from cnpj_intel.lab.secrets import (
    SECRET_GENERATORS,
    build_airflow_secrets,
    build_postgres_exporter_secret,
    build_warehouse_secrets,
    ensure_local_secrets,
)
from cnpj_intel.lab.smoke import (
    EXPECTED_ARGOCD_APPS,
    SMOKE_TARGETS,
    run_native_backfill,
    smoke_argo,
    smoke_backfill,
    smoke_observability,
)
from cnpj_intel.lab.tailnet import (
    disable_serve,
    enable_serve,
    ports_for_modules,
    tailnet_dns_name,
    tailnet_urls,
)


def _proc(
    returncode: int = 0, stdout: str = "", stderr: str = ""
) -> subprocess.CompletedProcess[str]:
    return subprocess.CompletedProcess(
        args=["cmd"], returncode=returncode, stdout=stdout, stderr=stderr
    )


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Linux version 6.8.0-generic (gcc)", False),
        ("Linux version 5.15.167.4-microsoft-standard-WSL2", True),
        ("Linux version 6.6.0-WSL2", True),
    ],
)
def test_detect_wsl2(text: str, expected: bool) -> None:
    assert detect_wsl2(text) is expected


def test_check_repo_filesystem(tmp_path: Path) -> None:
    assert check_repo_filesystem(Path("/mnt/c/work/repo"), is_wsl2=True).status == "fail"
    assert check_repo_filesystem(Path("/mnt/c/work/repo"), is_wsl2=False).status == "ok"
    assert check_repo_filesystem(tmp_path, is_wsl2=True).status == "ok"
    assert check_repo_filesystem(tmp_path, is_wsl2=False).status == "ok"


def test_check_binaries_missing_tools_point_to_bootstrap_scripts() -> None:
    """A missing tool must name the repo bootstrap that installs it.

    The preflight is the first command a student runs; telling them to fetch a bare
    binary by hand bypasses the pinned, checksum-verified toolchain in tools/wsl.
    """

    def only_docker(name: str) -> str | None:
        return "/usr/bin/docker" if name == "docker" else None

    by_name = {item.name: item for item in check_binaries(which_fn=only_docker)}

    for binary in ("k3d", "kubectl", "helm"):
        assert by_name[f"bin:{binary}"].status == "fail"
        assert "02-install-k8s-tools.sh" in by_name[f"bin:{binary}"].detail
    # docker and git come from elsewhere; the k8s-tools script must not claim them.
    assert "02-install-k8s-tools.sh" not in by_name["bin:docker"].detail
    assert "02-install-k8s-tools.sh" not in by_name["bin:git"].detail
    assert by_name["bin:kubeconform"].status == "warn"
    assert "02-install-k8s-tools.sh" in by_name["bin:kubeconform"].detail
    assert by_name["bin:dbt"].status == "warn"
    assert "03-install-python-dbt.sh" in by_name["bin:dbt"].detail


def test_check_binaries_wsl_interop_and_optional_tools() -> None:
    def all_linux_with_fusion(name: str) -> str | None:
        return f"/usr/local/bin/{name}"

    for version_output in ("dbt-fusion 2.0.4\n", "dbt 2.0.18\n"):
        res_ok = check_binaries(
            which_fn=all_linux_with_fusion,
            is_wsl2=True,
            run_fn=lambda _cmd, _out=version_output, **_kw: _proc(0, stdout=_out),
        )
        assert all(item.status == "ok" for item in res_ok)

    res_core = check_binaries(
        which_fn=all_linux_with_fusion,
        is_wsl2=True,
        run_fn=lambda _cmd, **_kw: _proc(0, stdout="Core:\n  - installed: 1.9.0\n"),
    )
    core_dbt = {item.name: item for item in res_core}["bin:dbt"]
    assert core_dbt.status == "warn"
    assert "dbt-fusion was not detected" in core_dbt.detail

    def wsl_exe_and_missing_optional(name: str) -> str | None:
        if name == "kubectl":
            return "/mnt/c/Program Files/kubectl.exe"
        if name in {"kubeconform", "dbt"}:
            return None
        return f"/usr/bin/{name}"

    res_mixed = check_binaries(which_fn=wsl_exe_and_missing_optional, is_wsl2=True)
    by_name = {item.name: item for item in res_mixed}
    assert by_name["bin:kubectl"].status == "fail"
    assert "Windows executable" in by_name["bin:kubectl"].detail
    assert by_name["bin:kubeconform"].status == "warn"
    assert by_name["bin:dbt"].status == "warn"
    assert by_name["bin:docker"].status == "ok"


def test_check_docker_daemon_variants() -> None:
    unreachable = check_docker_daemon(run_fn=lambda _cmd, **_kw: _proc(1, stderr="cannot connect"))
    assert len(unreachable) == 1
    assert unreachable[0].status == "fail"

    low_mem_payload = json.dumps({"MemTotal": 4 * 1024**3, "Architecture": "x86_64"})
    low_mem = check_docker_daemon(run_fn=lambda _cmd, **_kw: _proc(0, stdout=low_mem_payload))
    by_name = {item.name: item for item in low_mem}
    assert by_name["docker_daemon"].status == "ok"
    assert by_name["docker_memory"].status == "warn"
    assert ".wslconfig" in by_name["docker_memory"].detail
    assert by_name["docker_arch"].status == "ok"
    assert "amd64" in by_name["docker_arch"].detail

    ok_payload = json.dumps({"MemTotal": 8 * 1024**3, "Architecture": "aarch64"})
    ok_res = check_docker_daemon(run_fn=lambda _cmd, **_kw: _proc(0, stdout=ok_payload))
    by_name_ok = {item.name: item for item in ok_res}
    assert by_name_ok["docker_memory"].status == "ok"
    assert "arm64" in by_name_ok["docker_arch"].detail


def test_check_inotify() -> None:
    low = check_inotify(read_text_fn=lambda p: "128\n" if "instances" in p.name else "8192\n")
    assert low.status == "warn"

    high = check_inotify(read_text_fn=lambda p: "512\n" if "instances" in p.name else "524288\n")
    assert high.status == "ok"

    def raise_oserror(_path: Path) -> str:
        raise OSError("unreadable")

    skipped = check_inotify(read_text_fn=raise_oserror)
    assert skipped.status == "ok"


def test_check_ports() -> None:
    down = check_ports(
        (18080, 18081),
        cluster_running_fn=lambda: False,
        bind_fn=lambda port: port != 18080,
    )
    assert down[0].status == "fail"
    assert down[1].status == "ok"

    up = check_ports(
        (18080, 18081),
        cluster_running_fn=lambda: True,
        bind_fn=lambda port: port != 18080,
    )
    assert up[0].status == "ok"
    assert "running" in up[0].detail
    assert up[1].status == "ok"


def test_repo_identity_and_render_k3d_config(tmp_path: Path) -> None:
    rid = repo_identity(tmp_path)
    assert len(rid) == 16
    assert int(rid, 16) >= 0
    assert repo_identity(tmp_path) == rid

    dags_dir = tmp_path / "dags"
    git_dir = tmp_path / "git-origin"
    dags_dir.mkdir()
    git_dir.mkdir()
    template = Path(__file__).resolve().parents[1] / "infra" / "k3d" / "cluster.yaml"
    output = tmp_path / "out" / "cluster.yaml"

    rendered_path = render_k3d_config(template, output, tmp_path, dags_dir, git_dir, rid)
    text = rendered_path.read_text(encoding="utf-8")
    assert "__DAGS_PATH__" not in text
    assert "__GIT_ORIGIN_PATH__" not in text
    assert "__REPO_ID__" not in text
    assert str(dags_dir.resolve()) in text
    assert str(git_dir.resolve()) in text
    assert f"cnpj-intel.lab/repo={rid}" in text

    bad_dags = tmp_path / "bad:dir"
    bad_dags.mkdir()
    with pytest.raises(LabError, match="Unsupported character"):
        render_k3d_config(template, output, tmp_path, bad_dags, git_dir, rid)

    bad_template = tmp_path / "bad-cluster.yaml"
    bad_template.write_text("kind: Simple\n", encoding="utf-8")
    with pytest.raises(LabError, match="Expected placeholder"):
        render_k3d_config(bad_template, output, tmp_path, dags_dir, git_dir, rid)


def test_secrets_generation_and_payload_builders(tmp_path: Path) -> None:
    secrets_dir = tmp_path / "secrets"
    first = ensure_local_secrets(secrets_dir)
    assert set(first.keys()) == set(SECRET_GENERATORS.keys())

    for filename, value in first.items():
        path = secrets_dir / filename
        assert path.is_file()
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
        raw = path.read_text(encoding="utf-8")
        assert not raw.endswith("\n")
        assert raw == value

    # Valid URL-safe base64 32-byte Fernet key and 64-char hex encryption key.
    fernet_raw = base64.urlsafe_b64decode(first["airflow-fernet-key"].encode("ascii"))
    assert len(fernet_raw) == 32
    assert len(first["whodb-encryption-key"]) == 64
    int(first["whodb-encryption-key"], 16)

    # Idempotent across calls.
    second = ensure_local_secrets(secrets_dir)
    assert second == first

    warehouse_secrets = build_warehouse_secrets(first)
    assert set(warehouse_secrets.keys()) == {"postgres-bootstrap", "whodb-profiles"}
    profiles = json.loads(warehouse_secrets["whodb-profiles"]["postgres"])
    assert [p["alias"] for p in profiles] == ["warehouse", "airflow", "keda_queue"]
    assert warehouse_secrets["whodb-profiles"]["encryption-key"] == first["whodb-encryption-key"]

    airflow_secrets = build_airflow_secrets(first)
    assert set(airflow_secrets.keys()) == {
        "airflow-metadata",
        "airflow-warehouse-conn",
        "airflow-admin-auth",
        "airflow-fernet",
        "airflow-api-secret",
        "airflow-jwt-secret",
        "airflow-webserver-secret",
    }
    auth_json = json.loads(airflow_secrets["airflow-admin-auth"]["simple-auth-passwords.json"])
    assert auth_json == {"admin": first["airflow-admin-password"]}


def test_build_postgres_exporter_secret_url_encodes_password() -> None:
    payload = build_postgres_exporter_secret({"postgres-password": "p@ss:w/ord#?%"})

    assert payload == {
        "dsn": (
            "postgresql://postgres:p%40ss%3Aw%2Ford%23%3F%25"
            "@postgres.data.svc.cluster.local:5432/postgres?sslmode=disable"
        )
    }


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("core", ["warehouse", "airflow"]),
        ("all", list(VALID_MODULES)),
        ("argo,warehouse,keda", ["warehouse", "keda", "argo"]),
        (["observability", "airflow"], ["airflow", "observability"]),
        ("", ["warehouse", "airflow"]),
    ],
)
def test_resolve_modules_valid(raw: str | list[str], expected: list[str]) -> None:
    assert resolve_modules(raw) == expected


def test_resolve_modules_rejects_unknown() -> None:
    with pytest.raises(LabError, match="Unknown module"):
        resolve_modules("warehouse,nonexistent")


def test_deploy_airflow_overrides_all_image_tags(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    paths = LabPaths.from_root(tmp_path)
    secrets = ensure_local_secrets(tmp_path / "secrets")
    captured_cmds: list[list[str]] = []

    monkeypatch.setattr(lab_deploy, "_ensure_namespace", lambda _paths, _ns: None)
    monkeypatch.setattr(lab_deploy, "apply_k8s_secret", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(lab_deploy, "_rollout_status", lambda *_args, **_kwargs: None)

    def fake_run_cmd(cmd: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
        captured_cmds.append(list(cmd))
        return _proc(0)

    monkeypatch.setattr(lab_deploy, "run_cmd", fake_run_cmd)

    deploy_airflow(paths, secrets, "sha-abc1234")

    helm_upgrade = next(cmd for cmd in captured_cmds if cmd[:3] == ["helm", "upgrade", "--install"])
    set_pairs = [helm_upgrade[i + 1] for i, flag in enumerate(helm_upgrade) if flag == "--set"]
    assert "defaultAirflowTag=sha-abc1234" in set_pairs
    assert "images.airflow.tag=sha-abc1234" in set_pairs
    assert "images.pod_template.tag=sha-abc1234" in set_pairs


def test_smoke_targets_orders_backfill_after_pipeline() -> None:
    assert SMOKE_TARGETS.index("backfill") == SMOKE_TARGETS.index("pipeline") + 1
    assert SMOKE_TARGETS == (
        "warehouse",
        "airflow",
        "pipeline",
        "backfill",
        "keda",
        "observability",
        "argo",
    )


@pytest.mark.parametrize(
    ("from_date", "to_date", "max_active_runs"),
    [
        ("2026-13-01", "2026-10-01", 1),
        ("2026-09-01", "not-a-date", 1),
        ("20260901", "2026-10-01", 1),
        ("2026-10-01", "2026-09-01", 1),
        ("2026-09-01", "2026-10-01", 0),
    ],
)
def test_run_native_backfill_validates_inputs(
    tmp_path: Path, from_date: str, to_date: str, max_active_runs: int
) -> None:
    paths = LabPaths.from_root(tmp_path)
    with pytest.raises(LabError):
        run_native_backfill(
            paths,
            from_date=from_date,
            to_date=to_date,
            max_active_runs=max_active_runs,
        )


def test_run_native_backfill_dry_run_skips_unpause_and_polling(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    paths = LabPaths.from_root(tmp_path)
    calls: list[list[str]] = []

    def fake_airflow_cli(_paths: LabPaths, args: list[str], **_kwargs: object) -> str:
        calls.append(list(args))
        return "Dry run complete"

    monkeypatch.setattr(lab_smoke, "_airflow_cli", fake_airflow_cli)

    summary = run_native_backfill(
        paths,
        from_date="2026-09-01",
        to_date="2026-10-01",
        mode="demo",
        dry_run=True,
    )

    assert len(calls) == 1
    assert calls[0][:2] == ["backfill", "create"]
    assert "2026-09-01T00:00:00Z" in calls[0]
    assert "2026-10-01T00:00:00Z" in calls[0]
    assert "--dry-run" in calls[0]
    assert "--dag-run-conf" in calls[0]
    assert "--run-on-latest-version" not in calls[0]
    assert "--no-run-on-latest-version" not in calls[0]
    assert "Dry run complete" in summary


@pytest.mark.parametrize(
    ("run_on_latest_version", "expected_flag", "unexpected_flag"),
    [
        (True, "--run-on-latest-version", "--no-run-on-latest-version"),
        (False, "--no-run-on-latest-version", "--run-on-latest-version"),
    ],
)
def test_run_native_backfill_run_on_latest_version_flags(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    run_on_latest_version: bool,
    expected_flag: str,
    unexpected_flag: str,
) -> None:
    paths = LabPaths.from_root(tmp_path)
    calls: list[list[str]] = []

    def fake_airflow_cli(_paths: LabPaths, args: list[str], **_kwargs: object) -> str:
        calls.append(list(args))
        return "Dry run complete"

    monkeypatch.setattr(lab_smoke, "_airflow_cli", fake_airflow_cli)

    run_native_backfill(
        paths,
        run_on_latest_version=run_on_latest_version,
        dry_run=True,
    )

    assert len(calls) == 1
    assert expected_flag in calls[0]
    assert unexpected_flag not in calls[0]


def test_run_native_backfill_wait_handles_tz_offset_and_fails_fast(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    paths = LabPaths.from_root(tmp_path)
    calls: list[list[str]] = []
    poll_responses = iter(
        [
            json.dumps(
                [
                    {
                        "run_id": "backfill__2026-09",
                        "logical_date": "2026-09-01T03:00:00+00:00",
                        "state": "success",
                    },
                    {
                        "run_id": "backfill__2026-10",
                        "logical_date": "2026-10-01T03:00:00+00:00",
                        "state": "running",
                    },
                ]
            ),
            json.dumps(
                [
                    {
                        "run_id": "backfill__2026-09",
                        "logical_date": "2026-09-01T03:00:00+00:00",
                        "state": "success",
                    },
                    {
                        "run_id": "backfill__2026-10",
                        "logical_date": "2026-10-01T03:00:00+00:00",
                        "state": "success",
                    },
                ]
            ),
        ]
    )

    def fake_airflow_cli(_paths: LabPaths, args: list[str], **_kwargs: object) -> str:
        calls.append(list(args))
        if args[:2] == ["dags", "list-runs"]:
            return next(poll_responses)
        return "created"

    monkeypatch.setattr(lab_smoke, "_airflow_cli", fake_airflow_cli)
    monkeypatch.setattr(lab_smoke.time, "sleep", lambda _s: None)

    summary = run_native_backfill(
        paths,
        from_date="2026-09-01",
        to_date="2026-10-01",
        wait=True,
        timeout_s=60,
    )
    assert calls[0] == ["dags", "unpause", "cnpj_pipeline"]
    assert calls[1][:2] == ["backfill", "create"]
    assert "months=2026-09,2026-10 succeeded" in summary

    def fail_fast_cli(_paths: LabPaths, args: list[str], **_kwargs: object) -> str:
        if args[:2] == ["dags", "list-runs"]:
            return json.dumps(
                [
                    {
                        "run_id": "backfill__2026-09",
                        "logical_date": "2026-09-01T03:00:00+00:00",
                        "state": "failed",
                    },
                ]
            )
        return "created"

    monkeypatch.setattr(lab_smoke, "_airflow_cli", fail_fast_cli)
    with pytest.raises(LabError, match="2026-09 failed"):
        run_native_backfill(
            paths,
            from_date="2026-09-01",
            to_date="2026-10-01",
            wait=True,
            timeout_s=60,
        )


def test_smoke_backfill_reconciles_three_months(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    paths = LabPaths.from_root(tmp_path)
    monkeypatch.setattr(
        lab_smoke,
        "run_native_backfill",
        lambda *_args, **_kwargs: "backfill (cnpj_pipeline 2026-09-01..2026-10-01, mode=demo): ok",
    )
    monkeypatch.setattr(
        lab_smoke,
        "_psql",
        lambda *_args, **_kwargs: "2026-09=2000\n2026-10=2000\n2026-11=2000",
    )

    summary = smoke_backfill(paths)
    assert "6000" in summary

    monkeypatch.setattr(
        lab_smoke,
        "_psql",
        lambda *_args, **_kwargs: "2026-09=2000\n2026-11=2000",
    )
    with pytest.raises(LabError, match="reconciliation mismatch"):
        smoke_backfill(paths)


def test_parse_airflow_json_ignores_warning_banner() -> None:
    raw = (
        "2026-12-10T03:54:39Z [warning  ] Could not import graphviz.\n"
        "Run `pip install graphviz` [py.warnings]\n"
        '[{"dag_id": "cnpj_pipeline", "state": "success"}]\n'
    )
    assert lab_smoke._parse_airflow_json(raw) == [{"dag_id": "cnpj_pipeline", "state": "success"}]
    assert lab_smoke._parse_airflow_json("") == []


def test_psql_uses_stdin_when_variables_provided(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    paths = LabPaths.from_root(tmp_path)
    captured: list[tuple[list[str], str | None]] = []

    def fake_kubectl(
        _paths: LabPaths, args: list[str], *, input_text: str | None = None, **_kwargs: object
    ) -> subprocess.CompletedProcess[str]:
        captured.append((list(args), input_text))
        return _proc(0, stdout="2|2\n")

    monkeypatch.setattr(lab_smoke, "_kubectl", fake_kubectl)

    out = lab_smoke._psql(
        paths,
        "keda",
        "keda_queue",
        "SELECT COUNT(*) FROM validation_jobs WHERE id IN (:id1, :id2)",
        variables={"id1": "1", "id2": "2"},
    )
    assert out == "2|2"
    args, input_text = captured[0]
    assert args[:2] == ["exec", "-i"]
    assert args[-2:] == ["-f", "-"]
    assert input_text == "SELECT COUNT(*) FROM validation_jobs WHERE id IN (:id1, :id2);\n"


class _FakeResponse:
    def __init__(self, payload: object, status_code: int = 200) -> None:
        self._payload = payload
        self.status_code = status_code

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise AssertionError(f"unexpected status {self.status_code}")

    def json(self) -> object:
        return self._payload


def _query_payload(value: str) -> dict[str, object]:
    return {"data": {"result": [{"value": [0, value]}]}}


def test_deploy_observability_applies_all_manifests_and_restarts_prometheus(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    paths = LabPaths.from_root(tmp_path)
    secrets = {
        "postgres-password": "pw-pg",
        "grafana-admin-password": "pw",
        "grafana-db-password": "pw-ro",
    }
    kubectl_args: list[list[str]] = []
    rollouts: list[tuple[str, str]] = []
    run_cmds: list[list[str]] = []
    secrets_applied: list[str] = []

    monkeypatch.setattr(
        lab_deploy,
        "_kubectl",
        lambda _paths, args, **_kwargs: kubectl_args.append(list(args)) or _proc(0),
    )
    monkeypatch.setattr(
        lab_deploy,
        "_rollout_status",
        lambda _paths, ns, resource, **_kwargs: rollouts.append((ns, resource)),
    )
    monkeypatch.setattr(
        lab_deploy, "run_cmd", lambda cmd, **_kwargs: run_cmds.append(list(cmd)) or _proc(0)
    )
    monkeypatch.setattr(
        lab_deploy,
        "apply_k8s_secret",
        lambda _kubeconfig, _ctx, _ns, name, _data: secrets_applied.append(name),
    )

    lab_deploy.deploy_observability(paths, secrets)

    applied = [args[args.index("-f") + 1] for args in kubectl_args if "apply" in args]
    assert [Path(item).name for item in applied] == [
        "prometheus.yaml",
        "kube-state-metrics.yaml",
        "postgres-exporter.yaml",
        "dashboards.yaml",
    ]
    assert all(Path(item).parent == paths.root / "infra/observability" for item in applied)
    assert ["-n", "monitoring", "rollout", "restart", "deployment/prometheus"] in kubectl_args
    assert rollouts == [
        ("monitoring", "deployment/prometheus"),
        ("monitoring", "deployment/kube-state-metrics"),
        ("monitoring", "deployment/postgres-exporter"),
        ("monitoring", "deployment/grafana"),
    ]
    # O datasource do Postgres e o DSN do exporter vêm por Secret (sem senha em ConfigMap).
    assert secrets_applied == [
        "postgres-exporter-auth",
        "grafana-admin-auth",
        "grafana-postgres-datasource",
    ]
    helm_upgrade = next(cmd for cmd in run_cmds if cmd[:3] == ["helm", "upgrade", "--install"])
    assert helm_upgrade[3] == "grafana"
    assert "grafana/grafana" in helm_upgrade


def _install_observability_fakes(
    monkeypatch: pytest.MonkeyPatch,
    dashboard_uids: list[str],
    *,
    node_ready_value: str = "1",
) -> tuple[list[str], list[str]]:
    queries: list[str] = []
    client_paths: list[str] = []

    def fake_get(
        url: str, params: dict[str, str] | None = None, **_kwargs: object
    ) -> _FakeResponse:
        if url.endswith("/api/v1/query"):
            assert params is not None
            query = params["query"]
            queries.append(query)
            if query == "cnpj_pipeline_mart_estabelecimentos":
                return _FakeResponse(_query_payload("1750"))
            if query == "airflow_dagbag_size":
                return _FakeResponse(_query_payload("4"))
            if 'kube_node_status_condition{condition="Ready",status="true"}' in query:
                return _FakeResponse(_query_payload(node_ready_value))
            if query == "pg_up":
                return _FakeResponse(_query_payload("1"))
            raise AssertionError(f"unexpected PromQL: {query}")
        if url.endswith("/api/v1/alerts"):
            return _FakeResponse(
                {
                    "data": {
                        "alerts": [
                            {"state": "pending", "labels": {"alertname": "OutraAlerta"}},
                            {
                                "state": "firing",
                                "labels": {"alertname": "CnpjMartEstabelecimentosAtivos"},
                            },
                        ]
                    }
                }
            )
        raise AssertionError(f"unexpected Prometheus URL: {url}")

    class _FakeClient:
        def __init__(self, *_args: object, auth: tuple[str, str] | None = None, **_kwargs: object):
            assert auth == ("admin", "s3cr3t-pw")

        def __enter__(self) -> _FakeClient:
            return self

        def __exit__(self, *_exc: object) -> bool:
            return False

        def get(
            self, url: str, params: dict[str, str] | None = None, **_kwargs: object
        ) -> _FakeResponse:
            client_paths.append(url)
            if url.endswith("/api/health"):
                return _FakeResponse({}, status_code=200)
            if url.endswith("/api/datasources/uid/prometheus"):
                return _FakeResponse({"type": "prometheus", "uid": "prometheus"})
            if url.endswith("/api/datasources/uid/cnpj-warehouse"):
                return _FakeResponse(
                    {
                        "type": "grafana-postgresql-datasource",
                        "uid": "cnpj-warehouse",
                        "user": "grafana_ro",
                    }
                )
            if url.endswith("/api/search"):
                assert params == {"type": "dash-db"}
                return _FakeResponse([{"uid": uid} for uid in dashboard_uids])
            raise AssertionError(f"unexpected Grafana URL: {url}")

    monkeypatch.setattr(lab_smoke.httpx, "get", fake_get)
    monkeypatch.setattr(lab_smoke.httpx, "Client", _FakeClient)
    monkeypatch.setattr(lab_smoke.time, "sleep", lambda _s: None)
    return queries, client_paths


def _write_grafana_password(paths: LabPaths) -> None:
    paths.secrets_dir.mkdir(parents=True, exist_ok=True)
    paths.secrets_dir.chmod(0o700)
    (paths.secrets_dir / "grafana-admin-password").write_text("s3cr3t-pw\n", encoding="utf-8")


def test_smoke_observability_checks_three_metrics_three_dashboards_and_alert(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    paths = LabPaths.from_root(tmp_path)
    _write_grafana_password(paths)
    queries, client_paths = _install_observability_fakes(
        monkeypatch,
        ["cnpj-demo", "cnpj-mart", "airflow-health", "kubernetes-health", "postgres-health"],
    )

    summary = smoke_observability(paths)

    assert set(queries) == {
        "cnpj_pipeline_mart_estabelecimentos",
        "airflow_dagbag_size",
        'sum(kube_node_status_condition{condition="Ready",status="true"})',
        "pg_up",
    }
    assert "/api/health" in " ".join(client_paths)
    assert any(path.endswith("/api/datasources/uid/prometheus") for path in client_paths)
    assert any(path.endswith("/api/search") for path in client_paths)
    assert "cnpj-demo, cnpj-mart, airflow-health, kubernetes-health, postgres-health" in summary
    assert "pg_up=1.0" in summary
    assert "CnpjMartEstabelecimentosAtivos" in summary
    log_text = paths.alerts_log.read_text(encoding="utf-8")
    assert "CnpjMartEstabelecimentosAtivos" in log_text
    assert "value=1750.0" in log_text
    assert "s3cr3t-pw" not in log_text


def test_smoke_observability_fails_when_kubernetes_health_dashboard_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    paths = LabPaths.from_root(tmp_path)
    _write_grafana_password(paths)
    _install_observability_fakes(monkeypatch, ["cnpj-demo", "airflow-health"])

    with pytest.raises(LabError, match="kubernetes-health"):
        smoke_observability(paths)
    assert not paths.alerts_log.exists()


def test_smoke_observability_fails_when_health_metric_stays_zero(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    paths = LabPaths.from_root(tmp_path)
    _write_grafana_password(paths)
    _install_observability_fakes(
        monkeypatch,
        ["cnpj-demo", "cnpj-mart", "airflow-health", "kubernetes-health", "postgres-health"],
        node_ready_value="0",
    )
    ticks = iter(range(0, 1000, 10))
    monkeypatch.setattr(lab_smoke.time, "monotonic", lambda: float(next(ticks, 10_000)))

    with pytest.raises(LabError, match="kube_node_status_condition"):
        smoke_observability(paths)


# --- tailnet (tailscale serve) -------------------------------------------------


def test_ports_for_modules_follows_requested_order() -> None:
    assert ports_for_modules(["airflow", "warehouse"]) == [18080, 18081]
    assert ports_for_modules(["warehouse", "observability"]) == [18081, 13000, 19090]


def test_ports_for_modules_rejects_modules_without_ports() -> None:
    with pytest.raises(LabError, match="Nenhum módulo selecionado"):
        ports_for_modules(["keda", "fundamentals"])


def test_tailnet_dns_name_strips_trailing_dot(monkeypatch: pytest.MonkeyPatch) -> None:
    payload = json.dumps(
        {"BackendState": "Running", "Self": {"DNSName": "desktop-1.tail2f4647.ts.net."}}
    )
    monkeypatch.setattr(lab_tailnet, "run_cmd", lambda *_a, **_k: _proc(stdout=payload))

    assert tailnet_dns_name() == "desktop-1.tail2f4647.ts.net"


@pytest.mark.parametrize(
    ("payload", "match"),
    [
        ({"BackendState": "NeedsLogin", "Self": {"DNSName": "host.ts.net."}}, "não está conectado"),
        ({"BackendState": "Running", "Self": {}}, "sem DNSName"),
        ({"BackendState": "Running"}, "sem DNSName"),
    ],
)
def test_tailnet_dns_name_rejects_unusable_status(
    payload: dict[str, object], match: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(lab_tailnet, "run_cmd", lambda *_a, **_k: _proc(stdout=json.dumps(payload)))

    with pytest.raises(LabError, match=match):
        tailnet_dns_name()


def test_enable_serve_publishes_each_port_over_https(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: list[list[str]] = []

    def fake_run_cmd(cmd: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
        captured.append(list(cmd))
        return _proc(0)

    monkeypatch.setattr(lab_tailnet, "run_cmd", fake_run_cmd)

    enable_serve([18080, 18081])

    assert captured == [
        [
            "tailscale",
            "serve",
            "--bg",
            "--yes",
            "--https=18080",
            "http://127.0.0.1:18080",
        ],
        [
            "tailscale",
            "serve",
            "--bg",
            "--yes",
            "--https=18081",
            "http://127.0.0.1:18081",
        ],
    ]


def test_disable_serve_turns_off_each_port_without_failing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: list[tuple[list[str], bool]] = []

    def fake_run_cmd(cmd: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        captured.append((list(cmd), bool(kwargs.get("check", True))))
        return _proc(1, stderr="not served")

    monkeypatch.setattr(lab_tailnet, "run_cmd", fake_run_cmd)

    disable_serve([13000])

    assert captured == [(["tailscale", "serve", "--https=13000", "off"], False)]


def test_tailnet_urls_labels_known_ports() -> None:
    assert tailnet_urls([18080, 13000, 9999], "host.ts.net") == [
        ("Airflow UI / API", "https://host.ts.net:18080"),
        ("Grafana", "https://host.ts.net:13000"),
        ("porta 9999", "https://host.ts.net:9999"),
    ]


def test_argo_cd_ui_url_port_and_tailnet_mapping() -> None:
    assert ("Argo CD UI", "http://127.0.0.1:18443") in LOCAL_URLS
    assert ("Argo Workflows UI", "http://127.0.0.1:12746") in LOCAL_URLS
    assert 18443 in DEFAULT_PORTS
    assert 12746 in DEFAULT_PORTS
    assert ports_for_modules(["argo"]) == [18443, 12746]
    assert tailnet_urls([18443, 12746], "host.ts.net") == [
        ("Argo CD UI", "https://host.ts.net:18443"),
        ("Argo Workflows UI", "https://host.ts.net:12746"),
    ]


def test_build_and_push_image_pushes_latest_tag(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "dags").mkdir()
    commands: list[list[str]] = []

    def fake_run_cmd(cmd: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
        commands.append(list(cmd))
        if cmd[:1] == ["git"] and "--short" in cmd:
            return _proc(0, stdout="abc1234\n")
        return _proc(0)

    monkeypatch.setattr(lab_cluster, "run_cmd", fake_run_cmd)

    tag = build_and_push_image(tmp_path)

    assert tag == "abc1234"
    build_cmd = next(cmd for cmd in commands if cmd[:2] == ["docker", "build"])
    reg_latest = "k3d-cnpj-registry.localhost:5111/cnpj-intel-airflow:latest"
    local_latest = "localhost:5111/cnpj-intel-airflow:latest"
    build_tags = [build_cmd[i + 1] for i, flag in enumerate(build_cmd) if flag == "-t"]
    assert reg_latest in build_tags
    assert local_latest in build_tags
    pushes = [cmd[2] for cmd in commands if cmd[:2] == ["docker", "push"]]
    assert "localhost:5111/cnpj-intel-airflow:abc1234" in pushes
    assert local_latest in pushes


def test_deploy_argo_applies_platform_secrets_ui_and_root_app(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    paths = LabPaths.from_root(tmp_path)
    secrets = ensure_local_secrets(tmp_path / "secrets")
    namespaces: list[str] = []
    kubectl_args: list[list[str]] = []
    rollouts: list[tuple[str, str]] = []
    applied_secrets: list[tuple[str, str]] = []
    events: list[str] = []

    def fake_kubectl(
        _paths: LabPaths, args: list[str], **_kwargs: object
    ) -> subprocess.CompletedProcess[str]:
        kubectl_args.append(list(args))
        if "rollout" in args and "restart" in args:
            events.append("restart argocd-server")
        elif args[:1] == ["wait"]:
            namespace = args[args.index("-n") + 1]
            events.append(f"wait {namespace} deployments available")
        elif args[:1] == ["apply"] and "-f" in args:
            events.append("apply " + Path(args[args.index("-f") + 1]).name)
        return _proc(0, stdout="")

    def fake_rollout(_paths: LabPaths, namespace: str, resource: str, **_kwargs: object) -> None:
        rollouts.append((namespace, resource))
        events.append(f"rollout {namespace}/{resource}")

    monkeypatch.setattr(
        lab_deploy,
        "_ensure_namespace",
        lambda _paths, ns, **_kw: namespaces.append(ns),
    )
    monkeypatch.setattr(lab_deploy, "_kubectl", fake_kubectl)
    monkeypatch.setattr(lab_deploy, "_rollout_status", fake_rollout)
    monkeypatch.setattr(
        lab_deploy,
        "apply_k8s_secret",
        lambda _kc, _ctx, ns, name, _data: applied_secrets.append((ns, name)),
    )
    frozen = tmp_path / "argocd-install.yaml"
    frozen.write_text("apiVersion: v1\nkind: Namespace\n", encoding="utf-8")
    monkeypatch.setattr(lab_deploy, "_fetch_argocd_manifest", lambda _paths: frozen)

    deploy_argo(paths, secrets)

    assert namespaces[:2] == ["argocd", "argo"]
    assert namespaces[2:] == ["data", "airflow", "monitoring"]
    by_ns: dict[str, list[str]] = {}
    for ns, name in applied_secrets:
        by_ns.setdefault(ns, []).append(name)
    assert set(by_ns["data"]) == {"postgres-bootstrap", "whodb-profiles"}
    assert set(by_ns["airflow"]) == {
        "airflow-metadata",
        "airflow-warehouse-conn",
        "airflow-admin-auth",
        "airflow-fernet",
        "airflow-api-secret",
        "airflow-jwt-secret",
        "airflow-webserver-secret",
    }
    assert by_ns["monitoring"] == [
        "grafana-admin-auth",
        "grafana-postgres-datasource",
        "postgres-exporter-auth",
    ]

    applied_files = [
        args[args.index("-f") + 1] for args in kubectl_args if "apply" in args and "-f" in args
    ]
    assert any(Path(item).name == "argocd-ui.yaml" for item in applied_files)
    assert any(Path(item).name == "argo-workflows-ui.yaml" for item in applied_files)
    assert any(Path(item).name == "root-app.yaml" for item in applied_files)
    assert [
        "-n",
        "argocd",
        "rollout",
        "restart",
        "deployment/argocd-server",
    ] in kubectl_args
    ui_args = next(
        args
        for args in kubectl_args
        if args[:1] == ["apply"]
        and "-f" in args
        and Path(args[args.index("-f") + 1]).name == "argocd-ui.yaml"
    )
    assert "--server-side" in ui_args
    assert "--force-conflicts" in ui_args
    wf_ui_args = next(
        args
        for args in kubectl_args
        if args[:1] == ["apply"]
        and "-f" in args
        and Path(args[args.index("-f") + 1]).name == "argo-workflows-ui.yaml"
    )
    assert "--server-side" in wf_ui_args
    assert "--force-conflicts" in wf_ui_args
    assert rollouts == [
        ("argocd", "deployment/argocd-server"),
        ("argocd", "statefulset/argocd-application-controller"),
        ("argocd", "deployment/argocd-server"),
        ("argo", "deployment/argo-server"),
    ]
    ui_idx = events.index("apply argocd-ui.yaml")
    wf_ui_idx = events.index("apply argo-workflows-ui.yaml")
    wf_wait_idx = events.index("wait argo deployments available")
    wf_rollout_idx = events.index("rollout argo/deployment/argo-server")
    restart_idx = events.index("restart argocd-server")
    root_idx = events.index("apply root-app.yaml")
    server_rollouts = [
        idx
        for idx, event in enumerate(events)
        if event == "rollout argocd/deployment/argocd-server"
    ]
    assert len(server_rollouts) == 2
    assert server_rollouts[0] < ui_idx < restart_idx < server_rollouts[1] < root_idx
    assert events.index("rollout argocd/statefulset/argocd-application-controller") < ui_idx
    assert wf_ui_idx < wf_wait_idx < wf_rollout_idx < root_idx


def test_deploy_argo_generates_secrets_when_omitted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    paths = LabPaths.from_root(tmp_path)
    applied_secrets: list[tuple[str, str]] = []

    monkeypatch.setattr(lab_deploy, "_ensure_namespace", lambda _paths, _ns, **_kw: None)
    monkeypatch.setattr(lab_deploy, "_kubectl", lambda _paths, _args, **_kw: _proc(0, stdout=""))
    monkeypatch.setattr(lab_deploy, "_rollout_status", lambda *_a, **_kw: None)
    monkeypatch.setattr(
        lab_deploy,
        "apply_k8s_secret",
        lambda _kc, _ctx, ns, name, _data: applied_secrets.append((ns, name)),
    )
    frozen = tmp_path / "argocd-install.yaml"
    frozen.write_text("apiVersion: v1\nkind: Namespace\n", encoding="utf-8")
    monkeypatch.setattr(lab_deploy, "_fetch_argocd_manifest", lambda _paths: frozen)

    deploy_argo(paths)

    assert (paths.secrets_dir / "grafana-admin-password").is_file()
    assert ("monitoring", "grafana-admin-auth") in applied_secrets
    assert ("monitoring", "postgres-exporter-auth") in applied_secrets


def test_smoke_argo_checks_http_18443_six_apps_and_workflow(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    paths = LabPaths.from_root(tmp_path)
    urls: list[str] = []
    posts: list[tuple[str, object]] = []
    kubectl_calls: list[list[str]] = []
    plain = "s3cr3t-argo"
    encoded_secret = base64.b64encode(plain.encode("utf-8")).decode("ascii")
    login_status = 200
    login_payload: object = {"token": "tok-abc"}

    class FakeClient:
        def __init__(self, *_args: object, timeout: float = 4.0, **_kwargs: object) -> None:
            assert timeout == 4.0
            assert "verify" not in _kwargs

        def __enter__(self) -> FakeClient:
            return self

        def __exit__(self, *_exc: object) -> bool:
            return False

        def get(self, url: str) -> _FakeResponse:
            urls.append(url)
            if url == "http://127.0.0.1:18443/healthz?full=true":
                return _FakeResponse({}, status_code=200)
            if url == "http://127.0.0.1:18443/api/version":
                return _FakeResponse({"Version": "3.6.4"})
            if url == "http://127.0.0.1:12746/":
                return _FakeResponse({}, status_code=200)
            if url == "http://127.0.0.1:12746/api/v1/version":
                return _FakeResponse({"version": "v4.1.7"})
            raise AssertionError(f"unexpected URL: {url}")

        def post(self, url: str, json: object = None) -> _FakeResponse:
            posts.append((url, json))
            return _FakeResponse(login_payload, status_code=login_status)

    def make_kubectl(
        missing_app: str | None = None,
        raw_stdout: str = encoded_secret,
    ):
        def fake_kubectl(
            _paths: LabPaths, args: list[str], **_kwargs: object
        ) -> subprocess.CompletedProcess[str]:
            kubectl_calls.append(list(args))
            if args[:3] == ["-n", "argocd", "get"] and args[3:5] == [
                "secret",
                "argocd-initial-admin-secret",
            ]:
                return _proc(0, stdout=raw_stdout)
            if args[:2] == ["get", "applications.argoproj.io"]:
                names = (
                    set(EXPECTED_ARGOCD_APPS) - {missing_app}
                    if missing_app
                    else set(EXPECTED_ARGOCD_APPS)
                )
                items = [{"metadata": {"name": name}} for name in sorted(names)]
                return _proc(0, stdout=json.dumps({"items": items}))
            if args[:1] == ["create"]:
                return _proc(0, stdout=json.dumps({"metadata": {"name": "argo-smoke-1"}}))
            if args[:2] == ["get", "workflow"]:
                return _proc(0, stdout="Succeeded")
            if args[:2] == ["get", "pods"]:
                return _proc(0, stdout="argo-smoke-1-pod")
            if args[:1] == ["logs"]:
                return _proc(0, stdout="argo-workflows-local-proof: ok\n")
            raise AssertionError(f"unexpected kubectl args: {args}")

        return fake_kubectl

    monkeypatch.setattr(lab_smoke.httpx, "Client", FakeClient)
    monkeypatch.setattr(lab_smoke, "_kubectl", make_kubectl())
    monkeypatch.setattr(lab_smoke.time, "sleep", lambda _s: None)

    summary = smoke_argo(paths)

    assert urls == [
        "http://127.0.0.1:18443/healthz?full=true",
        "http://127.0.0.1:18443/api/version",
        "http://127.0.0.1:12746/",
        "http://127.0.0.1:12746/api/v1/version",
    ]
    assert posts == [
        (
            "http://127.0.0.1:18443/api/v1/session",
            {"username": "admin", "password": plain},
        )
    ]
    assert any(call[:2] == ["get", "applications.argoproj.io"] for call in kubectl_calls)
    assert any(
        call[:3] == ["-n", "argocd", "get"] and "argocd-initial-admin-secret" in call
        for call in kubectl_calls
    )
    assert not any("port-forward" in call for call in kubectl_calls)
    assert "3.6.4" in summary
    assert "6 Apps present" in summary
    assert "Argo Workflows v4.1.7 UI OK" in summary
    assert "argo-smoke-1 Succeeded" in summary

    monkeypatch.setattr(lab_smoke, "_kubectl", make_kubectl(missing_app="cnpj-grafana"))
    with pytest.raises(LabError, match="cnpj-grafana"):
        smoke_argo(paths)

    monkeypatch.setattr(lab_smoke, "_kubectl", make_kubectl())
    login_status = 401
    login_payload = {"message": "invalid credentials"}
    with pytest.raises(LabError, match="HTTP 401") as excinfo:
        smoke_argo(paths)
    assert plain not in str(excinfo.value)

    login_status = 200
    login_payload = {"token": ""}
    with pytest.raises(LabError, match="session token") as excinfo:
        smoke_argo(paths)
    assert plain not in str(excinfo.value)

    login_payload = {"token": "tok-abc"}
    monkeypatch.setattr(lab_smoke, "_kubectl", make_kubectl(raw_stdout=""))
    with pytest.raises(LabError, match="no password data"):
        smoke_argo(paths)
    monkeypatch.setattr(lab_smoke, "_kubectl", make_kubectl(raw_stdout="@@not-base64@@"))
    with pytest.raises(LabError, match="not valid base64"):
        smoke_argo(paths)


def test_smoke_argo_fails_when_workflows_ui_unhealthy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    paths = LabPaths.from_root(tmp_path)
    encoded_secret = base64.b64encode(b"s3cr3t-argo").decode("ascii")
    clock = {"now": 0.0}

    def fake_monotonic() -> float:
        clock["now"] += 25.0
        return clock["now"]

    class UnhealthyWorkflowsClient:
        def __init__(self, *_args: object, **_kwargs: object) -> None:
            pass

        def __enter__(self) -> UnhealthyWorkflowsClient:
            return self

        def __exit__(self, *_exc: object) -> bool:
            return False

        def get(self, url: str) -> _FakeResponse:
            if url == "http://127.0.0.1:18443/healthz?full=true":
                return _FakeResponse({}, status_code=200)
            if url == "http://127.0.0.1:18443/api/version":
                return _FakeResponse({"Version": "3.6.4"})
            if url == "http://127.0.0.1:12746/":
                return _FakeResponse({}, status_code=503)
            raise AssertionError(f"unexpected URL: {url}")

        def post(self, _url: str, json: object = None) -> _FakeResponse:
            return _FakeResponse({"token": "tok-abc"}, status_code=200)

    monkeypatch.setattr(lab_smoke.httpx, "Client", UnhealthyWorkflowsClient)
    monkeypatch.setattr(lab_smoke.time, "monotonic", fake_monotonic)
    monkeypatch.setattr(lab_smoke.time, "sleep", lambda _s: None)
    monkeypatch.setattr(lab_smoke, "_kubectl", lambda *_a, **_kw: _proc(0, stdout=encoded_secret))

    with pytest.raises(LabError, match=r"http://127\.0\.0\.1:12746"):
        smoke_argo(paths)


def test_status_show_passwords_decodes_argocd_admin_secret(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    paths = LabPaths.from_root(tmp_path)
    paths.secrets_dir.mkdir(parents=True, exist_ok=True)
    encoded = base64.b64encode(b"s3cr3t-argo\n").decode("ascii")
    calls: list[list[str]] = []

    def fake_run_cmd(cmd: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
        calls.append(list(cmd))
        if "argocd-initial-admin-secret" in cmd:
            return _proc(0, stdout=encoded)
        return _proc(0, stdout="")

    monkeypatch.setattr(lab_cli.LabPaths, "from_root", lambda _root=None: paths)
    monkeypatch.setattr(lab_cli, "verify_kubeconfig", lambda _kc: None)
    monkeypatch.setattr(lab_cli, "run_cmd", fake_run_cmd)

    runner = CliRunner()
    env = {"COLUMNS": "200", "NO_COLOR": "1", "TERM": "xterm-256color"}
    shown = runner.invoke(lab_cli.app, ["status", "--show-passwords"], env=env)
    assert shown.exit_code == 0, shown.output
    plain = re.sub(r"\x1b\[[0-9;]*m", "", shown.stdout)
    assert (
        "- argocd-admin-password (secret argocd/argocd-initial-admin-secret, user=admin): "
        "s3cr3t-argo" in plain
    )
    assert "- Argo CD UI: http://127.0.0.1:18443" in plain
    assert "- Argo Workflows UI: http://127.0.0.1:12746" in plain

    hidden = runner.invoke(lab_cli.app, ["status"], env=env)
    assert hidden.exit_code == 0, hidden.output
    plain_hidden = re.sub(r"\x1b\[[0-9;]*m", "", hidden.stdout)
    assert "secret argocd/argocd-initial-admin-secret (user=admin)" in plain_hidden
    assert "s3cr3t-argo" not in plain_hidden
    assert any("argocd-initial-admin-secret" in cmd for cmd in calls)
