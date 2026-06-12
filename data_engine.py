"""
data_engine.py - Pure-Python data and chart layer.
All build_* functions are extracted from app.py with no Gradio dependency.
Imported by dash_app.py to power the Dash frontend.
"""

import sys, os
sys.path.insert(0, os.path.dirname(__file__))

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import warnings
warnings.filterwarnings("ignore")

from utils.linear_query_engine import ask as tablerag_ask, get_connection  # noqa: F401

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

ALL_PARTNERS = ["All"] + sorted(ms_partners["partner_name"].tolist())
ALL_REGIONS  = ["All"] + sorted(ms_partners["region"].unique().tolist())
ALL_TIERS    = ["All", "Gold", "Silver", "Bronze"]

COLORS = {
    "Gold": "#F59E0B", "Silver": "#94A3B8", "Bronze": "#B45309",
    "Active": "#10B981", "Inactive": "#EF4444",
    "bg": "#0F172A", "card": "#1E293B", "accent": "#38BDF8",
    "success": "#10B981", "warn": "#F59E0B", "error": "#EF4444",
}

STAGE_ORDER = ["Prospect", "Qualification", "Proposal", "Negotiation", "Closed-Won", "Closed-Lost"]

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

_PLOT = dict(
    paper_bgcolor="rgba(0,0,0,0)",
    plot_bgcolor="rgba(0,0,0,0)",
    font_color="#CBD5E1",
)

# Pre-warm SQLite DB so first query is fast
get_connection()


# ── Shared filter helper ───────────────────────────────────────────────────────
def filter_partners(df, region="All", tier="All", id_col="partner_id"):
    ids = ms_partners.copy()
    if region != "All":
        ids = ids[ids["region"] == region]
    if tier != "All":
        ids = ids[ids["tier"] == tier]
    valid = ids["partner_id"].tolist()
    return df[df[id_col].isin(valid)]


# ── TAB 1 — OVERVIEW ─────────────────────────────────────────────────────────
def get_kpi_data(region="All", tier="All"):
    """Return a dict of KPI scalar values (no HTML)."""
    fp = filter_partners(ms_partners, region, tier, "partner_id")
    fd = filter_partners(ms_deals,    region, tier, "partner_id")
    fh = filter_partners(db_health,   region, tier, "partner_id")
    return {
        "total_partners":  int(len(fp)),
        "active_partners": int((fp["status"] == "Active").sum()),
        "total_pipeline":  float(fd[fd["stage"].isin(["Prospect", "Qualification", "Proposal", "Negotiation"])]["deal_value_usd"].sum()),
        "closed_won_rev":  float(fd[fd["stage"] == "Closed-Won"]["deal_value_usd"].sum()),
        "avg_health":      float(fh["health_score"].mean()) if len(fh) else 0.0,
        "certs_expiring":  int(len(ms_certs[ms_certs["status"] == "Expiring Soon"])),
        "high_churn":      int((fh["churn_risk"] == "High").sum()),
        "dbt_models_count": int(len(dbt_models)),
    }


def build_overview_figs(region="All", tier="All"):
    """Return the 4 overview Plotly figures."""
    fp = filter_partners(ms_partners, region, tier, "partner_id")
    fd = filter_partners(ms_deals,    region, tier, "partner_id")
    fh = filter_partners(db_health,   region, tier, "partner_id")

    tier_counts = fp["tier"].value_counts().reset_index()
    tier_counts.columns = ["tier", "count"]
    fig_tier = px.pie(tier_counts, names="tier", values="count", hole=0.6,
                      color="tier", color_discrete_map=COLORS,
                      title="Partner Tier Distribution")
    fig_tier.update_layout(**_PLOT, title_font_size=14,
                           margin=dict(t=40, b=10, l=10, r=10), showlegend=True)

    reg_cnt = fp.groupby("region").size().reset_index(name="count")
    fig_reg = px.bar(reg_cnt, x="region", y="count", color="count",
                     color_continuous_scale="Blues", title="Partners by Region")
    fig_reg.update_layout(**_PLOT, title_font_size=14,
                          margin=dict(t=40, b=40, l=30, r=10),
                          showlegend=False, coloraxis_showscale=False)

    stage_val = fd.groupby("stage")["deal_value_usd"].sum().reindex(STAGE_ORDER, fill_value=0).reset_index()
    stage_val.columns = ["stage", "value"]
    fig_funnel = px.funnel(stage_val, x="value", y="stage", title="Deal Pipeline Funnel ($)")
    fig_funnel.update_layout(**_PLOT, title_font_size=14, margin=dict(t=40, b=10, l=10, r=10))

    fig_health = px.histogram(fh, x="health_score", nbins=15,
                              color_discrete_sequence=["#38BDF8"],
                              title="Partner Health Score Distribution")
    fig_health.update_layout(**_PLOT, title_font_size=14, margin=dict(t=40, b=40, l=30, r=10))

    return fig_tier, fig_reg, fig_funnel, fig_health


