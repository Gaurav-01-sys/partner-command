"""
Partner Management Command Center
Unified Gradio dashboard across Microsoft, Snowflake, dbt, Databricks & Coalesce
Linear RAG natural-language query layer (Tab 7)
"""

import sys, os
import traceback
sys.path.insert(0, os.path.dirname(__file__))

from utils.runtime_logging import setup_runtime_logging

LOG_FILES = setup_runtime_logging("app")

import gradio as gr
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import warnings
warnings.filterwarnings("ignore")

from utils.linear_query_engine import ask as tablerag_ask, get_connection


def _log_tablerag_error(question, result, region="All", tier="All", source="All"):
    provider = result.get("provider") or "unknown"
    providers_used = result.get("providers_used") or []
    provider_label = " -> ".join(providers_used) if providers_used else provider
    print(
        (
            "[LinearRAG][ERROR] "
            f"provider={provider_label} region={region} tier={tier} source={source} "
            f"question={question!r} error={result.get('error', '')}"
        ),
        file=sys.stderr,
        flush=True,
    )


def _log_unexpected_error(question, region="All", tier="All", source="All"):
    print(
        (
            "[LinearRAG][UNEXPECTED] "
            f"region={region} tier={tier} source={source} question={question!r}"
        ),
        file=sys.stderr,
        flush=True,
    )
    traceback.print_exc()

# ── Load all data ─────────────────────────────────────────────────────────────
DATA = os.path.join(os.path.dirname(__file__), "data")

ms_partners   = pd.read_csv(f"{DATA}/microsoft/partners.csv")
ms_certs      = pd.read_csv(f"{DATA}/microsoft/certifications.csv")
ms_deals      = pd.read_csv(f"{DATA}/microsoft/deals.csv")
sf_fact_deals = pd.read_csv(f"{DATA}/snowflake/fact_deals.csv")
sf_dim        = pd.read_csv(f"{DATA}/snowflake/dim_partners.csv")
db_usage      = pd.read_csv(f"{DATA}/databricks/product_usage.csv")
db_health     = pd.read_csv(f"{DATA}/databricks/partner_health_scores.csv")
dbt_models    = pd.read_csv(f"{DATA}/dbt/model_run_results.csv")
coal_pipe     = pd.read_csv(f"{DATA}/coalesce/pipeline_runs.csv")

ALL_PARTNERS  = ["All"] + sorted(ms_partners["partner_name"].tolist())
ALL_REGIONS   = ["All"] + sorted(ms_partners["region"].unique().tolist())
ALL_TIERS     = ["All", "Gold", "Silver", "Bronze"]

COLORS = {
    "Gold":    "#F59E0B", "Silver": "#94A3B8", "Bronze": "#B45309",
    "Active":  "#10B981", "Inactive":"#EF4444",
    "bg":      "#0F172A", "card":   "#1E293B", "accent": "#38BDF8",
    "success": "#10B981", "warn":   "#F59E0B",  "error":  "#EF4444",
}

STAGE_ORDER = ["Prospect","Qualification","Proposal","Negotiation","Closed-Won","Closed-Lost"]

# Pre-warm the SQLite DB so the first query is fast
get_connection()

# ── Shared filter helper ───────────────────────────────────────────────────────
def filter_partners(df, region="All", tier="All", id_col="partner_id"):
    ids = ms_partners.copy()
    if region != "All": ids = ids[ids["region"] == region]
    if tier   != "All": ids = ids[ids["tier"]   == tier]
    valid = ids["partner_id"].tolist()
    return df[df[id_col].isin(valid)]

