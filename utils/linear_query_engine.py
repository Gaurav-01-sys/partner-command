from __future__ import annotations

import json
import os
import sqlite3

import pandas as pd
from dotenv import load_dotenv

from utils.linear_rag_engine import retrieve as linear_retrieve
from utils.nvidia_llm import chat_completion

load_dotenv()

DATA = os.path.join(os.path.dirname(__file__), "..", "data")

TABLE_MAP = {
    "ms_partners": f"{DATA}/microsoft/partners.csv",
    "ms_deals": f"{DATA}/microsoft/deals.csv",
    "ms_certs": f"{DATA}/microsoft/certifications.csv",
    "sf_fact_deals": f"{DATA}/snowflake/fact_deals.csv",
    "sf_dim_partners": f"{DATA}/snowflake/dim_partners.csv",
    "db_usage": f"{DATA}/databricks/product_usage.csv",
    "db_health": f"{DATA}/databricks/partner_health_scores.csv",
    "dbt_models": f"{DATA}/dbt/model_run_results.csv",
    "coalesce_nodes": f"{DATA}/coalesce/pipeline_runs.csv",
}

SOURCE_TABLES = {
    "microsoft": ["ms_partners", "ms_deals", "ms_certs"],
    "snowflake": ["sf_fact_deals", "sf_dim_partners"],
    "databricks": ["db_usage", "db_health"],
    "dbt": ["dbt_models"],
    "coalesce": ["coalesce_nodes"],
}

_conn: sqlite3.Connection | None = None
_datasets: dict[str, pd.DataFrame] | None = None


def _load_datasets() -> dict[str, pd.DataFrame]:
    global _datasets
    if _datasets is None:
        _datasets = {}
        for table, path in TABLE_MAP.items():
            _datasets[table] = pd.read_csv(path)
    return _datasets


def get_connection() -> sqlite3.Connection:
    global _conn
    if _conn is None:
        _conn = sqlite3.connect(":memory:", check_same_thread=False)
        for table, df in _load_datasets().items():
            df.to_sql(table, _conn, if_exists="replace", index=False)
    return _conn


def _candidate_tables(source: str) -> list[str]:
    if source == "All":
        return list(TABLE_MAP.keys())
    return SOURCE_TABLES.get(source.lower(), list(TABLE_MAP.keys()))


def _filter_frame(df: pd.DataFrame, region: str, tier: str) -> pd.DataFrame:
    filtered = df.copy()

    if region != "All" and "region" in filtered.columns:
        filtered = filtered[filtered["region"] == region]
    if tier != "All" and "tier" in filtered.columns:
        filtered = filtered[filtered["tier"] == tier]

    if (region != "All" or tier != "All") and "partner_id" in filtered.columns:
        partners = _load_datasets()["ms_partners"][["partner_id", "region", "tier"]].drop_duplicates()
        filtered = filtered.merge(partners, on="partner_id", how="left", suffixes=("", "_partner"))
        if region != "All" and "region_partner" in filtered.columns:
            filtered = filtered[filtered["region_partner"] == region]
        if tier != "All" and "tier_partner" in filtered.columns:
            filtered = filtered[filtered["tier_partner"] == tier]
        filtered = filtered.drop(columns=[c for c in ("region_partner", "tier_partner") if c in filtered.columns])

    return filtered


def _history_summary(history: list[dict]) -> str:
    if not history:
        return "No prior conversation."
    parts: list[str] = []
    for item in history[-6:]:
        role = item.get("role", "unknown")
        content = str(item.get("content", "")).strip()
        parts.append(f"{role}: {content[:300]}")
    return "\n".join(parts)


def _hits_frame(hits: list[dict[str, object]]) -> pd.DataFrame:
    if not hits:
        return pd.DataFrame(columns=["label", "table", "score", "reasons", "snippet"])
    df = pd.DataFrame(hits)
    if "passage_id" in df.columns and "label" not in df.columns:
        df["label"] = df["passage_id"]
    return df


def _chart_spec_for_hits(df: pd.DataFrame) -> dict:
    if df.empty:
        return {"chart_type": "none", "x": None, "y": None, "color": None}
    return {
        "chart_type": "bar",
        "x": "label" if "label" in df.columns else df.columns[0],
        "y": "score" if "score" in df.columns else df.columns[1],
        "color": "table" if "table" in df.columns else None,
    }


def ask(question: str, history: list[dict], region: str = "All", tier: str = "All", source: str = "All") -> dict:
    try:
        if not question.strip():
            return {
                "strategy": "linear_rag",
                "answer": "",
                "sql": "",
                "dataframe": pd.DataFrame(),
                "chart_spec": {"chart_type": "none", "x": None, "y": None, "color": None},
                "error": "",
                "trace": "",
                "provider": "",
                "providers_used": [],
                "retrieved_context": "",
                "subqueries": [],
            }

        context, table_names, trace, hits = linear_retrieve(
            question,
            datasets=_load_datasets(),
            candidate_tables=_candidate_tables(source),
            filter_frame=_filter_frame,
            region=region,
            tier=tier,
            top_k=6,
        )

        prompt = f"""
You are the partner command center assistant.

Use only the retrieved markdown context below and the prior conversation to answer the user's question.
If the context is incomplete, say so directly.
Prefer concise, factual prose with short bullets when useful.

Conversation context:
{_history_summary(history)}

User question:
{question}

Retrieved context:
{context or "No retrieved context."}
""".strip()

        answer = chat_completion(
            [{"role": "user", "content": prompt}],
            temperature=0.2,
            top_p=0.95,
            max_tokens=650,
        )

        hits_df = _hits_frame(hits)
        return {
            "strategy": "linear_rag",
            "answer": answer,
            "sql": answer,
            "dataframe": hits_df,
            "chart_spec": _chart_spec_for_hits(hits_df),
            "error": "",
            "trace": trace,
            "provider": "nvidia",
            "providers_used": ["nvidia"],
            "retrieved_context": context,
            "subqueries": [],
            "table_names": table_names,
        }
    except Exception as exc:
        return {
            "strategy": "error",
            "answer": "",
            "sql": "",
            "dataframe": pd.DataFrame(),
            "chart_spec": {"chart_type": "none", "x": None, "y": None, "color": None},
            "error": f"Linear RAG error: {exc}",
            "trace": "",
            "provider": "nvidia",
            "providers_used": ["nvidia"],
            "retrieved_context": "",
            "subqueries": [],
            "table_names": [],
        }