# ── TAB 2 — PARTNERS & DEALS (Microsoft) ─────────────────────────────────────
def build_partners(region="All", tier="All", status_filter="All"):
    fp = ms_partners.copy()
    if region != "All":       fp = fp[fp["region"] == region]
    if tier   != "All":       fp = fp[fp["tier"]   == tier]
    if status_filter != "All": fp = fp[fp["status"] == status_filter]
    cols = ["partner_id", "partner_name", "tier", "region", "solution_area",
            "status", "country", "employee_count", "enrolled_date"]
    return fp[cols].reset_index(drop=True)


def build_deals(region="All", tier="All", stage_filter="All"):
    fd = ms_deals.copy()
    if region != "All":       fd = fd[fd["region"] == region]
    if stage_filter != "All": fd = fd[fd["stage"]  == stage_filter]
    fd = fd.merge(ms_partners[["partner_id", "tier"]], on="partner_id", how="left")
    if tier != "All": fd = fd[fd["tier"] == tier]
    sv = fd.groupby("stage")["deal_value_usd"].sum().reindex(STAGE_ORDER, fill_value=0).reset_index()
    sv.columns = ["stage", "total_value"]
    fig = px.bar(sv, x="stage", y="total_value", color="stage",
                 title="Total Deal Value by Stage",
                 color_discrete_sequence=px.colors.qualitative.Set2)
    fig.update_layout(**_PLOT, showlegend=False, margin=dict(t=40, b=40, l=30, r=10))
    cols = ["deal_id", "partner_name", "deal_name", "stage", "solution_area",
            "deal_value_usd", "co_sell", "created_date", "estimated_close_date", "deal_owner"]
    return fd[cols].reset_index(drop=True), fig


def build_certs(region="All", tier="All", cert_status="All"):
    fc = ms_certs.copy()
    fc = fc.merge(ms_partners[["partner_id", "region", "tier"]], on="partner_id", how="left")
    if region != "All":      fc = fc[fc["region"] == region]
    if tier   != "All":      fc = fc[fc["tier"]   == tier]
    if cert_status != "All": fc = fc[fc["status"] == cert_status]
    status_cnt = fc["status"].value_counts().reset_index()
    status_cnt.columns = ["status", "count"]
    color_map = {"Valid": "#10B981", "Expiring Soon": "#F59E0B", "Expired": "#EF4444"}
    fig = px.pie(status_cnt, names="status", values="count", hole=0.55,
                 color="status", color_discrete_map=color_map,
                 title="Certification Status Breakdown")
    fig.update_layout(**_PLOT, margin=dict(t=40, b=10, l=10, r=10))
    cols = ["partner_id", "partner_name", "certification_name",
            "exam_id", "issued_date", "expiry_date", "status"]
    return fc[cols].reset_index(drop=True), fig


# ── TAB 3 — SNOWFLAKE WAREHOUSE ───────────────────────────────────────────────
def build_snowflake(table_choice="fact_deals  (120 rows)"):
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
    fig1.update_layout(**_PLOT, margin=dict(t=40, b=40, l=160, r=20), showlegend=False)

    rev_by_reg = sf_fact_deals.groupby("region")["revenue_recognized"].sum().reset_index()
    fig2 = px.bar(rev_by_reg, x="region", y="revenue_recognized",
                  title="Recognized Revenue by Region",
                  color_discrete_sequence=["#A78BFA"])
    fig2.update_layout(**_PLOT, margin=dict(t=40, b=40, l=30, r=10), showlegend=False)

    return df.head(50).reset_index(drop=True), fig1, fig2


# ── TAB 4 — dbt / COALESCE PIPELINES ─────────────────────────────────────────
def build_pipelines():
    color_map = {"success": "#10B981", "error": "#EF4444", "skipped": "#94A3B8"}
    fig_dbt = px.bar(dbt_models.sort_values("duration_seconds", ascending=False),
                     x="model_name", y="duration_seconds", color="status",
                     title="dbt Model Run Duration (seconds)",
                     color_discrete_map=color_map)
    fig_dbt.update_layout(**_PLOT, margin=dict(t=40, b=100, l=30, r=10), xaxis_tickangle=-35)

    fig_coal = px.scatter(coal_pipe, x="lineage_parents", y="lineage_children",
                          size="row_count", color="node_type", text="node_name",
                          title="Coalesce Node Lineage Map (size = row count)",
                          color_discrete_sequence=px.colors.qualitative.Pastel)
    fig_coal.update_traces(textposition="top center", textfont_size=9)
    fig_coal.update_layout(**_PLOT, margin=dict(t=40, b=40, l=30, r=10))

    return (dbt_models.reset_index(drop=True),
            coal_pipe.reset_index(drop=True),
            fig_dbt, fig_coal)