# ─────────────────────────────────────────────────────────────────────────────
# TAB 1 — OVERVIEW
# ─────────────────────────────────────────────────────────────────────────────
def build_overview(region, tier):
    fp  = filter_partners(ms_partners, region, tier, "partner_id")
    fd  = filter_partners(ms_deals,    region, tier, "partner_id")
    fh  = filter_partners(db_health,   region, tier, "partner_id")

    total_partners   = len(fp)
    active_partners  = (fp["status"] == "Active").sum()
    total_pipeline   = fd[fd["stage"].isin(["Prospect","Qualification","Proposal","Negotiation"])]["deal_value_usd"].sum()
    closed_won_rev   = fd[fd["stage"] == "Closed-Won"]["deal_value_usd"].sum()
    avg_health       = fh["health_score"].mean() if len(fh) else 0
    certs_expiring   = len(ms_certs[ms_certs["status"] == "Expiring Soon"])
    high_churn       = (fh["churn_risk"] == "High").sum()

    tier_counts = fp["tier"].value_counts().reset_index()
    tier_counts.columns = ["tier","count"]
    fig_tier = px.pie(tier_counts, names="tier", values="count", hole=0.6,
                      color="tier", color_discrete_map=COLORS,
                      title="Partner Tier Distribution")
    fig_tier.update_layout(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                           font_color="#CBD5E1", title_font_size=14,
                           margin=dict(t=40,b=10,l=10,r=10), showlegend=True)

    reg_cnt = fp.groupby("region").size().reset_index(name="count")
    fig_reg = px.bar(reg_cnt, x="region", y="count", color="count",
                     color_continuous_scale="Blues", title="Partners by Region")
    fig_reg.update_layout(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                          font_color="#CBD5E1", title_font_size=14,
                          margin=dict(t=40,b=40,l=30,r=10), showlegend=False,
                          coloraxis_showscale=False)

    stage_val = fd.groupby("stage")["deal_value_usd"].sum().reindex(STAGE_ORDER, fill_value=0).reset_index()
    stage_val.columns = ["stage","value"]
    fig_funnel = px.funnel(stage_val, x="value", y="stage", title="Deal Pipeline Funnel ($)")
    fig_funnel.update_layout(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                             font_color="#CBD5E1", title_font_size=14,
                             margin=dict(t=40,b=10,l=10,r=10))

    fig_health = px.histogram(fh, x="health_score", nbins=15, color_discrete_sequence=["#38BDF8"],
                              title="Partner Health Score Distribution")
    fig_health.update_layout(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                             font_color="#CBD5E1", title_font_size=14,
                             margin=dict(t=40,b=40,l=30,r=10))

    kpi_html = f"""
    <div style="display:grid;grid-template-columns:repeat(4,1fr);gap:16px;padding:8px 0;">
      {_kpi("🤝 Total Partners",    total_partners,  "",  "#38BDF8")}
      {_kpi("✅ Active",             active_partners, "",  "#10B981")}
      {_kpi("💰 Pipeline Value",    f"${total_pipeline:,.0f}", "", "#A78BFA")}
      {_kpi("🏆 Closed-Won Rev",   f"${closed_won_rev:,.0f}", "", "#F59E0B")}
      {_kpi("❤️ Avg Health Score", f"{avg_health:.1f}/100",    "", "#34D399")}
      {_kpi("📜 Certs Expiring",    certs_expiring,  "",  "#FBBF24")}
      {_kpi("⚠️ High Churn Risk",  high_churn,      "",  "#EF4444")}
      {_kpi("📦 dbt Models",        len(dbt_models), "",  "#818CF8")}
    </div>"""

    return kpi_html, fig_tier, fig_reg, fig_funnel, fig_health

def _kpi(label, value, unit, color):
    return f"""
    <div style="background:#1E293B;border-radius:12px;padding:20px 16px;border-left:4px solid {color};
                box-shadow:0 2px 8px rgba(0,0,0,0.3);">
      <div style="color:#94A3B8;font-size:12px;font-weight:600;letter-spacing:0.05em;text-transform:uppercase">{label}</div>
      <div style="color:{color};font-size:28px;font-weight:700;margin-top:6px">{value}<span style="font-size:14px;color:#94A3B8"> {unit}</span></div>
    </div>"""

# ─────────────────────────────────────────────────────────────────────────────
# TAB 2 — PARTNERS & DEALS (Microsoft)
# ─────────────────────────────────────────────────────────────────────────────
def build_partners(region, tier, status_filter):
    fp = ms_partners.copy()
    if region != "All": fp = fp[fp["region"] == region]
    if tier   != "All": fp = fp[fp["tier"]   == tier]
    if status_filter != "All": fp = fp[fp["status"] == status_filter]
    display_cols = ["partner_id","partner_name","tier","region","solution_area","status",
                    "country","employee_count","enrolled_date"]
    return fp[display_cols].reset_index(drop=True)

def build_deals(region, tier, stage_filter):
    fd = ms_deals.copy()
    if region != "All": fd = fd[fd["region"] == region]
    if stage_filter != "All": fd = fd[fd["stage"] == stage_filter]
    fd = fd.merge(ms_partners[["partner_id","tier"]], on="partner_id", how="left")
    if tier != "All": fd = fd[fd["tier"] == tier]
    sv = fd.groupby("stage")["deal_value_usd"].sum().reindex(STAGE_ORDER, fill_value=0).reset_index()
    sv.columns = ["stage","total_value"]
    fig = px.bar(sv, x="stage", y="total_value", color="stage",
                 title="Total Deal Value by Stage",
                 color_discrete_sequence=px.colors.qualitative.Set2)
    fig.update_layout(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                      font_color="#CBD5E1", showlegend=False,
                      margin=dict(t=40,b=40,l=30,r=10))
    display_cols = ["deal_id","partner_name","deal_name","stage","solution_area",
                    "deal_value_usd","co_sell","created_date","estimated_close_date","deal_owner"]
    return fd[display_cols].reset_index(drop=True), fig

def build_certs(region, tier, cert_status):
    fc = ms_certs.copy()
    fc = fc.merge(ms_partners[["partner_id","region","tier"]], on="partner_id", how="left")
    if region != "All": fc = fc[fc["region"] == region]
    if tier   != "All": fc = fc[fc["tier"]   == tier]
    if cert_status != "All": fc = fc[fc["status"] == cert_status]
    status_cnt = fc["status"].value_counts().reset_index()
    status_cnt.columns = ["status","count"]
    color_map  = {"Valid":"#10B981","Expiring Soon":"#F59E0B","Expired":"#EF4444"}
    fig = px.pie(status_cnt, names="status", values="count", hole=0.55,
                 color="status", color_discrete_map=color_map, title="Certification Status Breakdown")
    fig.update_layout(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                      font_color="#CBD5E1", margin=dict(t=40,b=10,l=10,r=10))
    display_cols = ["partner_id","partner_name","certification_name","exam_id","issued_date","expiry_date","status"]
    return fc[display_cols].reset_index(drop=True), fig

