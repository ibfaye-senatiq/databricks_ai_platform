"""Shared pytest fixtures for Databricks AI Engineering Platform unit tests."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest


@dataclass
class FakeModelVersion:
    name: str
    version: str
    source: str = ""
    run_id: str = ""
    tags: dict[str, str] | None = None


class FakeMlflowClient:
    """In-memory stub implementing UC Model Registry operations for unit tests."""

    def __init__(self) -> None:
        self.versions: dict[str, list[FakeModelVersion]] = {}
        self.aliases: dict[tuple[str, str], str] = {}
        self.copy_calls: list[tuple[str, str]] = []

    def create_model_version(
        self, name: str, source: str, run_id: str, tags: dict[str, str] | None = None
    ) -> FakeModelVersion:
        bucket = self.versions.setdefault(name, [])
        mv = FakeModelVersion(
            name=name,
            version=str(len(bucket) + 1),
            source=source,
            run_id=run_id,
            tags=tags,
        )
        bucket.append(mv)
        return mv

    def copy_model_version(self, src_model_uri: str, dst_name: str) -> FakeModelVersion:
        self.copy_calls.append((src_model_uri, dst_name))
        return self.create_model_version(name=dst_name, source=src_model_uri, run_id="copied")

    def set_registered_model_alias(self, name: str, alias: str, version: str) -> None:
        self.aliases[(name, alias)] = str(version)

    def delete_registered_model_alias(self, name: str, alias: str) -> None:
        self.aliases.pop((name, alias), None)

    def get_model_version_by_alias(self, name: str, alias: str) -> FakeModelVersion:
        version = self.aliases.get((name, alias))
        if version is None:
            raise KeyError(f"Alias '{alias}' not found for '{name}'")
        return FakeModelVersion(name=name, version=version)


@pytest.fixture
def fake_mlflow_client() -> FakeMlflowClient:
    return FakeMlflowClient()


@pytest.fixture
def repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


class FakeSpark:
    """Minimal Spark stub for Delta snapshot version tests."""

    def __init__(self, version: int = 7) -> None:
        self._version = version

    def sql(self, query: str) -> Any:
        class _Result:
            def __init__(self, version: int) -> None:
                self._version = version

            def collect(self) -> list[dict[str, int]]:
                return [{"version": self._version}]

        assert "DESCRIBE HISTORY" in query
        return _Result(self._version)


@pytest.fixture
def fake_spark() -> FakeSpark:
    return FakeSpark(version=42)