# ── TAB 5 — DATABRICKS USAGE & COST ──────────────────────────────────────────
def build_usage(partner_filter="All", product_filter="All"):
    fu = db_usage.copy()
    if partner_filter != "All": fu = fu[fu["partner_name"] == partner_filter]
    if product_filter != "All": fu = fu[fu["product"]      == product_filter]

    monthly = fu.groupby("month")[["dbu_consumed", "cost_usd"]].sum().reset_index()
    fig_trend = make_subplots(specs=[[{"secondary_y": True}]])
    fig_trend.add_trace(go.Bar(x=monthly["month"], y=monthly["dbu_consumed"],
                               name="DBU Consumed", marker_color="#38BDF8"), secondary_y=False)
    fig_trend.add_trace(go.Scatter(x=monthly["month"], y=monthly["cost_usd"],
                                   name="Cost USD", line=dict(color="#F59E0B", width=2.5),
                                   mode="lines+markers"), secondary_y=True)
    fig_trend.update_layout(title="Monthly DBU Consumption & Cost", **_PLOT,
                            margin=dict(t=50, b=60, l=30, r=30),
                            legend=dict(orientation="h", yanchor="bottom", y=1.02))
    fig_trend.update_xaxes(tickangle=-45)

    prod_cost = fu.groupby("product")["cost_usd"].sum().reset_index().sort_values("cost_usd", ascending=False)
    fig_prod = px.pie(prod_cost, names="product", values="cost_usd", hole=0.5,
                      title="Cost Share by Product",
                      color_discrete_sequence=px.colors.qualitative.Set3)
    fig_prod.update_layout(**_PLOT, margin=dict(t=40, b=10, l=10, r=10))

    overage = fu[fu["overage_flag"] == "Yes"].groupby("partner_name")["cost_usd"].sum().reset_index()
    overage = overage.sort_values("cost_usd", ascending=False).head(10)
    fig_over = px.bar(overage, x="partner_name", y="cost_usd",
                      title="Top 10 Partners by Overage Cost",
                      color_discrete_sequence=["#EF4444"])
    fig_over.update_layout(**_PLOT, margin=dict(t=40, b=80, l=30, r=10),
                           xaxis_tickangle=-30, showlegend=False)

    display = (fu.groupby(["partner_name", "product", "sku"])
               [["dbu_consumed", "cost_usd", "cluster_hours"]]
               .sum().round(2).reset_index())
    return display.reset_index(drop=True), fig_trend, fig_prod, fig_over


# ── TAB 6 — PARTNER HEALTH (Databricks ML) ───────────────────────────────────
def build_health(churn_filter="All", tier_filter="All"):
    fh = db_health.copy()
    if churn_filter != "All": fh = fh[fh["churn_risk"] == churn_filter]
    if tier_filter  != "All": fh = fh[fh["tier"]       == tier_filter]

    fig_scatter = px.scatter(fh, x="health_score", y="deal_propensity_score",
                             color="churn_risk", size="cert_count",
                             hover_data=["partner_name", "tier", "recommendation"],
                             color_discrete_map={"High": "#EF4444", "Medium": "#F59E0B", "Low": "#10B981"},
                             title="Health Score vs Deal Propensity (size = cert count)")
    fig_scatter.update_layout(**_PLOT, margin=dict(t=50, b=40, l=40, r=20))

    fig_box = px.box(db_health, x="tier", y="health_score", color="tier",
                     color_discrete_map=COLORS, title="Health Score by Partner Tier",
                     category_orders={"tier": ["Gold", "Silver", "Bronze"]})
    fig_box.update_layout(**_PLOT, margin=dict(t=40, b=40, l=30, r=10), showlegend=False)

    cols = ["partner_id", "partner_name", "tier", "region", "health_score", "churn_risk",
            "deal_propensity_score", "cert_count", "active_deals", "recommendation", "last_scored"]
    return fh[cols].reset_index(drop=True), fig_scatter, fig_box


# ── TAB 7 — AI query chart helper ─────────────────────────────────────────────
def render_chart(df: pd.DataFrame, spec: dict) -> go.Figure:
    """Build a Plotly figure from a chart spec dict returned by tablerag_ask."""
    if not spec or spec.get("chart_type") == "none" or df.empty:
        return go.Figure()
    ct = spec.get("chart_type", "none")
    x  = spec.get("x")     if spec.get("x")     in df.columns else None
    y  = spec.get("y")     if spec.get("y")     in df.columns else None
    c  = spec.get("color") if spec.get("color") in df.columns else None
    try:
        if   ct == "bar"       and x and y: fig = px.bar(df, x=x, y=y, color=c)
        elif ct == "line"      and x and y: fig = px.line(df, x=x, y=y, color=c)
        elif ct == "pie"       and x and y: fig = px.pie(df, names=x, values=y, hole=0.45)
        elif ct == "scatter"   and x and y: fig = px.scatter(df, x=x, y=y, color=c)
        elif ct == "histogram" and x:       fig = px.histogram(df, x=x, color=c)
        else:                               return go.Figure()
        fig.update_layout(**_PLOT, margin=dict(t=50, b=50, l=40, r=20))
        return fig
    except Exception:
        return go.Figure()