# ─────────────────────────────────────────────────────────────────────────────
# TAB 3 — SNOWFLAKE WAREHOUSE
# ─────────────────────────────────────────────────────────────────────────────
def build_snowflake(table_choice):
    tables = {
        "fact_deals  (120 rows)": sf_fact_deals,
        "dim_partners (30 rows)": sf_dim,
    }
    df = tables.get(table_choice, sf_fact_deals)
    pipe_by_sol = sf_fact_deals.groupby("solution_area")["weighted_value"].sum().reset_index()
    fig1 = px.bar(pipe_by_sol.sort_values("weighted_value", ascending=True),
                  x="weighted_value", y="solution_area", orientation="h",
                  title="Weighted Pipeline by Solution Area",
                  color_discrete_sequence=["#38BDF8"])
    fig1.update_layout(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                       font_color="#CBD5E1", margin=dict(t=40,b=40,l=160,r=20), showlegend=False)
    rev_by_reg = sf_fact_deals.groupby("region")["revenue_recognized"].sum().reset_index()
    fig2 = px.bar(rev_by_reg, x="region", y="revenue_recognized",
                  title="Recognized Revenue by Region",
                  color_discrete_sequence=["#A78BFA"])
    fig2.update_layout(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                       font_color="#CBD5E1", margin=dict(t=40,b=40,l=30,r=10), showlegend=False)
    return df.head(50).reset_index(drop=True), fig1, fig2

# ─────────────────────────────────────────────────────────────────────────────
# TAB 4 — dbt / COALESCE PIPELINES
# ─────────────────────────────────────────────────────────────────────────────
def build_pipelines():
    color_map  = {"success":"#10B981","error":"#EF4444","skipped":"#94A3B8"}
    fig_dbt = px.bar(dbt_models.sort_values("duration_seconds", ascending=False),
                     x="model_name", y="duration_seconds", color="status",
                     title="dbt Model Run Duration (seconds)",
                     color_discrete_map=color_map)
    fig_dbt.update_layout(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                          font_color="#CBD5E1", margin=dict(t=40,b=100,l=30,r=10),
                          xaxis_tickangle=-35)
    fig_coal = px.scatter(coal_pipe, x="lineage_parents", y="lineage_children",
                          size="row_count", color="node_type", text="node_name",
                          title="Coalesce Node Lineage Map (size = row count)",
                          color_discrete_sequence=px.colors.qualitative.Pastel)
    fig_coal.update_traces(textposition="top center", textfont_size=9)
    fig_coal.update_layout(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                           font_color="#CBD5E1", margin=dict(t=40,b=40,l=30,r=10))
    return (dbt_models.reset_index(drop=True),
            coal_pipe.reset_index(drop=True),
            fig_dbt, fig_coal)

# ─────────────────────────────────────────────────────────────────────────────
# TAB 5 — DATABRICKS USAGE & COST
# ─────────────────────────────────────────────────────────────────────────────
def build_usage(partner_filter, product_filter):
    fu = db_usage.copy()
    if partner_filter != "All": fu = fu[fu["partner_name"] == partner_filter]
    if product_filter != "All": fu = fu[fu["product"]       == product_filter]

    monthly = fu.groupby("month")[["dbu_consumed","cost_usd"]].sum().reset_index()
    fig_trend = make_subplots(specs=[[{"secondary_y": True}]])
    fig_trend.add_trace(go.Bar(x=monthly["month"], y=monthly["dbu_consumed"],
                               name="DBU Consumed", marker_color="#38BDF8"), secondary_y=False)
    fig_trend.add_trace(go.Scatter(x=monthly["month"], y=monthly["cost_usd"],
                                   name="Cost USD", line=dict(color="#F59E0B", width=2.5),
                                   mode="lines+markers"), secondary_y=True)
    fig_trend.update_layout(title="Monthly DBU Consumption & Cost",
                            paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                            font_color="#CBD5E1", margin=dict(t=50,b=60,l=30,r=30),
                            legend=dict(orientation="h", yanchor="bottom", y=1.02))
    fig_trend.update_xaxes(tickangle=-45)

    prod_cost = fu.groupby("product")["cost_usd"].sum().reset_index().sort_values("cost_usd", ascending=False)
    fig_prod = px.pie(prod_cost, names="product", values="cost_usd", hole=0.5,
                      title="Cost Share by Product",
                      color_discrete_sequence=px.colors.qualitative.Set3)
    fig_prod.update_layout(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                           font_color="#CBD5E1", margin=dict(t=40,b=10,l=10,r=10))

    overage = fu[fu["overage_flag"] == "Yes"].groupby("partner_name")["cost_usd"].sum().reset_index()
    overage = overage.sort_values("cost_usd", ascending=False).head(10)
    fig_over = px.bar(overage, x="partner_name", y="cost_usd",
                      title="Top 10 Partners by Overage Cost",
                      color_discrete_sequence=["#EF4444"])
    fig_over.update_layout(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                           font_color="#CBD5E1", margin=dict(t=40,b=80,l=30,r=10),
                           xaxis_tickangle=-30, showlegend=False)

    display = fu.groupby(["partner_name","product","sku"])[["dbu_consumed","cost_usd","cluster_hours"]]\
                .sum().round(2).reset_index()
    return display.reset_index(drop=True), fig_trend, fig_prod, fig_over

