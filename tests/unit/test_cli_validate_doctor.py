from pathlib import Path

from click.testing import CliRunner

from ai_platform.cli.main import cli, run_platform_validation


def test_validate_passes_on_repository_root(repo_root: Path) -> None:
    findings = run_platform_validation(repo_root)
    assert all(f.passed for f in findings), [f for f in findings if not f.passed]

    runner = CliRunner()
    res = runner.invoke(cli, ["validate", "--root", str(repo_root)])
    assert res.exit_code == 0, res.output
    assert "[PASS] single_owner_no_git_in_terraform" in res.output
    assert "[PASS] terraform_isolated_remote_state" in res.output
    assert "[PASS] delta_append_only_audit_table" in res.output
    assert "[PASS] dab_yaml_and_finops_tags" in res.output
    assert "[PASS] odcs_data_contracts" in res.output


def test_validate_catches_git_folder_in_terraform(tmp_path: Path) -> None:
    tf_dir = tmp_path / "infra" / "terraform"
    tf_dir.mkdir(parents=True)
    (tf_dir / "bad.tf").write_text('resource "databricks_repo" "oops" {}', encoding="utf-8")

    findings = {f.check: f for f in run_platform_validation(tmp_path)}
    assert not findings["single_owner_no_git_in_terraform"].passed


def test_validate_catches_invalid_odcs_contract(tmp_path: Path) -> None:
    contracts_dir = tmp_path / "contracts"
    contracts_dir.mkdir(parents=True)
    (contracts_dir / "bad.odcs.yaml").write_text(
        "apiVersion: v3.0.0\nkind: DataContract\nname: incomplete\n",
        encoding="utf-8",
    )

    findings = {f.check: f for f in run_platform_validation(tmp_path)}
    assert not findings["odcs_data_contracts"].passed


def test_doctor_prints_env_scoped_spns() -> None:
    runner = CliRunner()
    res = runner.invoke(cli, ["doctor", "--env", "prod"])
    assert res.exit_code == 0, res.output
    assert "ai_prod" in res.output
    assert "spn-app-deploy-prod" in res.output
    assert "spn-serving-runtime-prod" in res.output
