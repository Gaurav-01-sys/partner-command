"""
Partner Management Command Center — Dash by Plotly
Replaces the Gradio frontend with a fast, responsive Dash SPA.

Shareable public link: powered by pyngrok (same mechanism as Gradio share=True).
Run:  python dash_app.py
Then open the printed URL from any browser / share it with teammates.
"""

import sys, os, json as _json
import traceback
sys.path.insert(0, os.path.dirname(__file__))

from utils.runtime_logging import setup_runtime_logging

LOG_FILES = setup_runtime_logging("dash_app")

import dash
from dash import dcc, html, Input, Output, State, callback, no_update, ctx, ALL
import dash_bootstrap_components as dbc
import dash_ag_grid as dag
import plotly.graph_objects as go

from data_engine import (
    ALL_PARTNERS, ALL_REGIONS, ALL_TIERS, STAGE_ORDER,
    db_usage,
    get_kpi_data, build_overview_figs,
    build_partners, build_deals, build_certs,
    build_snowflake, build_pipelines,
    build_usage, build_health,
    render_chart, tablerag_ask,
    EXAMPLE_QUESTIONS,
)

# ── App init ──────────────────────────────────────────────────────────────────
app = dash.Dash(
    __name__,
    external_stylesheets=[
        dbc.themes.SLATE,
        "https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800"
        "&family=JetBrains+Mono:wght@400;500&display=swap",
    ],
    suppress_callback_exceptions=True,
    title="Partner Command Center",
    meta_tags=[
        {"name": "viewport", "content": "width=device-width, initial-scale=1"},
        {"name": "description", "content": "Partner Management Command Center — Microsoft, Snowflake, dbt, Databricks, Coalesce"},
    ],
)
server = app.server  # Expose Flask server for WSGI deployment


def _log_tablerag_error(question, result, region, tier, source):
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


def _log_unexpected_error(question, region, tier, source):
    print(
        (
            "[LinearRAG][UNEXPECTED] "
            f"region={region} tier={tier} source={source} question={question!r}"
        ),
        file=sys.stderr,
        flush=True,
    )
    traceback.print_exc()


# ── Utility helpers ───────────────────────────────────────────────────────────
def make_col_defs(df):
    """Generate AG Grid columnDefs from a DataFrame."""
    return [
        {
            "field": col,
            "headerName": col.replace("_", " ").title(),
            "filter": True,
            "sortable": True,
            "resizable": True,
            "minWidth": 100,
        }
        for col in df.columns
    ]


def empty_grid(grid_id, height="400px"):
    return dag.AgGrid(
        id=grid_id,
        columnDefs=[],
        rowData=[],
        defaultColDef={"resizable": True, "sortable": True, "filter": True, "minWidth": 100},
        dashGridOptions={"pagination": True, "paginationPageSize": 15, "animateRows": True},
        style={"height": height, "width": "100%"},
        className="ag-theme-alpine-dark",
    )