# ─────────────────────────────────────────────────────────────────────────────
# TAB 6 — PARTNER HEALTH (Databricks ML)
# ─────────────────────────────────────────────────────────────────────────────
def build_health(churn_filter, tier_filter):
    fh = db_health.copy()
    if churn_filter != "All": fh = fh[fh["churn_risk"] == churn_filter]
    if tier_filter  != "All": fh = fh[fh["tier"]       == tier_filter]

    fig_scatter = px.scatter(fh, x="health_score", y="deal_propensity_score",
                             color="churn_risk", size="cert_count",
                             hover_data=["partner_name","tier","recommendation"],
                             color_discrete_map={"High":"#EF4444","Medium":"#F59E0B","Low":"#10B981"},
                             title="Health Score vs Deal Propensity (size = cert count)")
    fig_scatter.update_layout(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                              font_color="#CBD5E1", margin=dict(t=50,b=40,l=40,r=20))

    fig_box = px.box(db_health, x="tier", y="health_score", color="tier",
                     color_discrete_map=COLORS, title="Health Score by Partner Tier",
                     category_orders={"tier":["Gold","Silver","Bronze"]})
    fig_box.update_layout(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                          font_color="#CBD5E1", margin=dict(t=40,b=40,l=30,r=10), showlegend=False)

    display_cols = ["partner_id","partner_name","tier","region","health_score","churn_risk",
                    "deal_propensity_score","cert_count","active_deals","recommendation","last_scored"]
    return fh[display_cols].reset_index(drop=True), fig_scatter, fig_box

# ─────────────────────────────────────────────────────────────────────────────
# TAB 7 — LINEAR RAG NATURAL LANGUAGE QUERY
# ─────────────────────────────────────────────────────────────────────────────

# Conversation history (list of {"role":..., "content":...})
_chat_history: list[dict] = []

EXAMPLE_QUESTIONS = [
    "Which Gold partners in EMEA have a churn risk of High?",
    "Show me the top 5 partners by total deal value",
    "How many certifications are expiring soon per region?",
    "What is the average health score per tier?",
    "List partners with more than 3 active deals and a health score above 70",
    "Which Databricks products have the highest total cost this year?",
    "Show monthly DBU consumption trend for all partners",
    "Which dbt models failed their last run?",
]

SCHEMA_HTML = """
<details style="background:#1E293B;border-radius:10px;padding:12px 16px;border:1px solid #334155;margin-bottom:8px;">
  <summary style="color:#38BDF8;font-weight:700;cursor:pointer;font-size:13px;">📋 Available tables &amp; columns</summary>
  <div style="margin-top:10px;font-size:12px;color:#94A3B8;font-family:monospace;line-height:1.8;">
    <b style="color:#E2E8F0;">ms_partners</b> — partner_id, partner_name, mpn_id, tier, region, solution_area, status, country, employee_count, annual_revenue_usd<br>
    <b style="color:#E2E8F0;">ms_deals</b> — deal_id, partner_id, partner_name, deal_name, stage, solution_area, deal_value_usd, co_sell, created_date, estimated_close_date, deal_owner, region<br>
    <b style="color:#E2E8F0;">ms_certs</b> — cert_id, partner_id, partner_name, certification_name, issued_date, expiry_date, status, issuing_body, exam_id<br>
    <b style="color:#E2E8F0;">sf_fact_deals</b> — deal_id, partner_id, partner_name, stage, solution_area, deal_value_usd, revenue_recognized, days_to_close, pipeline_weight, weighted_value<br>
    <b style="color:#E2E8F0;">sf_dim_partners</b> — partner_id, partner_name, tier, region, …<br>
    <b style="color:#E2E8F0;">db_usage</b> — partner_id, partner_name, product, sku, month, dbu_consumed, cost_usd, overage_flag, cluster_hours<br>
    <b style="color:#E2E8F0;">db_health</b> — partner_id, partner_name, tier, region, health_score, churn_risk, deal_propensity_score, cert_count, active_deals, recommendation<br>
    <b style="color:#E2E8F0;">dbt_models</b> — model_name, schema, status, last_run_at, duration_seconds, rows_affected, tests_passed, tests_failed<br>
    <b style="color:#E2E8F0;">coalesce_nodes</b> — node_name, node_type, database, schema, run_status, last_run_at, row_count, execution_time_sec, lineage_parents, lineage_children
  </div>
</details>"""


def _render_chart(df: pd.DataFrame, spec: dict) -> go.Figure | None:
    """Try to build a Plotly chart from the retrieval hits."""
    if not spec or spec.get("chart_type") == "none" or df.empty:
        return None
    ct = spec.get("chart_type", "none")
    x  = spec.get("x") if spec.get("x") in df.columns else None
    y  = spec.get("y") if spec.get("y") in df.columns else None
    c  = spec.get("color") if spec.get("color") in df.columns else None

    _layout = dict(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                   font_color="#CBD5E1", margin=dict(t=50,b=50,l=40,r=20))
    try:
        if ct == "bar" and x and y:
            fig = px.bar(df, x=x, y=y, color=c)
        elif ct == "line" and x and y:
            fig = px.line(df, x=x, y=y, color=c)
        elif ct == "pie" and x and y:
            fig = px.pie(df, names=x, values=y, hole=0.45)
        elif ct == "scatter" and x and y:
            fig = px.scatter(df, x=x, y=y, color=c)
        elif ct == "histogram" and x:
            fig = px.histogram(df, x=x, color=c)
        else:
            return None
        fig.update_layout(**_layout)
        return fig
    except Exception:
        return None


