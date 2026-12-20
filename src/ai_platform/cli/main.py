"""`ai-platform` CLI: lightweight `validate` and `doctor` commands (no custom scaffolder)."""

from __future__ import annotations

import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

import click
import yaml

from ai_platform.config import REQUIRED_FINOPS_TAGS, Environment, PlatformConfig


@dataclass(frozen=True)
class ValidationFinding:
    check: str
    passed: bool
    message: str


def run_platform_validation(root: Path) -> list[ValidationFinding]:
    """Validate single-owner boundaries, FinOps tags, remote state, and Delta immutability."""
    findings: list[ValidationFinding] = []

    # 1. Single-owner rule: Terraform must NOT manage Git Folders or Git credentials
    tf_dir = root / "infra" / "terraform"
    forbidden_tf = ("databricks_repo", "databricks_git_credential")
    git_violations: list[str] = []
    if tf_dir.exists():
        for tf_file in tf_dir.rglob("*.tf"):
            content = tf_file.read_text(encoding="utf-8")
            for token in forbidden_tf:
                if token in content:
                    git_violations.append(f"{tf_file.relative_to(root)}:{token}")
    findings.append(
        ValidationFinding(
            check="single_owner_no_git_in_terraform",
            passed=len(git_violations) == 0,
            message="OK" if not git_violations else f"Forbidden TF resources: {git_violations}",
        )
    )

    # 2. Terraform isolated remote state per environment
    providers_tf = tf_dir / "providers.tf"
    has_azurerm_backend = providers_tf.exists() and 'backend "azurerm"' in providers_tf.read_text(
        encoding="utf-8"
    )
    missing_backends = [
        f"backend-{env}.hcl"
        for env in ("dev", "staging", "prod")
        if not (tf_dir / "environments" / f"backend-{env}.hcl").exists()
    ]
    findings.append(
        ValidationFinding(
            check="terraform_isolated_remote_state",
            passed=has_azurerm_backend and not missing_backends,
            message="OK"
            if (has_azurerm_backend and not missing_backends)
            else f"has_backend={has_azurerm_backend}, missing={missing_backends}",
        )
    )

    # 3. Storage-enforced Delta immutability on promotion audit table
    audit_ddl = root / "sql" / "governance" / "promotion_audit_ddl.sql"
    has_append_only = audit_ddl.exists() and "'delta.appendOnly' = 'true'" in audit_ddl.read_text(
        encoding="utf-8"
    )
    findings.append(
        ValidationFinding(
            check="delta_append_only_audit_table",
            passed=has_append_only,
            message="OK"
            if has_append_only
            else "Missing TBLPROPERTIES ('delta.appendOnly' = 'true')",
        )
    )

    # 4. Validate all DAB YAML files & mandatory FinOps tags on jobs
    bundles_dir = root / "bundles"
    bundle_errors: list[str] = []
    if bundles_dir.exists():
        for yml_file in sorted(bundles_dir.rglob("*.yml")):
            try:
                data = yaml.safe_load(yml_file.read_text(encoding="utf-8")) or {}
            except yaml.YAMLError as exc:
                bundle_errors.append(f"{yml_file.relative_to(root)}: invalid YAML ({exc})")
                continue

            resources = data.get("resources") or {}
            for resource_type in ("jobs", "pipelines"):
                items = resources.get(resource_type) or {}
                for item_key, item_spec in items.items():
                    tags = item_spec.get("tags") or {}
                    missing_tags = [t for t in REQUIRED_FINOPS_TAGS if t not in tags]
                    if missing_tags:
                        bundle_errors.append(
                            f"{yml_file.relative_to(root)}:{resource_type}.{item_key} "
                            f"missing tags {missing_tags}"
                        )
    findings.append(
        ValidationFinding(
            check="dab_yaml_and_finops_tags",
            passed=len(bundle_errors) == 0,
            message="OK" if not bundle_errors else "; ".join(bundle_errors),
        )
    )

    # 5. Validate ODCS v3 data contracts under contracts/
    contracts_dir = root / "contracts"
    contract_errors: list[str] = []
    required_contract_keys = (
        "apiVersion",
        "kind",
        "id",
        "name",
        "version",
        "status",
        "domain",
        "dataProduct",
    )
    if contracts_dir.exists():
        contract_files = sorted(
            list(contracts_dir.glob("*.odcs.yaml")) + list(contracts_dir.glob("*.odcs.yml"))
        )
        for cfile in contract_files:
            rel = cfile.relative_to(root)
            try:
                doc = yaml.safe_load(cfile.read_text(encoding="utf-8")) or {}
            except yaml.YAMLError as exc:
                contract_errors.append(f"{rel}: invalid YAML ({exc})")
                continue

            missing = [k for k in required_contract_keys if not doc.get(k)]
            if missing:
                contract_errors.append(f"{rel}: missing keys {missing}")
                continue
            if not str(doc["apiVersion"]).startswith("v3."):
                contract_errors.append(f"{rel}: apiVersion must be v3.x (got {doc['apiVersion']})")
            if doc["kind"] != "DataContract":
                contract_errors.append(f"{rel}: kind must be DataContract (got {doc['kind']})")

            desc = doc.get("description") or {}
            if not desc.get("owner") or not desc.get("costCenter"):
                contract_errors.append(f"{rel}: description requires owner and costCenter")

            for list_key in ("servers", "schema", "slaProperties", "tags"):
                val = doc.get(list_key)
                if not isinstance(val, list) or len(val) == 0:
                    contract_errors.append(f"{rel}: '{list_key}' must be a non-empty list")

            for table in doc.get("schema") or []:
                if not isinstance(table, dict) or not table.get("name") or not table.get(
                    "properties"
                ):
                    contract_errors.append(
                        f"{rel}: schema entries must define 'name' and non-empty 'properties'"
                    )

    findings.append(
        ValidationFinding(
            check="odcs_data_contracts",
            passed=len(contract_errors) == 0,
            message="OK" if not contract_errors else "; ".join(contract_errors),
        )
    )

    return findings