def make_graph(graph_id):
    return dcc.Graph(
        id=graph_id,
        figure=go.Figure(layout=dict(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)")),
        config={"displayModeBar": False, "responsive": True},
        style={"minHeight": "320px"},
    )


def kpi_row(data: dict):
    """Build an 8-card KPI row from a data dict returned by get_kpi_data()."""
    cards_spec = [
        ("🤝 Total Partners",   str(data["total_partners"]),                         "#38BDF8"),
        ("✅ Active",            str(data["active_partners"]),                         "#10B981"),
        ("💰 Pipeline Value",   f"${data['total_pipeline']:,.0f}",                    "#A78BFA"),
        ("🏆 Closed-Won Rev",  f"${data['closed_won_rev']:,.0f}",                    "#F59E0B"),
        ("❤️ Avg Health",       f"{data['avg_health']:.1f}/100",                      "#34D399"),
        ("📜 Certs Expiring",   str(data["certs_expiring"]),                          "#FBBF24"),
        ("⚠️ High Churn Risk",  str(data["high_churn"]),                              "#EF4444"),
        ("📦 dbt Models",       str(data["dbt_models_count"]),                        "#818CF8"),
    ]
    cols = []
    for label, value, color in cards_spec:
        cols.append(
            dbc.Col(
                html.Div(
                    [
                        html.P(label, className="kpi-label"),
                        html.H3(
                            value,
                            style={
                                "color": color,
                                "margin": "0",
                                "fontSize": "22px",
                                "fontWeight": "800",
                                "letterSpacing": "-0.02em",
                            },
                        ),
                    ],
                    className="kpi-card",
                    style={"borderLeft": f"4px solid {color}"},
                ),
                xs=6, sm=4, md=3,
            )
        )
    return dbc.Row(cols, className="g-3 mb-3")


# ── Pre-load static (no-filter) pipeline data ─────────────────────────────────
_dbt_df, _coal_df, _dbt_fig, _coal_fig = build_pipelines()

# ── Layout components ─────────────────────────────────────────────────────────

HEADER = html.Div(
    html.Div(
        [
            html.Span("🧭", style={"fontSize": "40px", "lineHeight": "1"}),
            html.Div(
                [
                    html.H1(
                        "Partner Management Command Center",
                        style={
                            "margin": "0",
                            "fontSize": "26px",
                            "fontWeight": "800",
                            "color": "#F8FAFC",
                            "letterSpacing": "-0.02em",
                        },
                    ),
                    html.P(
                        [
                            "Unified intelligence across ",
                            html.Span("Microsoft",  style={"color": "#00B4D8", "fontWeight": 700}), " · ",
                            html.Span("Snowflake",  style={"color": "#29B5E8", "fontWeight": 700}), " · ",
                            html.Span("dbt",        style={"color": "#FF694B", "fontWeight": 700}), " · ",
                            html.Span("Databricks", style={"color": "#E36B20", "fontWeight": 700}), " · ",
                            html.Span("Coalesce",   style={"color": "#5B6FED", "fontWeight": 700}), " · ",
                            html.Span("AI Query",   style={"color": "#A78BFA", "fontWeight": 700}),
                        ],
                        style={"margin": "4px 0 0", "color": "#94A3B8", "fontSize": "13px"},
                    ),
                ]
            ),
        ],
        style={"display": "flex", "alignItems": "center", "gap": "16px"},
    ),
    className="header-banner",
)

GLOBAL_FILTERS = dbc.Row(
    [
        dbc.Col(
            [
                html.Label("🌍 Region", className="filter-label"),
                dcc.Dropdown(
                    id="g-region",
                    options=[{"label": r, "value": r} for r in ALL_REGIONS],
                    value="All",
                    clearable=False,
                ),
            ],
            md=2, sm=6, xs=12,
        ),
        dbc.Col(
            [
                html.Label("🏅 Tier", className="filter-label"),
                dcc.Dropdown(
                    id="g-tier",
                    options=[{"label": t, "value": t} for t in ALL_TIERS],
                    value="All",
                    clearable=False,
                ),
            ],
            md=2, sm=6, xs=12,
        ),
    ],
    className="mb-4 mt-3 g-3",
)

# ─────────────────────────────────────────────────────────────────────────────
# TAB 1 — OVERVIEW
# ─────────────────────────────────────────────────────────────────────────────
tab_overview = dbc.Tab(
    [
        html.Div(id="kpi-cards", className="mb-3"),
        dbc.Row(
            [
                dbc.Col(make_graph("fig-tier"),         md=6),
                dbc.Col(make_graph("fig-reg"),          md=6),
            ],
            className="g-3",
        ),
        dbc.Row(
            [
                dbc.Col(make_graph("fig-funnel"),       md=6),
                dbc.Col(make_graph("fig-health-dist"),  md=6),
            ],
            className="g-3 mt-1",
        ),
    ],
    label="🏠 Overview",
    tab_id="tab-overview",
)

# ─────────────────────────────────────────────────────────────────────────────
# TAB 2 — PARTNERS & DEALS (Microsoft)
# ─────────────────────────────────────────────────────────────────────────────
tab_ms = dbc.Tab(
    [
        dbc.Row(
            [
                dbc.Col(
                    [
                        html.Label("Status", className="filter-label"),
                        dcc.Dropdown(
                            id="status-dd",
                            options=[{"label": s, "value": s} for s in ["All", "Active", "Inactive"]],
                            value="All", clearable=False,
                        ),
                    ],
                    md=3, sm=6,
                ),
                dbc.Col(
                    [
                        html.Label("Deal Stage", className="filter-label"),
                        dcc.Dropdown(
                            id="stage-dd",
                            options=[{"label": s, "value": s} for s in ["All"] + STAGE_ORDER],
                            value="All", clearable=False,
                        ),
                    ],
                    md=3, sm=6,
                ),
                dbc.Col(
                    [
                        html.Label("Cert Status", className="filter-label"),
                        dcc.Dropdown(
                            id="cert-dd",
                            options=[{"label": s, "value": s} for s in ["All", "Valid", "Expiring Soon", "Expired"]],
                            value="All", clearable=False,
                        ),
                    ],
                    md=3, sm=6,
                ),
            ],
            className="mb-3 g-3",
        ),
        dbc.Tabs(
            [
                dbc.Tab(
                    [empty_grid("partners-grid", "430px")],
                    label="Partners", tab_id="sub-partners",
                ),
                dbc.Tab(
                    [
                        empty_grid("deals-grid", "360px"),
                        make_graph("deals-fig"),
                    ],
                    label="Deals", tab_id="sub-deals",
                ),
                dbc.Tab(
                    [
                        empty_grid("certs-grid", "360px"),
                        make_graph("certs-fig"),
                    ],
                    label="Certifications", tab_id="sub-certs",
                ),
            ],
            id="ms-sub-tabs",
            active_tab="sub-partners",
        ),
    ],
    label="🪟 Partners & Deals",
    tab_id="tab-ms",
)

# ─────────────────────────────────────────────────────────────────────────────
# TAB 3 — SNOWFLAKE
# ─────────────────────────────────────────────────────────────────────────────
tab_sf = dbc.Tab(
    [
        dbc.Row(
            dbc.Col(
                [
                    html.Label("Table Preview", className="filter-label"),
                    dcc.Dropdown(
                        id="table-dd",
                        options=[
                            {"label": "fact_deals (120 rows)",   "value": "fact_deals  (120 rows)"},
                            {"label": "dim_partners (30 rows)",  "value": "dim_partners (30 rows)"},
                        ],
                        value="fact_deals  (120 rows)",
                        clearable=False,
                    ),
                ],
                md=4,
            ),
            className="mb-3",
        ),
        empty_grid("sf-grid", "380px"),
        dbc.Row(
            [
                dbc.Col(make_graph("sf-fig1"), md=6),
                dbc.Col(make_graph("sf-fig2"), md=6),
            ],
            className="g-3 mt-2",
        ),
    ],
    label="❄️ Snowflake",
    tab_id="tab-sf",
)

# ─────────────────────────────────────────────────────────────────────────────
# TAB 4 — dbt / COALESCE  (static — no filter deps)
# ─────────────────────────────────────────────────────────────────────────────
tab_pipes = dbc.Tab(
    dbc.Tabs(
        [
            dbc.Tab(
                [
                    dcc.Graph(figure=_dbt_fig,  config={"displayModeBar": False, "responsive": True},
                              style={"minHeight": "320px"}),
                    dag.AgGrid(
                        columnDefs=make_col_defs(_dbt_df),
                        rowData=_dbt_df.to_dict("records"),
                        defaultColDef={"resizable": True, "sortable": True, "filter": True},
                        dashGridOptions={"pagination": True, "paginationPageSize": 15},
                        style={"height": "360px"},
                        className="ag-theme-alpine-dark",
                    ),
                ],
                label="dbt Models",
            ),
            dbc.Tab(
                [
                    dcc.Graph(figure=_coal_fig, config={"displayModeBar": False, "responsive": True},
                              style={"minHeight": "320px"}),
                    dag.AgGrid(
                        columnDefs=make_col_defs(_coal_df),
                        rowData=_coal_df.to_dict("records"),
                        defaultColDef={"resizable": True, "sortable": True, "filter": True},
                        dashGridOptions={"pagination": True, "paginationPageSize": 15},
                        style={"height": "360px"},
                        className="ag-theme-alpine-dark",
                    ),
                ],
                label="Coalesce Nodes",
            ),
        ]
    ),
    label="⚙️ dbt / Coalesce",
    tab_id="tab-pipes",
)

# ─────────────────────────────────────────────────────────────────────────────
# TAB 5 — DATABRICKS USAGE & COST
# ─────────────────────────────────────────────────────────────────────────────
tab_usage = dbc.Tab(
    [
        dbc.Row(
            [
                dbc.Col(
                    [
                        html.Label("Partner", className="filter-label"),
                        dcc.Dropdown(
                            id="usage-partner",
                            options=[{"label": p, "value": p} for p in ALL_PARTNERS],
                            value="All", clearable=False,
                        ),
                    ],
                    md=3, sm=6,
                ),
                dbc.Col(
                    [
                        html.Label("Product", className="filter-label"),
                        dcc.Dropdown(
                            id="usage-product",
                            options=[{"label": p, "value": p} for p in
                                     ["All"] + sorted(db_usage["product"].unique().tolist())],
                            value="All", clearable=False,
                        ),
                    ],
                    md=3, sm=6,
                ),
            ],
            className="mb-3 g-3",
        ),
        empty_grid("usage-grid", "320px"),
        make_graph("usage-fig1"),
        dbc.Row(
            [
                dbc.Col(make_graph("usage-fig2"), md=6),
                dbc.Col(make_graph("usage-fig3"), md=6),
            ],
            className="g-3",
        ),
    ],
    label="🔷 Usage & Cost",
    tab_id="tab-usage",
)

# ─────────────────────────────────────────────────────────────────────────────
# TAB 6 — PARTNER HEALTH
# ─────────────────────────────────────────────────────────────────────────────
tab_health = dbc.Tab(
    [
        dbc.Row(
            [
                dbc.Col(
                    [
                        html.Label("Churn Risk", className="filter-label"),
                        dcc.Dropdown(
                            id="churn-dd",
                            options=[{"label": s, "value": s} for s in ["All", "High", "Medium", "Low"]],
                            value="All", clearable=False,
                        ),
                    ],
                    md=3, sm=6,
                ),
                dbc.Col(
                    [
                        html.Label("Tier", className="filter-label"),
                        dcc.Dropdown(
                            id="htier-dd",
                            options=[{"label": t, "value": t} for t in ALL_TIERS],
                            value="All", clearable=False,
                        ),
                    ],
                    md=3, sm=6,
                ),
            ],
            className="mb-3 g-3",
        ),
        empty_grid("health-grid", "360px"),
        dbc.Row(
            [
                dbc.Col(make_graph("health-fig1"), md=6),
                dbc.Col(make_graph("health-fig2"), md=6),
            ],
            className="g-3 mt-2",
        ),
    ],
    label="🧠 Partner Health",
    tab_id="tab-health",
)

# ─────────────────────────────────────────────────────────────────────────────
# TAB 7 — AI QUERY HYBRID QUERY
# ─────────────────────────────────────────────────────────────────────────────
SCHEMA_PANEL = html.Details(
    [
        html.Summary("📋 Available tables & columns"),
        html.Div(
            [
                html.P([html.B("ms_partners", style={"color": "#E2E8F0"}),
                        " — partner_id, partner_name, mpn_id, tier, region, solution_area, status, country, employee_count, annual_revenue_usd"]),
                html.P([html.B("ms_deals", style={"color": "#E2E8F0"}),
                        " — deal_id, partner_id, partner_name, deal_name, stage, solution_area, deal_value_usd, co_sell, created_date, estimated_close_date, deal_owner, region"]),
                html.P([html.B("ms_certs", style={"color": "#E2E8F0"}),
                        " — cert_id, partner_id, partner_name, certification_name, issued_date, expiry_date, status, issuing_body, exam_id"]),
                html.P([html.B("sf_fact_deals", style={"color": "#E2E8F0"}),
                        " — deal_id, partner_id, partner_name, stage, solution_area, deal_value_usd, revenue_recognized, days_to_close, pipeline_weight, weighted_value"]),
                html.P([html.B("db_usage", style={"color": "#E2E8F0"}),
                        " — partner_id, partner_name, product, sku, month, dbu_consumed, cost_usd, overage_flag, cluster_hours"]),
                html.P([html.B("db_health", style={"color": "#E2E8F0"}),
                        " — partner_id, partner_name, tier, region, health_score, churn_risk, deal_propensity_score, cert_count, active_deals, recommendation"]),
                html.P([html.B("dbt_models", style={"color": "#E2E8F0"}),
                        " — model_name, schema, status, last_run_at, duration_seconds, rows_affected, tests_passed, tests_failed"]),
                html.P([html.B("coalesce_nodes", style={"color": "#E2E8F0"}),
                        " — node_name, node_type, database, schema, run_status, last_run_at, row_count, execution_time_sec, lineage_parents, lineage_children"]),
            ],
            style={"marginTop": "10px", "fontFamily": "JetBrains Mono, monospace",
                   "fontSize": "12px", "color": "#94A3B8", "lineHeight": "1.9"},
        ),
    ],
    className="schema-details",
)

tab_dbgpt = dbc.Tab(
    [
        # ── Header ────────────────────────────────────────────────
        html.Div(
            [
                html.H2("🤖 Linear RAG Query — Answer + Retrieval",
                        style={"color": "#E9D5FF", "fontSize": "19px", "fontWeight": 700, "margin": "0 0 6px"}),
                html.P("Ask natural language questions. Combines retrieved markdown context with a concise answer.",
                       style={"color": "#A78BFA", "fontSize": "13px", "margin": 0}),
            ],
            className="dbgpt-header",
        ),

        # ── Filters ───────────────────────────────────────────────
        dbc.Row(
            [
                dbc.Col(
                    [
                        html.Label("🌍 Region Filter", className="filter-label"),
                        dcc.Dropdown(
                            id="rag-region",
                            options=[{"label": r, "value": r} for r in ALL_REGIONS],
                            value="All", clearable=False,
                        ),
                    ],
                    md=3, sm=6,
                ),
                dbc.Col(
                    [
                        html.Label("🏅 Tier Filter", className="filter-label"),
                        dcc.Dropdown(
                            id="rag-tier",
                            options=[{"label": t, "value": t} for t in ALL_TIERS],
                            value="All", clearable=False,
                        ),
                    ],
                    md=3, sm=6,
                ),
                dbc.Col(
                    [
                        html.Label("📂 Data Source", className="filter-label"),
                        dcc.Dropdown(
                            id="rag-source",
                            options=[{"label": s, "value": s} for s in
                                     ["All", "microsoft", "databricks", "snowflake", "dbt", "coalesce"]],
                            value="All", clearable=False,
                        ),
                    ],
                    md=3, sm=6,
                ),
            ],
            className="mb-3 g-3",
        ),

        SCHEMA_PANEL,

        # ── Example question buttons ───────────────────────────────
        html.P("💡 Example questions",
               style={"color": "#94A3B8", "fontSize": "12px", "fontWeight": 600, "marginBottom": "8px"}),
        html.Div(
            [
                dbc.Button(
                    q, id={"type": "example-btn", "index": i},
                    size="sm", outline=True, color="secondary",
                    style={"margin": "3px", "fontSize": "11px",
                           "textAlign": "left", "whiteSpace": "normal", "maxWidth": "340px"},
                )
                for i, q in enumerate(EXAMPLE_QUESTIONS)
            ],
            className="mb-3",
        ),

        # ── Input row ──────────────────────────────────────────────
        dbc.Row(
            [
                dbc.Col(
                    dcc.Textarea(
                        id="dbgpt-input",
                        placeholder="e.g. Which Gold partners in EMEA have high churn risk?",
                        style={
                            "width": "100%", "height": "80px",
                            "background": "#1E293B", "color": "#E2E8F0",
                            "border": "1px solid #475569", "borderRadius": "8px",
                            "padding": "10px 14px", "resize": "vertical",
                            "fontFamily": "Inter, sans-serif", "fontSize": "13px",
                        },
                    ),
                    md=9,
                ),
                dbc.Col(
                    [
                        dbc.Button("▶ Run Query", id="dbgpt-run-btn",
                                   color="primary", className="w-100 mb-2", n_clicks=0),
                        dbc.Button("🗑 Clear", id="dbgpt-clear-btn",
                                   color="secondary", outline=True, className="w-100", n_clicks=0),
                    ],
                    md=3,
                    style={"display": "flex", "flexDirection": "column", "justifyContent": "center"},
                ),
            ],
            className="mb-3 g-2",
        ),

        html.Div(id="dbgpt-status", className="mb-2"),

        # ── SQL output ─────────────────────────────────────────────
        html.Label("LLM Answer / Summary", className="filter-label"),
        dcc.Textarea(
            id="dbgpt-sql",
            readOnly=True,
            style={
                "width": "100%", "height": "130px",
                "background": "#0D1117", "color": "#7EE787",
                "border": "1px solid #30363D", "borderRadius": "8px",
                "padding": "12px 14px", "resize": "vertical",
                "fontFamily": "JetBrains Mono, monospace", "fontSize": "12px",
            },
        ),

        html.Div(className="mt-3"),

        # ── Results grid ───────────────────────────────────────────
        empty_grid("dbgpt-grid", "340px"),

        # ── Auto chart ─────────────────────────────────────────────
        make_graph("dbgpt-chart"),

        # ── RAG context ────────────────────────────────────────────
        html.Label("📚 RAG Context / Trace", className="filter-label mt-3"),
        dcc.Textarea(
            id="dbgpt-rag-context",
            readOnly=True,
            value="",
            style={
                "width": "100%", "height": "110px",
                "background": "#1E293B", "color": "#64748B",
                "border": "1px solid #334155", "borderRadius": "8px",
                "padding": "10px 14px", "resize": "vertical",
                "fontFamily": "JetBrains Mono, monospace", "fontSize": "11px",
            },
        ),

        # ── Conversation history store ─────────────────────────────
        dcc.Store(id="dbgpt-history", data=[]),
    ],
    label="🤖 AI Query",
    tab_id="tab-dbgpt",
)

# ── Full app layout ───────────────────────────────────────────────────────────
app.layout = dbc.Container(
    [
        HEADER,
        GLOBAL_FILTERS,
        dbc.Tabs(
            [tab_overview, tab_ms, tab_sf, tab_pipes, tab_usage, tab_health, tab_dbgpt],
            id="main-tabs",
            active_tab="tab-overview",
        ),
        html.Hr(style={"margin": "24px 0 12px"}),
        html.P(
            [
                "Partner Command Center — Synthetic Demo · ",
                html.Span("Microsoft",  style={"color": "#00B4D8"}), " · ",
                html.Span("Snowflake",  style={"color": "#29B5E8"}), " · ",
                html.Span("dbt",        style={"color": "#FF694B"}), " · ",
                html.Span("Databricks", style={"color": "#E36B20"}), " · ",
                html.Span("Coalesce",   style={"color": "#5B6FED"}), " · ",
                html.Span("AI Query",    style={"color": "#A78BFA"}),
            ],
            style={"textAlign": "center", "color": "#475569", "fontSize": "12px", "paddingBottom": "16px"},
        ),
    ],
    fluid=True,
    style={"background": "#0F172A", "minHeight": "100vh", "padding": "16px 28px"},
)


# ═════════════════════════════════════════════════════════════════════════════
# CALLBACKS
# ═════════════════════════════════════════════════════════════════════════════

# ── Tab 1 — Overview ──────────────────────────────────────────────────────────
@callback(
    Output("kpi-cards",       "children"),
    Output("fig-tier",        "figure"),
    Output("fig-reg",         "figure"),
    Output("fig-funnel",      "figure"),
    Output("fig-health-dist", "figure"),
    Input("g-region", "value"),
    Input("g-tier",   "value"),
)
def update_overview(region, tier):
    kpi  = get_kpi_data(region, tier)
    figs = build_overview_figs(region, tier)
    return kpi_row(kpi), *figs


# ── Tab 2 — Partners ──────────────────────────────────────────────────────────
@callback(
    Output("partners-grid", "columnDefs"),
    Output("partners-grid", "rowData"),
    Input("g-region",  "value"),
    Input("g-tier",    "value"),
    Input("status-dd", "value"),
)
def update_partners(region, tier, status):
    df = build_partners(region, tier, status)
    return make_col_defs(df), df.to_dict("records")


# ── Tab 2 — Deals ─────────────────────────────────────────────────────────────
@callback(
    Output("deals-grid", "columnDefs"),
    Output("deals-grid", "rowData"),
    Output("deals-fig",  "figure"),
    Input("g-region",  "value"),
    Input("g-tier",    "value"),
    Input("stage-dd",  "value"),
)
def update_deals(region, tier, stage):
    df, fig = build_deals(region, tier, stage)
    return make_col_defs(df), df.to_dict("records"), fig


# ── Tab 2 — Certifications ────────────────────────────────────────────────────
@callback(
    Output("certs-grid", "columnDefs"),
    Output("certs-grid", "rowData"),
    Output("certs-fig",  "figure"),
    Input("g-region", "value"),
    Input("g-tier",   "value"),
    Input("cert-dd",  "value"),
)
def update_certs(region, tier, cert_status):
    df, fig = build_certs(region, tier, cert_status)
    return make_col_defs(df), df.to_dict("records"), fig


# ── Tab 3 — Snowflake ─────────────────────────────────────────────────────────
@callback(
    Output("sf-grid", "columnDefs"),
    Output("sf-grid", "rowData"),
    Output("sf-fig1", "figure"),
    Output("sf-fig2", "figure"),
    Input("table-dd", "value"),
)
def update_snowflake(table_choice):
    df, fig1, fig2 = build_snowflake(table_choice)
    return make_col_defs(df), df.to_dict("records"), fig1, fig2


# ── Tab 5 — Databricks Usage ──────────────────────────────────────────────────
@callback(
    Output("usage-grid", "columnDefs"),
    Output("usage-grid", "rowData"),
    Output("usage-fig1", "figure"),
    Output("usage-fig2", "figure"),
    Output("usage-fig3", "figure"),
    Input("usage-partner",  "value"),
    Input("usage-product",  "value"),
)
def update_usage(partner, product):
    df, f1, f2, f3 = build_usage(partner, product)
    return make_col_defs(df), df.to_dict("records"), f1, f2, f3


# ── Tab 6 — Partner Health ────────────────────────────────────────────────────
@callback(
    Output("health-grid", "columnDefs"),
    Output("health-grid", "rowData"),
    Output("health-fig1", "figure"),
    Output("health-fig2", "figure"),
    Input("churn-dd", "value"),
    Input("htier-dd", "value"),
)
def update_health(churn, tier):
    df, f1, f2 = build_health(churn, tier)
    return make_col_defs(df), df.to_dict("records"), f1, f2


# ── Tab 7 — Fill input from example buttons ───────────────────────────────────
@callback(
    Output("dbgpt-input", "value"),
    Input({"type": "example-btn", "index": ALL}, "n_clicks"),
    prevent_initial_call=True,
)
def fill_example(_):
    if not ctx.triggered_id:
        return no_update
    idx = ctx.triggered_id["index"]
    return EXAMPLE_QUESTIONS[idx]


# ── Tab 7 — Run AI query ──────────────────────────────────────────────────────
@callback(
    Output("dbgpt-history",     "data"),
    Output("dbgpt-sql",         "value"),
    Output("dbgpt-grid",        "columnDefs"),
    Output("dbgpt-grid",        "rowData"),
    Output("dbgpt-chart",       "figure"),
    Output("dbgpt-status",      "children"),
    Output("dbgpt-rag-context", "value"),
    Input("dbgpt-run-btn",  "n_clicks"),
    State("dbgpt-input",    "value"),
    State("dbgpt-history",  "data"),
    State("rag-region",     "value"),
    State("rag-tier",       "value"),
    State("rag-source",     "value"),
    prevent_initial_call=True,
    running=[(Output("dbgpt-status", "children"), html.Div("LLM is thinking...", className="dbgpt-status-pending"), html.Div(""))],
)
def run_dbgpt(n_clicks, question, history, region, tier, source):
    _empty_fig = go.Figure(layout=dict(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)"))

    if not question or not question.strip():
        return history, "", [], [], _empty_fig, "", ""

    try:
        result = tablerag_ask(question, history or [], region=region, tier=tier, source=source)
    except Exception:
        _log_unexpected_error(question, region, tier, source)
        raise
    provider = result.get("provider") or "unknown"
    providers_used = result.get("providers_used") or []
    provider_label = " -> ".join(providers_used) if providers_used else provider

    if result["error"]:
        _log_tablerag_error(question, result, region, tier, source)
        status = html.Div(
            [
                f"⚠️ {result['error']} ",
                html.Span(f"(provider: {provider_label})"),
            ],
            className="dbgpt-status-err",
        )
        return history, "", [], [], _empty_fig, status, ""

    new_history = (history or []) + [
        {"role": "user",      "content": question},
        {"role": "assistant", "content": result.get("answer", "")},
    ]

    df        = result["dataframe"]
    chart     = render_chart(df, result["chart_spec"])
    col_defs  = make_col_defs(df) if not df.empty else []
    row_data  = df.to_dict("records") if not df.empty else []
    n_steps   = len(result.get("subqueries", []))
    n_rows    = len(df)

    answer_preview = result.get("answer", "")
    if len(answer_preview) > 220:
        answer_preview = answer_preview[:220] + "…"

    status = html.Div(
        [
            f"✅ Retrieved {n_rows} passages across {n_steps} LinearRAG step{'s' if n_steps != 1 else ''}. ",
            html.Span(f"Provider: {provider_label}. "),
            html.Strong(answer_preview),
        ],
        className="dbgpt-status-ok",
    )

    return new_history, result["sql"], col_defs, row_data, chart, status, result.get("trace", "")


# ── Tab 7 — Clear ─────────────────────────────────────────────────────────────
@callback(
    Output("dbgpt-history",     "data",    allow_duplicate=True),
    Output("dbgpt-sql",         "value",   allow_duplicate=True),
    Output("dbgpt-grid",        "columnDefs", allow_duplicate=True),
    Output("dbgpt-grid",        "rowData",    allow_duplicate=True),
    Output("dbgpt-chart",       "figure",  allow_duplicate=True),
    Output("dbgpt-status",      "children",allow_duplicate=True),
    Output("dbgpt-rag-context", "value",   allow_duplicate=True),
    Input("dbgpt-clear-btn", "n_clicks"),
    prevent_initial_call=True,
)
def clear_dbgpt(_):
    _empty_fig = go.Figure(layout=dict(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)"))
    return [], "", [], [], _empty_fig, "", ""


# ═════════════════════════════════════════════════════════════════════════════
# ENTRY POINT  —  pyngrok tunnel for shareable public link
# ═════════════════════════════════════════════════════════════════════════════
if __name__ == "__main__":
    PORT = 8050

    sep = "=" * 62
    print(f"\n{sep}")
    print("  Partner Management Command Center")
    print(sep)

    try:
        import os
        from pyngrok import ngrok
        
        # Force-kill any orphaned ngrok.exe daemon on Windows to ensure fresh tunnel
        os.system("taskkill /f /im ngrok.exe >nul 2>&1")
        ngrok.kill()
        
        # pooling_enabled=True load-balances if the domain is already online elsewhere
        tunnel = ngrok.connect(PORT, pooling_enabled=True)
        public_url = tunnel.public_url
        print(f"  [SHARE] Shareable link:  {public_url}")
    except ImportError:
        public_url = None
        print("  [WARN]  pyngrok not installed - no public link.")
        print("          Run:  pip install pyngrok")
    except Exception as exc:
        public_url = None
        print(f"  [WARN]  ngrok error: {exc}")

    print(f"  [LOCAL] Local link:      http://localhost:{PORT}")
    print(f"{sep}\n")

    app.run(host="0.0.0.0", port=PORT, debug=True)