def dbgpt_query(question: str, history_state: list[dict], progress=gr.Progress(track_tqdm=False)):
    """
    Backward-compatible single-query wrapper.
    """
    if not question.strip():
        return history_state, "", pd.DataFrame(), None, ""

    try:
        progress(0.05, desc="Retrieving markdown context...")
        result = tablerag_ask(question, history_state)
        progress(0.7, desc="Generating answer...")
    except Exception:
        _log_unexpected_error(question)
        raise
    provider = result.get("provider") or "unknown"
    providers_used = result.get("providers_used") or []
    provider_label = " -> ".join(providers_used) if providers_used else provider

    if result["error"]:
        _log_tablerag_error(question, result)
        status = f"""
        <div style="background:#2D1B1B;border-left:4px solid #EF4444;border-radius:8px;
                    padding:12px 16px;color:#FCA5A5;font-size:13px;">
          ⚠️ {result["error"]} <span style="opacity:.85">(provider: {provider_label})</span>
        </div>"""
        return history_state, "", pd.DataFrame(), None, status

    # Append to multi-turn history
    new_history = history_state + [
        {"role": "user",      "content": question},
        {"role": "assistant", "content": result.get("answer", "")},
    ]

    sql_display = result["sql"]
    df          = result["dataframe"]
    chart       = _render_chart(df, result["chart_spec"])

    rows = len(result.get("subqueries", []))
    status = f"""
    <div style="background:#0F2D1B;border-left:4px solid #10B981;border-radius:8px;
                padding:10px 16px;color:#6EE7B7;font-size:13px;">
      LinearRAG completed <b>{rows}</b> retrieval hit{'s' if rows != 1 else ''}. Provider: <b>{provider_label}</b>.
    </div>"""

    return new_history, sql_display, df, chart, status


def dbgpt_clear(history_state):
    return [], "", pd.DataFrame(), None, ""


def _example_btn(q):
    """Return a click handler that pre-fills the textbox with a sample question."""
    def handler():
        return q
    return handler


# ─────────────────────────────────────────────────────────────────────────────
# BUILD GRADIO UI
# ─────────────────────────────────────────────────────────────────────────────
CUSTOM_CSS = """
body, .gradio-container { background:#0F172A !important; color:#E2E8F0 !important; font-family:'Inter',sans-serif; }
.gr-tab-label { color:#CBD5E1 !important; font-weight:600; }
.tab-selected  { border-bottom:3px solid #38BDF8 !important; color:#38BDF8 !important; }
.gr-box, .gr-form { background:#1E293B !important; border:1px solid #334155 !important; border-radius:12px !important; }
button.primary { background:#38BDF8 !important; color:#0F172A !important; font-weight:700 !important; border-radius:8px !important; }
.gr-dropdown select { background:#1E293B !important; color:#E2E8F0 !important; border:1px solid #475569 !important; }
label span { color:#94A3B8 !important; font-size:13px !important; font-weight:600 !important; }
.gr-dataframe table { background:#1E293B !important; color:#E2E8F0 !important; }
.gr-dataframe th { background:#0F172A !important; color:#38BDF8 !important; font-weight:700; }
.gr-dataframe tr:hover td { background:#334155 !important; }
.dbgpt-sql textarea { font-family: 'JetBrains Mono', 'Fira Code', monospace !important;
                      background:#0D1117 !important; color:#7EE787 !important;
                      font-size:13px !important; border:1px solid #30363D !important; }
"""

HEADER_HTML = """
<div style="background:linear-gradient(135deg,#0F172A 0%,#1E3A5F 100%);
            padding:28px 32px;border-radius:16px;margin-bottom:8px;
            border:1px solid #1E3A8A;box-shadow:0 4px 24px rgba(56,189,248,0.1)">
  <div style="display:flex;align-items:center;gap:16px">
    <div style="font-size:40px">🧭</div>
    <div>
      <h1 style="margin:0;font-size:28px;font-weight:800;color:#F8FAFC;letter-spacing:-0.02em">
        Partner Management Command Center</h1>
      <p style="margin:4px 0 0;color:#94A3B8;font-size:14px">
        Unified intelligence across
        <span style="color:#00B4D8;font-weight:700">Microsoft</span> ·
        <span style="color:#29B5E8;font-weight:700">Snowflake</span> ·
        <span style="color:#FF694B;font-weight:700">dbt</span> ·
        <span style="color:#E36B20;font-weight:700">Databricks</span> ·
        <span style="color:#5B6FED;font-weight:700">Coalesce</span> ·
        <span style="color:#A78BFA;font-weight:700">AI Query</span>
      </p>
    </div>
  </div>
</div>"""