@click.group()
def cli() -> None:
    """Databricks AI Engineering Platform CLI (`validate` and `doctor`)."""


@cli.command("validate")
@click.option("--root", type=click.Path(path_type=Path), default=Path("."), show_default=True)
def validate_cmd(root: Path) -> None:
    """Validate platform ownership boundaries, DAB FinOps tags, and governance invariants."""
    findings = run_platform_validation(root.resolve())
    failed = False
    for finding in findings:
        status = "PASS" if finding.passed else "FAIL"
        click.echo(f"[{status}] {finding.check}: {finding.message}")
        if not finding.passed:
            failed = True
    if failed:
        sys.exit(1)


@cli.command("doctor")
@click.option(
    "--env",
    "env_name",
    type=click.Choice(["dev", "staging", "prod"]),
    default="dev",
    show_default=True,
)
def doctor_cmd(env_name: str) -> None:
    """Check local/CI environment readiness, SPN conventions, and installed CLIs."""
    cfg = PlatformConfig(env=Environment(env_name))
    click.echo(f"Environment:       {cfg.env.value}")
    click.echo(f"Unity Catalog:     {cfg.catalog_name}")
    click.echo(f"AI Search Endpoint:{cfg.ai_search_endpoint}")
    click.echo(f"Infra Deploy SPN:  {cfg.identity.infra_deploy_spn}")
    click.echo(f"App Deploy SPN:    {cfg.identity.app_deploy_spn}")
    click.echo(f"Training SPN:      {cfg.identity.training_runtime_spn}")
    click.echo(f"Serving SPN:       {cfg.identity.serving_runtime_spn}")
    click.echo("\nCLI Tooling Readiness:")
    for tool in ("python", "ruff", "pytest", "terraform", "databricks"):
        found = shutil.which(tool)
        state = f"FOUND ({found})" if found else "NOT INSTALLED"
        click.echo(f"  - {tool}: {state}")
