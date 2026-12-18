import pytest
from pydantic import ValidationError

from ai_platform.config import REQUIRED_FINOPS_TAGS, Environment, PlatformConfig


def test_environment_scoped_spns_and_catalogs() -> None:
    dev = PlatformConfig(env=Environment.DEV)
    prod = PlatformConfig(env=Environment.PROD)

    assert dev.catalog_name == "ai_dev"
    assert prod.catalog_name == "ai_prod"
    assert dev.identity.app_deploy_spn == "spn-app-deploy-dev"
    assert prod.identity.app_deploy_spn == "spn-app-deploy-prod"
    assert prod.identity.serving_runtime_spn == "spn-serving-runtime-prod"
    assert dev.identity.app_deploy_spn != prod.identity.app_deploy_spn


def test_finops_tags_include_all_mandatory_keys() -> None:
    cfg = PlatformConfig(env=Environment.STAGING)
    tags = cfg.finops_tags(workload="genai-rag")
    for key in REQUIRED_FINOPS_TAGS:
        assert key in tags
    assert tags["environment"] == "staging"
    assert tags["workload"] == "genai-rag"


def test_non_https_host_rejected() -> None:
    with pytest.raises(ValidationError):
        PlatformConfig(databricks_host="http://insecure.azuredatabricks.net")