with gr.Blocks(css=CUSTOM_CSS, title="Partner Command Center", theme=gr.themes.Base()) as demo:

    gr.HTML(HEADER_HTML)

    # Global filters
    with gr.Row():
        g_region = gr.Dropdown(ALL_REGIONS, value="All", label="🌍 Region",  scale=1)
        g_tier   = gr.Dropdown(ALL_TIERS,   value="All", label="🏅 Tier",    scale=1)
        gr.HTML('<div style="flex:3"></div>')

    # ── TAB 1: OVERVIEW ──────────────────────────────────────────────────────
    with gr.Tab("🏠 Overview"):
        kpi_out  = gr.HTML()
        with gr.Row():
            fig_tier_out   = gr.Plot()
            fig_reg_out    = gr.Plot()
        with gr.Row():
            fig_funnel_out = gr.Plot()
            fig_health_out = gr.Plot()

        for widget in [g_region, g_tier]:
            widget.change(build_overview, [g_region, g_tier],
                          [kpi_out, fig_tier_out, fig_reg_out, fig_funnel_out, fig_health_out])
        demo.load(build_overview, [g_region, g_tier],
                  [kpi_out, fig_tier_out, fig_reg_out, fig_funnel_out, fig_health_out])

    # ── TAB 2: MICROSOFT ─────────────────────────────────────────────────────
    with gr.Tab("🪟 Partners & Deals"):
        with gr.Row():
            status_dd = gr.Dropdown(["All","Active","Inactive"], value="All", label="Status")
            stage_dd  = gr.Dropdown(["All"]+STAGE_ORDER, value="All", label="Deal Stage")
            cert_dd   = gr.Dropdown(["All","Valid","Expiring Soon","Expired"], value="All", label="Cert Status")

        with gr.Tab("Partners"):
            partner_tbl = gr.DataFrame(label="Partner Registry", interactive=False)
        with gr.Tab("Deals"):
            deals_tbl  = gr.DataFrame(label="Deal Pipeline", interactive=False)
            deals_fig  = gr.Plot()
        with gr.Tab("Certifications"):
            certs_tbl  = gr.DataFrame(label="Certifications", interactive=False)
            certs_fig  = gr.Plot()

        def refresh_ms(r, t, s, st, cs):
            return (build_partners(r, t, s),
                    *build_deals(r, t, st),
                    *build_certs(r, t, cs))

        ms_inputs  = [g_region, g_tier, status_dd, stage_dd, cert_dd]
        ms_outputs = [partner_tbl, deals_tbl, deals_fig, certs_tbl, certs_fig]
        for w in ms_inputs:
            w.change(refresh_ms, ms_inputs, ms_outputs)
        demo.load(refresh_ms, ms_inputs, ms_outputs)

    # ── TAB 3: SNOWFLAKE ─────────────────────────────────────────────────────
    with gr.Tab("❄️ Snowflake"):
        table_dd  = gr.Dropdown(["fact_deals  (120 rows)","dim_partners (30 rows)"],
                                 value="fact_deals  (120 rows)", label="Table Preview")
        sf_tbl    = gr.DataFrame(label="Table Preview (top 50 rows)", interactive=False)
        with gr.Row():
            sf_fig1 = gr.Plot()
            sf_fig2 = gr.Plot()

        table_dd.change(build_snowflake, [table_dd], [sf_tbl, sf_fig1, sf_fig2])
        demo.load(build_snowflake, [table_dd], [sf_tbl, sf_fig1, sf_fig2])

    # ── TAB 4: PIPELINES ─────────────────────────────────────────────────────
    with gr.Tab("⚙️ dbt / Coalesce"):
        with gr.Tab("dbt Models"):
            dbt_tbl  = gr.DataFrame(label="dbt Model Run Results", interactive=False)
            dbt_fig  = gr.Plot()
        with gr.Tab("Coalesce Nodes"):
            coal_tbl = gr.DataFrame(label="Coalesce Pipeline Nodes", interactive=False)
            coal_fig = gr.Plot()

        def refresh_pipe():
            a, b, c, d = build_pipelines()
            return a, c, b, d

        demo.load(refresh_pipe, [], [dbt_tbl, dbt_fig, coal_tbl, coal_fig])

    # ── TAB 5: DATABRICKS ────────────────────────────────────────────────────
    with gr.Tab("🔷 Usage & Cost"):
        with gr.Row():
            usage_partner = gr.Dropdown(ALL_PARTNERS, value="All", label="Partner")
            usage_product = gr.Dropdown(
                ["All"] + sorted(db_usage["product"].unique().tolist()),
                value="All", label="Product")
        usage_tbl  = gr.DataFrame(label="Usage Summary by Partner & Product", interactive=False)
        usage_fig1 = gr.Plot(label="Monthly Trend")
        with gr.Row():
            usage_fig2 = gr.Plot(label="Cost by Product")
            usage_fig3 = gr.Plot(label="Overage Leaders")

        for w in [usage_partner, usage_product]:
            w.change(build_usage, [usage_partner, usage_product],
                     [usage_tbl, usage_fig1, usage_fig2, usage_fig3])
        demo.load(build_usage, [usage_partner, usage_product],
                  [usage_tbl, usage_fig1, usage_fig2, usage_fig3])

    # ── TAB 6: HEALTH ────────────────────────────────────────────────────────
    with gr.Tab("🧠 Partner Health"):
        with gr.Row():
            churn_dd  = gr.Dropdown(["All","High","Medium","Low"], value="All", label="Churn Risk")
            htier_dd  = gr.Dropdown(ALL_TIERS, value="All", label="Tier")
        health_tbl  = gr.DataFrame(label="Partner Health Scores", interactive=False)
        with gr.Row():
            health_fig1 = gr.Plot(label="Score vs Deal Propensity")
            health_fig2 = gr.Plot(label="Score by Tier")

        for w in [churn_dd, htier_dd]:
            w.change(build_health, [churn_dd, htier_dd],
                     [health_tbl, health_fig1, health_fig2])
        demo.load(build_health, [churn_dd, htier_dd],
                  [health_tbl, health_fig1, health_fig2])

    # ── TAB 7: LINEAR RAG QUERY ─────────────────────────────────────────────
    with gr.Tab("🤖 Linear RAG Query"):
        gr.HTML("""
        <div style="background:linear-gradient(135deg,#1A0F2E 0%,#2D1B4E 100%);
                    border-radius:12px;padding:20px 24px;margin-bottom:16px;
                    border:1px solid #553C9A;">
          <h2 style="margin:0 0 8px;color:#E9D5FF;font-size:19px;font-weight:700;">
            🤖 Linear RAG Query — Answer + Retrieval</h2>
          <p style="margin:0;color:#A78BFA;font-size:13.5px;">
            Ask natural language questions. Apply filters for precise retrieval.
            Combines retrieved markdown context with a concise answer.
          </p>
        </div>""")

        # Global filters for hybrid queries
        with gr.Row():
            rag_region = gr.Dropdown(ALL_REGIONS, value="All", label="🌍 Region Filter", scale=1)
            rag_tier   = gr.Dropdown(ALL_TIERS, value="All", label="🏅 Tier Filter", scale=1)
            rag_source = gr.Dropdown(["All", "microsoft", "databricks", "snowflake", "dbt", "coalesce"], 
                                   value="All", label="📂 Data Source", scale=1)

        gr.HTML(SCHEMA_HTML)

        # State
        chat_history_state = gr.State([])

        # Examples
        gr.HTML('<div style="color:#94A3B8;font-size:12px;font-weight:600;margin:12px 0 6px;">💡 RAG Examples</div>')
        with gr.Row():
            ex_btns = [gr.Button(q, size="sm", variant="secondary") for q in [
                "Gold partners in EMEA with high health scores",
                "High churn risk partners in North America",
                "Compare usage costs between regions"
            ]]

        # Input
        with gr.Row():
            nl_input = gr.Textbox(
                placeholder="e.g. Show me top partners by deal value with context from knowledge base",
                label="Your hybrid query",
                lines=2,
                scale=5,
            )
            with gr.Column(scale=1):
                run_btn = gr.Button("▶ Run Query", variant="primary", size="large")
                clear_btn = gr.Button("🗑 Clear", variant="secondary")

        status_out = gr.HTML('<div style="background:#0F172A;border-left:4px solid #38BDF8;padding:10px 14px;color:#94A3B8;border-radius:8px;">Ask a question to start the LinearRAG assistant.</div>')

        sql_out = gr.Code(
            label="LLM Answer / Summary",
            language="markdown",
            lines=5,
            elem_classes=["dbgpt-sql"],
        )

        with gr.Row():
            result_tbl = gr.DataFrame(label="📊 Retrieved Passages", interactive=False, wrap=True)
        with gr.Row():
            result_chart = gr.Plot(label="📈 Retrieval Score Chart")

        # RAG Context (new)
        rag_context_out = gr.Textbox(
            label="📚 RAG Context (from Knowledge Base)",
            lines=6,
            interactive=False
        )

        # Wire examples
        for btn, q in zip(ex_btns, [
            "Gold partners in EMEA with high health scores",
            "High churn risk partners in North America",
            "Compare usage costs between regions"
        ]):
            btn.click(fn=lambda _q=q: _q, outputs=nl_input)

        # Updated query function with filters
        def hybrid_dbgpt_query(question, history, region, tier, source, progress=gr.Progress(track_tqdm=False)):
            if not question.strip():
                return history, "", pd.DataFrame(), None, "", ""
            
            try:
                progress(0.05, desc="Retrieving markdown context...")
                result = tablerag_ask(question, history, region=region, tier=tier, source=source)
                progress(0.7, desc="Generating answer...")
            except Exception:
                _log_unexpected_error(question, region=region, tier=tier, source=source)
                raise
            provider = result.get("provider") or "unknown"
            providers_used = result.get("providers_used") or []
            provider_label = " -> ".join(providers_used) if providers_used else provider
            
            if result["error"]:
                _log_tablerag_error(question, result, region=region, tier=tier, source=source)
                status = f"""<div style="background:#2D1B1B;border-left:4px solid #EF4444;padding:12px;color:#FCA5A5;">⚠️ {result["error"]} <span style="opacity:.85">(provider: {provider_label})</span></div>"""
                return history, "", pd.DataFrame(), None, status, ""
            
            new_history = history + [
                {"role": "user", "content": question},
                {"role": "assistant", "content": result.get("sql", "")}
            ]
            
            rows = len(result["dataframe"])
            steps = len(result.get("subqueries", []))
            status = f"""<div style="background:#0F2D1B;border-left:4px solid #10B981;padding:10px;color:#6EE7B7;">Returned {rows} retrieval hits across {steps} LinearRAG step{'s' if steps != 1 else ''}. Strategy: {result.get("strategy", "linear_rag")} + markdown context. Provider: <b>{provider_label}</b>.</div>"""
            
            return (new_history, result["sql"], result["dataframe"], 
                    _render_chart(result["dataframe"], result["chart_spec"]), 
                    status, result.get("trace", ""))

        # Bind Run button
        run_btn.click(
            fn=hybrid_dbgpt_query,
            inputs=[nl_input, chat_history_state, rag_region, rag_tier, rag_source],
            outputs=[chat_history_state, sql_out, result_tbl, result_chart, status_out, rag_context_out],
        )
        nl_input.submit(
            fn=hybrid_dbgpt_query,
            inputs=[nl_input, chat_history_state, rag_region, rag_tier, rag_source],
            outputs=[chat_history_state, sql_out, result_tbl, result_chart, status_out, rag_context_out],
        )

        clear_btn.click(
            fn=dbgpt_clear,
            inputs=[chat_history_state],
            outputs=[chat_history_state, sql_out, result_tbl, result_chart, status_out, rag_context_out],
        )

        gr.HTML("""
        <div style="background:linear-gradient(135deg,#1A0F2E 0%,#2D1B4E 100%);
                    border-radius:12px;padding:20px 24px;margin-bottom:12px;
                    border:1px solid #553C9A;">
          <h2 style="margin:0 0 6px;color:#E9D5FF;font-size:18px;font-weight:700;">
            🤖 Linear RAG — Natural Language Query Engine</h2>
          <p style="margin:0;color:#A78BFA;font-size:13px;">
            Ask questions in plain English across all partner data sources.
            The engine retrieves markdown context and generates a concise answer.
            Conversation is multi-turn — follow-up questions are supported.
          </p>
        </div>""")

        gr.HTML(SCHEMA_HTML)

        # State: multi-turn conversation history
        chat_history_state = gr.State([])

        # Example question buttons
        gr.HTML('<div style="color:#94A3B8;font-size:12px;font-weight:600;margin-bottom:6px;">💡 Example questions</div>')
        with gr.Row():
            ex_btns = [gr.Button(q, size="sm", variant="secondary") for q in EXAMPLE_QUESTIONS[:4]]
        with gr.Row():
            ex_btns2 = [gr.Button(q, size="sm", variant="secondary") for q in EXAMPLE_QUESTIONS[4:]]

        # Input row
        with gr.Row():
            nl_input  = gr.Textbox(
                placeholder="e.g. Which Gold partners in EMEA have high churn risk?",
                label="Your question",
                lines=2,
                scale=5,
            )
            with gr.Column(scale=1):
                run_btn   = gr.Button("▶ Run", variant="primary")
                clear_btn = gr.Button("🗑 Clear", variant="secondary")

        # Status
        status_out = gr.HTML()

        # SQL output
        sql_out = gr.Code(
            label="LLM Answer / Summary",
            language="markdown",
            lines=6,
            elem_classes=["dbgpt-sql"],
        )

        # Results
        with gr.Row():
            result_tbl = gr.DataFrame(label="Retrieved Passages", interactive=False, wrap=True)
        with gr.Row():
            result_chart = gr.Plot(label="Retrieval Score Chart")

        # Wire example buttons → textbox
        all_ex_btns = ex_btns + ex_btns2
        for btn, q in zip(all_ex_btns, EXAMPLE_QUESTIONS):
            btn.click(fn=lambda _q=q: _q, outputs=nl_input)

        # Wire Run
        run_btn.click(
            fn=dbgpt_query,
            inputs=[nl_input, chat_history_state],
            outputs=[chat_history_state, sql_out, result_tbl, result_chart, status_out],
        )
        nl_input.submit(
            fn=dbgpt_query,
            inputs=[nl_input, chat_history_state],
            outputs=[chat_history_state, sql_out, result_tbl, result_chart, status_out],
        )

        # Wire Clear
        clear_btn.click(
            fn=dbgpt_clear,
            inputs=[chat_history_state],
            outputs=[chat_history_state, sql_out, result_tbl, result_chart, status_out],
        )

    gr.HTML("""
    <div style="text-align:center;color:#475569;font-size:12px;padding:16px 0 4px">
      Partner Command Center — Synthetic Demo Environment ·
      <span style="color:#38BDF8">Microsoft</span> ·
      <span style="color:#29B5E8">Snowflake</span> ·
      <span style="color:#FF694B">dbt</span> ·
      <span style="color:#E36B20">Databricks</span> ·
      <span style="color:#5B6FED">Coalesce</span> ·
      <span style="color:#A78BFA">AI Query</span>
    </div>""")

if __name__ == "__main__":
    # demo.launch(server_name="127.0.0.1", server_port=7860, share=False)
    demo.queue()
    demo.launch(server_name="127.0.0.1", server_port=7860, share=True)
