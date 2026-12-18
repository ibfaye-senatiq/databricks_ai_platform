"""Environment, Unity Catalog, identity, and FinOps configuration models."""

from __future__ import annotations

from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Environment(str, Enum):
    DEV = "dev"
    STAGING = "staging"
    PROD = "prod"


SPNRole = Literal["infra-deploy", "app-deploy", "training-runtime", "serving-runtime"]

REQUIRED_FINOPS_TAGS: tuple[str, ...] = (
    "cost_center",
    "environment",
    "workload",
    "owner",
    "project",
)


class UnityCatalogNamespace(BaseModel):
    """Environment-scoped Unity Catalog namespace."""

    catalog: str
    bronze_schema: str = "bronze"
    silver_schema: str = "silver"
    gold_schema: str = "gold"
    models_schema: str = "models"
    genai_schema: str = "genai"
    governance_schema: str = "governance"

    def table(self, schema: str, name: str) -> str:
        return f"{self.catalog}.{schema}.{name}"

    def model(self, name: str) -> str:
        return f"{self.catalog}.{self.models_schema}.{name}"

    @property
    def promotion_audit_table(self) -> str:
        return f"{self.catalog}.{self.governance_schema}.model_promotions"


class IdentityConfig(BaseModel):
    """Environment-scoped Entra ID Service Principal naming convention."""

    env: Environment

    def spn_name(self, role: SPNRole) -> str:
        return f"spn-{role}-{self.env.value}"

    @property
    def infra_deploy_spn(self) -> str:
        return self.spn_name("infra-deploy")

    @property
    def app_deploy_spn(self) -> str:
        return self.spn_name("app-deploy")

    @property
    def training_runtime_spn(self) -> str:
        return self.spn_name("training-runtime")

    @property
    def serving_runtime_spn(self) -> str:
        return self.spn_name("serving-runtime")


class PlatformConfig(BaseSettings):
    """Root configuration for the Databricks AI Engineering Platform."""

    model_config = SettingsConfigDict(
        env_prefix="AI_PLATFORM_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    env: Environment = Environment.DEV
    databricks_host: str = Field(
        default="https://adb-0000000000000000.0.azuredatabricks.net",
        validation_alias="DATABRICKS_HOST",
    )
    mlflow_registry_uri: str = "databricks-uc"
    cost_center: str = "cc-ai-engineering"
    owner: str = "ai-platform-team"
    project: str = "databricks-ai-platform"
    ai_search_endpoint_prefix: str = "ai-search"
    foundation_model_endpoint: str = "databricks-meta-llama-3-3-70b-instruct"
    embedding_model_endpoint: str = "databricks-gte-large-en"

    @field_validator("databricks_host")
    @classmethod
    def validate_host(cls, value: str) -> str:
        if not value.startswith("https://"):
            raise ValueError("DATABRICKS_HOST must use HTTPS")
        return value.rstrip("/")

    @property
    def catalog_name(self) -> str:
        return f"ai_{self.env.value}"

    @property
    def uc(self) -> UnityCatalogNamespace:
        return UnityCatalogNamespace(catalog=self.catalog_name)

    @property
    def identity(self) -> IdentityConfig:
        return IdentityConfig(env=self.env)

    @property
    def ai_search_endpoint(self) -> str:
        return f"{self.ai_search_endpoint_prefix}-{self.env.value}"

    def finops_tags(self, workload: str) -> dict[str, str]:
        return {
            "cost_center": self.cost_center,
            "environment": self.env.value,
            "workload": workload,
            "owner": self.owner,
            "project": self.project,
        }
