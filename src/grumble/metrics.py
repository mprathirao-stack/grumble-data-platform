"""The site's metrics, read from the semantic layer (#57).

Complaints, the timely-response rate and the credit-bureau share are defined once, in
transform/models/semantic/_semantic.yml. MetricFlow turns a metric query (which metrics, grouped
by what) into SQL from those definitions; this module runs that SQL on the connection the publish
step already has open, so the site's numbers and the dashboard's come from the same definitions.

MetricFlow normally runs its SQL through a dbt adapter. Here it only compiles: `_CompileOnly` tells
it the SQL dialect and refuses to run anything, because publish holds the warehouse open read-only
and a second, writable connection to the same file would conflict.
"""

from collections.abc import Sequence
from pathlib import Path
from typing import Any

import duckdb
from metricflow.engine.metricflow_engine import MetricFlowEngine, MetricFlowQueryRequest
from metricflow.protocols.sql_client import SqlEngine
from metricflow.sql.render.duckdb_renderer import DuckDbSqlPlanRenderer
from metricflow_semantics.model.dbt_manifest_parser import (
    parse_manifest_from_dbt_generated_manifest,
)
from metricflow_semantics.model.semantic_manifest_lookup import SemanticManifestLookup

METRICS = ("complaints", "timely_response_rate", "credit_bureau_share")


class _CompileOnly:
    """The part of MetricFlow's SqlClient needed to compile SQL for DuckDB; running is ours."""

    sql_engine_type = SqlEngine.DUCKDB
    sql_plan_renderer = DuckDbSqlPlanRenderer()

    def render_bind_parameter_key(self, bind_parameter_key: str) -> str:
        return f"${bind_parameter_key}"

    def _refuse(self, *_: object, **__: object) -> None:
        raise NotImplementedError(
            "grumble.metrics compiles with MetricFlow and runs the SQL itself"
        )

    query = execute = dry_run = _refuse

    def close(self) -> None:
        pass


class SemanticLayer:
    """Compile metric queries from dbt's semantic manifest and run them on a DuckDB connection."""

    def __init__(self, semantic_manifest: Path, con: duckdb.DuckDBPyConnection):
        manifest = parse_manifest_from_dbt_generated_manifest(
            manifest_json_string=semantic_manifest.read_text()
        )
        self._engine = MetricFlowEngine(
            semantic_manifest_lookup=SemanticManifestLookup(manifest),
            sql_client=_CompileOnly(),  # ty: ignore[invalid-argument-type]
        )
        self._con = con

    def sql(
        self,
        metrics: Sequence[str],
        group_by: Sequence[str] = (),
        order_by: Sequence[str] = (),
        where: Sequence[str] = (),
    ) -> str:
        """The SQL MetricFlow writes for these metrics, grouped and ordered as asked."""
        request = MetricFlowQueryRequest.create(
            metric_names=list(metrics),
            group_by_names=list(group_by),
            order_by_names=list(order_by),
            where_constraints=list(where),
        )
        return self._engine.explain(request).sql_statement.sql

    def rows(
        self,
        metrics: Sequence[str],
        group_by: Sequence[str] = (),
        order_by: Sequence[str] = (),
        where: Sequence[str] = (),
    ) -> list[dict[str, Any]]:
        """The metrics as rows of {column: value}."""
        relation = self._con.sql(self.sql(metrics, group_by, order_by, where))
        return [dict(zip(relation.columns, row, strict=True)) for row in relation.fetchall()]
