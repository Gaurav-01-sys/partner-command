# """
# Partner Management Command Center — Dash by Plotly
# Replaces the Gradio frontend with a fast, responsive Dash SPA.

# Shareable public link: powered by pyngrok (same mechanism as Gradio share=True).
# Run:  python dash_app.py
# Then open the printed URL from any browser / share it with teammates.
# """

# import sys, os, json as _json, urllib.parse
# import traceback
# sys.path.insert(0, os.path.dirname(__file__))

# from utils.runtime_logging import setup_runtime_logging

# LOG_FILES = setup_runtime_logging("dash_app")

# import dash
# from dash import dcc, html, Input, Output, State, callback, no_update, ctx, ALL
# import dash_bootstrap_components as dbc
# import dash_ag_grid as dag
# import plotly.graph_objects as go

# from utils.euler_oauth import build_auth_url, exchange_code, is_connected, get_token_set

# from data_engine import (
#     # Synthetic data imports (commented out — Claude Partner Network mode)
#     # ALL_PARTNERS, ALL_REGIONS, ALL_TIERS, STAGE_ORDER,
#     # db_usage,
#     # get_kpi_data, build_overview_figs,
#     # build_partners, build_deals, build_certs,
#     # build_snowflake, build_pipelines,
#     # build_usage, build_health,
#     render_chart, tablerag_ask,
#     EXAMPLE_QUESTIONS,
#     # ALL_REGIONS, ALL_TIERS,  # no longer needed — synthetic filters removed
# )

# # ── App init ──────────────────────────────────────────────────────────────────
# app = dash.Dash(
#     __name__,
#     external_stylesheets=[
#         dbc.themes.SLATE,
#         "https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800"
#         "&family=JetBrains+Mono:wght@400;500&display=swap",
#     ],
#     suppress_callback_exceptions=True,
#     title="Partner Network — Claude AI",
#     meta_tags=[
#         {"name": "viewport", "content": "width=device-width, initial-scale=1"},
#         {"name": "description", "content": "Partner Network — Live partner intelligence powered by Claude AI and EULER"},
#     ],
# )
# server = app.server  # Expose Flask server for WSGI deployment


# def _log_tablerag_error(question, result, region, tier, source):
#     provider = result.get("provider") or "unknown"
#     providers_used = result.get("providers_used") or []
#     provider_label = " -> ".join(providers_used) if providers_used else provider
#     print(
#         (
#             "[LinearRAG][ERROR] "
#             f"provider={provider_label} region={region} tier={tier} source={source} "
#             f"question={question!r} error={result.get('error', '')}"
#         ),
#         file=sys.stderr,
#         flush=True,
#     )


# def _log_unexpected_error(question, region, tier, source):
#     print(
#         (
#             "[LinearRAG][UNEXPECTED] "
#             f"region={region} tier={tier} source={source} question={question!r}"
#         ),
#         file=sys.stderr,
#         flush=True,
#     )
#     traceback.print_exc()


# # ── Utility helpers ───────────────────────────────────────────────────────────
# def make_col_defs(df):
#     """Generate AG Grid columnDefs from a DataFrame."""
#     return [
#         {
#             "field": col,
#             "headerName": col.replace("_", " ").title(),
#             "filter": True,
#             "sortable": True,
#             "resizable": True,
#             "minWidth": 100,
#         }
#         for col in df.columns
#     ]


# def empty_grid(grid_id, height="400px"):
#     return dag.AgGrid(
#         id=grid_id,
#         columnDefs=[],
#         rowData=[],
#         defaultColDef={"resizable": True, "sortable": True, "filter": True, "minWidth": 100},
#         dashGridOptions={"pagination": True, "paginationPageSize": 15, "animateRows": True},
#         style={"height": height, "width": "100%"},
#         className="ag-theme-alpine-dark",
#     )


# def make_graph(graph_id):
#     return dcc.Graph(
#         id=graph_id,
#         figure=go.Figure(layout=dict(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)")),
#         config={"displayModeBar": False, "responsive": True},
#         style={"minHeight": "320px"},
#     )


# def kpi_row(data: dict):
#     """Build an 8-card KPI row from a data dict returned by get_kpi_data()."""
#     cards_spec = [
#         ("🤝 Total Partners",   str(data["total_partners"]),                         "#38BDF8"),
#         ("✅ Active",            str(data["active_partners"]),                         "#10B981"),
#         ("💰 Pipeline Value",   f"${data['total_pipeline']:,.0f}",                    "#A78BFA"),
#         ("🏆 Closed-Won Rev",  f"${data['closed_won_rev']:,.0f}",                    "#F59E0B"),
#         ("❤️ Avg Health",       f"{data['avg_health']:.1f}/100",                      "#34D399"),
#         ("📜 Certs Expiring",   str(data["certs_expiring"]),                          "#FBBF24"),
#         ("⚠️ High Churn Risk",  str(data["high_churn"]),                              "#EF4444"),
#         ("📦 dbt Models",       str(data["dbt_models_count"]),                        "#818CF8"),
#     ]
#     cols = []
#     for label, value, color in cards_spec:
#         cols.append(
#             dbc.Col(
#                 html.Div(
#                     [
#                         html.P(label, className="kpi-label"),
#                         html.H3(
#                             value,
#                             style={
#                                 "color": color,
#                                 "margin": "0",
#                                 "fontSize": "22px",
#                                 "fontWeight": "800",
#                                 "letterSpacing": "-0.02em",
#                             },
#                         ),
#                     ],
#                     className="kpi-card",
#                     style={"borderLeft": f"4px solid {color}"},
#                 ),
#                 xs=6, sm=4, md=3,
#             )
#         )
#     return dbc.Row(cols, className="g-3 mb-3")


# # ── Synthetic data pre-load (commented out — Claude Partner Network mode) ────
# # _dbt_df, _coal_df, _dbt_fig, _coal_fig = build_pipelines()

# # ── Layout components ─────────────────────────────────────────────────────────

# HEADER = html.Div(
#     html.Div(
#         [
#             html.Span("🧭", style={"fontSize": "40px", "lineHeight": "1"}),
#             html.Div(
#                 [
#                     html.H1(
#                         "Partner Network — Claude AI",
#                         style={
#                             "margin": "0",
#                             "fontSize": "26px",
#                             "fontWeight": "800",
#                             "color": "#F8FAFC",
#                             "letterSpacing": "-0.02em",
#                         },
#                     ),
#                     html.P(
#                         [
#                             "Live partner intelligence powered by ",
#                             html.Span("Claude",               style={"color": "#A78BFA", "fontWeight": 700}), " · ",
#                             html.Span("EULER Partner Network", style={"color": "#2563EB", "fontWeight": 700}), " · ",
#                             html.Span("MCP Live Tools",        style={"color": "#38BDF8", "fontWeight": 700}),
#                         ],
#                         style={"margin": "4px 0 0", "color": "#94A3B8", "fontSize": "13px"},
#                     ),
#                 ]
#             ),
#             dbc.Button("🔌 Connect to EULER", id="euler-connect-btn", color="primary", size="sm", className="ms-auto", style={"fontWeight": "600"}),
#         ],
#         style={"display": "flex", "alignItems": "center", "gap": "16px"},
#     ),
#     className="header-banner",
# )

# # GLOBAL_FILTERS — commented out (synthetic data removed)
# # GLOBAL_FILTERS = dbc.Row(
# #     [
# #         dbc.Col(
# #             [
# #                 html.Label("🌍 Region", className="filter-label"),
# #                 dcc.Dropdown(id="g-region", options=[], value="All", clearable=False),
# #             ],
# #             md=2, sm=6, xs=12,
# #         ),
# #         dbc.Col(
# #             [
# #                 html.Label("🏅 Tier", className="filter-label"),
# #                 dcc.Dropdown(id="g-tier", options=[], value="All", clearable=False),
# #             ],
# #             md=2, sm=6, xs=12,
# #         ),
# #     ],
# #     className="mb-4 mt-3 g-3",
# # )

# # ── Tabs 1–6 (Synthetic data) — commented out ─────────────────────────────
# # tab_overview = dbc.Tab([...], label="🏠 Overview",        tab_id="tab-overview")
# # tab_ms       = dbc.Tab([...], label="🪟 Partners & Deals", tab_id="tab-ms")
# # tab_sf       = dbc.Tab([...], label="❄️ Snowflake",        tab_id="tab-sf")
# # tab_pipes    = dbc.Tab([...], label="⚙️ dbt / Coalesce",   tab_id="tab-pipes")
# # tab_usage    = dbc.Tab([...], label="🔷 Usage & Cost",     tab_id="tab-usage")
# # tab_health   = dbc.Tab([...], label="🧠 Partner Health",   tab_id="tab-health")

# # ─────────────────────────────────────────────────────────────────────────────
# # TAB 7 — AI QUERY HYBRID QUERY
# # ─────────────────────────────────────────────────────────────────────────────
# SCHEMA_PANEL = html.Details(
#     [
#         html.Summary("📋 Available EULER MCP Tools"),
#         html.Div(
#             [
#                 html.P([html.B("partners", style={"color": "#E2E8F0"}),
#                         " — List and search partners in your EULER account"]),
#                 html.P([html.B("company_deals", style={"color": "#E2E8F0"}),
#                         " — View and filter company deals"]),
#                 html.P([html.B("partner_directory_search", style={"color": "#E2E8F0"}),
#                         " — Search the partner directory"]),
#                 html.P([html.B("partner_artifacts", style={"color": "#E2E8F0"}),
#                         " — Browse partner artifacts and documents"]),
#                 html.P([html.B("referrals", style={"color": "#E2E8F0"}),
#                         " — View and manage referrals"]),
#             ],
#             style={"marginTop": "10px", "fontFamily": "JetBrains Mono, monospace",
#                    "fontSize": "12px", "color": "#94A3B8", "lineHeight": "1.9"},
#         ),
#     ],
#     className="schema-details",
# )

# tab_dbgpt = dbc.Tab(
#     [
#         # ── Header ────────────────────────────────────────────────
#         html.Div(
#             [
#                 html.H2("🤖 AI Query — EULER MCP Chat",
#                         style={"color": "#E9D5FF", "fontSize": "19px", "fontWeight": 700, "margin": "0 0 6px"}),
#                 html.P("Ask natural language questions. Claude uses live EULER MCP tools to answer with current data.",
#                        style={"color": "#A78BFA", "fontSize": "13px", "margin": 0}),
#             ],
#             className="dbgpt-header mb-3",
#         ),

#         # ── Hidden filter stores (preserve callback compatibility) ──
#         dcc.Store(id="rag-region", data="All"),
#         dcc.Store(id="rag-tier", data="All"),
#         dcc.Store(id="rag-source", data="All"),

#         dbc.Row([
#             # ── LEFT COLUMN: Chat Interface ─────────────────────────────
#             dbc.Col([
#                 html.Div(
#                     id="chat-history-container",
#                     style={
#                         "height": "500px", "overflowY": "auto", "padding": "12px",
#                         "background": "#1E293B", "borderRadius": "8px", "border": "1px solid #334155",
#                         "marginBottom": "12px", "display": "flex", "flexDirection": "column", "gap": "12px"
#                     }
#                 ),
#                 html.P("💡 Example questions", style={"color": "#94A3B8", "fontSize": "12px", "fontWeight": 600, "margin": "0 0 8px"}),
#                 html.Div([
#                     dbc.Button(q, id={"type": "example-btn", "index": i}, size="sm", outline=True, color="secondary",
#                                style={"margin": "2px", "fontSize": "11px", "textAlign": "left", "whiteSpace": "normal"})
#                     for i, q in enumerate(EXAMPLE_QUESTIONS[:4])
#                 ], className="mb-3"),
                
#                 dbc.Row([
#                     dbc.Col(
#                         dcc.Textarea(
#                             id="dbgpt-input", placeholder="e.g. Which Gold partners in EMEA have high churn risk?",
#                             style={"width": "100%", "height": "80px", "background": "#0F172A", "color": "#E2E8F0",
#                                    "border": "1px solid #475569", "borderRadius": "8px", "padding": "10px", "resize": "none",
#                                    "fontFamily": "Inter, sans-serif", "fontSize": "13px"}
#                         ), md=9, style={"paddingRight": "4px"}
#                     ),
#                     dbc.Col([
#                         dbc.Button("▶ Send", id="dbgpt-run-btn", color="primary", className="w-100 mb-1", n_clicks=0),
#                         dbc.Button("🗑 Clear", id="dbgpt-clear-btn", color="secondary", outline=True, className="w-100", n_clicks=0),
#                     ], md=3, style={"paddingLeft": "4px", "display": "flex", "flexDirection": "column", "justifyContent": "center"}),
#                 ], className="g-0"),
#                 html.Div(id="dbgpt-status", className="mt-2"),
#                 dcc.Store(id="dbgpt-history", data=[]),
#             ], md=4),

#             # ── RIGHT COLUMN: Dynamic Dashboard ─────────────────────────
#             dbc.Col([
#                 SCHEMA_PANEL,
#                 html.Div(id="dynamic-charts-container", className="mt-3", style={"display": "flex", "flexWrap": "wrap", "gap": "16px"}),
#                 html.Div(id="dbgpt-sql", style={"display": "none"}), # hidden
#                 html.Div(make_graph("dbgpt-chart"), style={"display": "none"}), # hidden to avoid callback error, will dynamically generate
#                 html.Div(className="mt-3"),
#                 empty_grid("dbgpt-grid", "300px"),
#                 html.Label("📚 RAG Context / Trace", className="filter-label mt-3"),
#                 dcc.Textarea(
#                     id="dbgpt-rag-context", readOnly=True, value="",
#                     style={"width": "100%", "height": "110px", "background": "#1E293B", "color": "#64748B",
#                            "border": "1px solid #334155", "borderRadius": "8px", "padding": "10px",
#                            "fontFamily": "JetBrains Mono, monospace", "fontSize": "11px", "resize": "vertical"}
#                 ),
#             ], md=8)
#         ]),
#     ],
#     label="🤖 AI Query",
#     tab_id="tab-dbgpt",
# )

# # ── Full app layout ───────────────────────────────────────────────────────────
# app.layout = dbc.Container(
#     [
#         dcc.Location(id="url", refresh=False),
#         dcc.Location(id="oauth-redirect", refresh=True),
#         HEADER,
#         dbc.Tabs(
#             [tab_dbgpt],
#             id="main-tabs",
#             active_tab="tab-dbgpt",
#         ),
#         html.Hr(style={"margin": "24px 0 12px"}),
#         html.P(
#             [
#                 "Partner Network — Claude AI · ",
#                 html.Span("Claude Sonnet",          style={"color": "#A78BFA"}), " · ",
#                 html.Span("EULER Live Partner Data", style={"color": "#2563EB"}), " · ",
#                 html.Span("MCP Tools",               style={"color": "#38BDF8"}),
#             ],
#             style={"textAlign": "center", "color": "#475569", "fontSize": "12px", "paddingBottom": "16px"},
#         ),
#     ],
#     fluid=True,
#     style={"background": "#0F172A", "minHeight": "100vh", "padding": "16px 28px"},
# )


# # ═════════════════════════════════════════════════════════════════════════════
# # CALLBACKS
# # ═════════════════════════════════════════════════════════════════════════════

# # ── Callbacks for Tabs 1–6 (Synthetic data) — commented out ─────────────────
# # @callback(Output("kpi-cards", ...), ...) def update_overview(...): ...
# # @callback(Output("partners-grid", ...), ...) def update_partners(...): ...
# # @callback(Output("deals-grid", ...), ...) def update_deals(...): ...
# # @callback(Output("certs-grid", ...), ...) def update_certs(...): ...
# # @callback(Output("sf-grid", ...), ...) def update_snowflake(...): ...
# # @callback(Output("usage-grid", ...), ...) def update_usage(...): ...
# # @callback(Output("health-grid", ...), ...) def update_health(...): ...


# # ── Tab 7 — Fill input from example buttons ───────────────────────────────────
# @callback(
#     Output("dbgpt-input", "value"),
#     Input({"type": "example-btn", "index": ALL}, "n_clicks"),
#     prevent_initial_call=True,
# )
# def fill_example(_):
#     if not ctx.triggered_id:
#         return no_update
#     idx = ctx.triggered_id["index"]
#     return EXAMPLE_QUESTIONS[idx]


# def render_chat_bubbles(history):
#     bubbles = []
#     for msg in (history or []):
#         is_user = msg["role"] == "user"
#         bubbles.append(html.Div(
#             msg["content"],
#             style={
#                 "padding": "10px 14px", "borderRadius": "8px", "maxWidth": "85%",
#                 "alignSelf": "flex-end" if is_user else "flex-start",
#                 "background": "#38BDF8" if is_user else "#334155",
#                 "color": "#0F172A" if is_user else "#E2E8F0",
#                 "fontSize": "13px", "whiteSpace": "pre-wrap",
#             }
#         ))
#     return bubbles

# # ── Tab 7 — Run AI query ──────────────────────────────────────────────────────
# @callback(
#     Output("dbgpt-history",     "data"),
#     Output("dbgpt-sql",         "children"),
#     Output("dbgpt-grid",        "columnDefs"),
#     Output("dbgpt-grid",        "rowData"),
#     Output("dbgpt-chart",       "figure"),
#     Output("dbgpt-status",      "children"),
#     Output("dbgpt-rag-context", "value"),
#     Output("chat-history-container", "children"),
#     Output("dynamic-charts-container", "children"),
#     Input("dbgpt-run-btn",  "n_clicks"),
#     State("dbgpt-input",    "value"),
#     State("dbgpt-history",  "data"),
#     State("rag-region",     "data"),
#     State("rag-tier",       "data"),
#     State("rag-source",     "data"),
#     prevent_initial_call=True,
#     running=[(Output("dbgpt-status", "children"), html.Div("LLM is thinking...", className="dbgpt-status-pending"), html.Div(""))],
# )
# def run_dbgpt(n_clicks, question, history, region, tier, source):
#     _empty_fig = go.Figure(layout=dict(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)"))

#     if not question or not question.strip():
#         return history, "", [], [], _empty_fig, "", "", [], []

#     try:
#         result = tablerag_ask(question, history or [], region=region, tier=tier, source=source, model_provider="NIM")
#     except Exception:
#         _log_unexpected_error(question, region, tier, source)
#         raise
#     provider = result.get("provider") or "unknown"
#     providers_used = result.get("providers_used") or []
#     provider_label = " -> ".join(providers_used) if providers_used else provider

#     if result["error"]:
#         _log_tablerag_error(question, result, region, tier, source)
#         status = html.Div(
#             [
#                 f"⚠️ {result['error']} ",
#                 html.Span(f"(provider: {provider_label})"),
#             ],
#             className="dbgpt-status-err",
#         )
#         return history, "", [], [], _empty_fig, status, "", render_chat_bubbles(history), []

#     new_history = (history or []) + [
#         {"role": "user",      "content": question},
#         {"role": "assistant", "content": result.get("answer", "")},
#     ]

#     df        = result["dataframe"]
    
#     chart_specs = result.get("chart_specs", [])
#     dynamic_charts = []
#     for i, spec in enumerate(chart_specs):
#         fig = render_chart(df, spec)
#         if fig:
#             dynamic_charts.append(html.Div(
#                 dcc.Graph(figure=fig, config={"displayModeBar": False}),
#                 style={"flex": "1 1 300px", "minWidth": "300px", "background": "#1E293B", "borderRadius": "8px", "padding": "8px", "border": "1px solid #334155"}
#             ))
            
#     chart = _empty_fig # keep the dummy one empty
    
#     col_defs  = make_col_defs(df) if not df.empty else []
#     row_data  = df.to_dict("records") if not df.empty else []
#     n_steps   = len(result.get("subqueries", []))
#     n_rows    = len(df)

#     answer_preview = result.get("answer", "")
#     if len(answer_preview) > 220:
#         answer_preview = answer_preview[:220] + "…"

#     status = html.Div(
#         [
#             f"✅ Retrieved {n_rows} passages across {n_steps} LinearRAG step{'s' if n_steps != 1 else ''}. ",
#             html.Span(f"Provider: {provider_label}. "),
#             html.Strong(answer_preview),
#         ],
#         className="dbgpt-status-ok",
#     )

#     return new_history, result["sql"], col_defs, row_data, chart, status, result.get("trace", ""), render_chat_bubbles(new_history), dynamic_charts


# # ── Tab 7 — Clear ─────────────────────────────────────────────────────────────
# @callback(
#     Output("dbgpt-history",     "data",    allow_duplicate=True),
#     Output("dbgpt-sql",         "children",   allow_duplicate=True),
#     Output("dbgpt-grid",        "columnDefs", allow_duplicate=True),
#     Output("dbgpt-grid",        "rowData",    allow_duplicate=True),
#     Output("dbgpt-chart",       "figure",  allow_duplicate=True),
#     Output("dbgpt-status",      "children",allow_duplicate=True),
#     Output("dbgpt-rag-context", "value",   allow_duplicate=True),
#     Output("chat-history-container", "children", allow_duplicate=True),
#     Output("dynamic-charts-container", "children", allow_duplicate=True),
#     Output("dbgpt-input",       "value",   allow_duplicate=True),
#     Input("dbgpt-clear-btn", "n_clicks"),
#     prevent_initial_call=True,
# )
# def clear_dbgpt(_):
#     _empty_fig = go.Figure(layout=dict(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)"))
#     return [], "", [], [], _empty_fig, "", "", [], [], ""


# # ── EULER OAuth Callbacks ─────────────────────────────────────────────────────
# @callback(
#     Output("oauth-redirect", "href"),
#     Input("euler-connect-btn", "n_clicks"),
#     prevent_initial_call=True
# )
# def euler_connect_click(n_clicks):
#     if n_clicks:
#         import flask
#         host = flask.request.host_url.strip('/')
#         redirect_uri = f"{host}/euler-callback"
#         auth_url = build_auth_url(redirect_uri)
#         return auth_url
#     return no_update

# @callback(
#     Output("euler-connect-btn", "children"),
#     Output("euler-connect-btn", "color"),
#     Output("url", "hash"),
#     Input("url", "hash"),
#     prevent_initial_call=False
# )
# def handle_hash(hash_val):
#     if hash_val and 'euler_code=' in hash_val:
#         params = dict(urllib.parse.parse_qsl(hash_val.lstrip('#')))
#         if 'euler_code' in params:
#             try:
#                 exchange_code(params['euler_code'], params.get('euler_state'))
#                 return "✅ EULER Connected", "success", ""
#             except Exception as e:
#                 print(f"OAuth error: {e}")
#                 return "❌ Connection Failed", "danger", ""
                
#     connected = is_connected()
#     text = "✅ EULER Connected" if connected else "🔌 Connect to EULER"
#     color = "success" if connected else "primary"
#     return text, color, no_update


# # ── Flask OAuth Callback Route ─────────────────────────────────────────────────
# from flask import request
# @app.server.route("/euler-callback")
# def euler_callback():
#     code = request.args.get("code", "")
#     state = request.args.get("state", "")
#     error = request.args.get("error", "")

#     if error:
#         return f"<html><body><h2>OAuth Error</h2><p>{error}</p><p><a href='/'>Return</a></p></body></html>", 400
#     if not code:
#         return "<html><body><h2>No code received</h2><p><a href='/'>Return</a></p></body></html>", 400

#     safe_code  = code.replace("'", "").replace('"', "")
#     safe_state = state.replace("'", "").replace('"', "")
#     return f"<html><head><meta http-equiv='refresh' content=\"0;url=/#euler_code={safe_code}&euler_state={safe_state}\"></head><body>Redirecting to app...</body></html>"


# # ═════════════════════════════════════════════════════════════════════════════
# # ENTRY POINT  —  pyngrok tunnel for shareable public link
# # ═════════════════════════════════════════════════════════════════════════════
# if __name__ == "__main__":
#     PORT = 8050

#     sep = "=" * 62
#     print(f"\n{sep}")
#     print("  Partner Network — Claude AI")
#     print(sep)

#     try:
#         import os
#         from pyngrok import ngrok
        
#         # Force-kill any orphaned ngrok.exe daemon on Windows to ensure fresh tunnel
#         os.system("taskkill /f /im ngrok.exe >nul 2>&1")
#         ngrok.kill()
        
#         # pooling_enabled=True load-balances if the domain is already online elsewhere
#         tunnel = ngrok.connect(PORT, pooling_enabled=True)
#         public_url = tunnel.public_url
#         print(f"  [SHARE] Shareable link:  {public_url}")
#     except ImportError:
#         public_url = None
#         print("  [WARN]  pyngrok not installed - no public link.")
#         print("          Run:  pip install pyngrok")
#     except Exception as exc:
#         public_url = None
#         print(f"  [WARN]  ngrok error: {exc}")

#     print(f"  [LOCAL] Local link:      http://localhost:{PORT}")
#     print(f"{sep}\n")

#     app.run(host="0.0.0.0", port=PORT, debug=True)


"""
Partner Management Command Center — Dash by Plotly
Replaces the Gradio frontend with a fast, responsive Dash SPA.

Shareable public link: powered by pyngrok (same mechanism as Gradio share=True).
Run:  python dash_app.py
Then open the printed URL from any browser / share it with teammates.
"""

import sys, os, json as _json, urllib.parse
import traceback
sys.path.insert(0, os.path.dirname(__file__))

from utils.runtime_logging import setup_runtime_logging

LOG_FILES = setup_runtime_logging("dash_app")

import dash
from dash import dcc, html, Input, Output, State, callback, no_update, ctx, ALL
import dash_bootstrap_components as dbc
import dash_ag_grid as dag
import plotly.graph_objects as go
from ui.ai_query_corporate import build_ai_query_tab, status_chip

from utils.euler_oauth import build_auth_url, exchange_code, is_connected, get_token_set, clear_token_set

from data_engine import (
    # Synthetic data imports (commented out — Claude Partner Network mode)
    # ALL_PARTNERS, ALL_REGIONS, ALL_TIERS, STAGE_ORDER,
    # db_usage,
    # get_kpi_data, build_overview_figs,
    # build_partners, build_deals, build_certs,
    # build_snowflake, build_pipelines,
    # build_usage, build_health,
    render_chart, tablerag_ask,
    EXAMPLE_QUESTIONS,
    # ALL_REGIONS, ALL_TIERS,  # no longer needed — synthetic filters removed
)

dbc.Tab(
    build_ai_query_tab(),
    label="AI Query",
    tab_id="tab-ai-query",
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
    title="Partner Network — Claude AI",
    meta_tags=[
        {"name": "viewport", "content": "width=device-width, initial-scale=1"},
        {"name": "description", "content": "Partner Network — Live partner intelligence powered by Claude AI and EULER"},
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


# ── Synthetic data pre-load (commented out — Claude Partner Network mode) ────
# _dbt_df, _coal_df, _dbt_fig, _coal_fig = build_pipelines()

# ── Layout components ─────────────────────────────────────────────────────────

HEADER = html.Div(
    html.Div(
        [
            html.Span("🧭", style={"fontSize": "40px", "lineHeight": "1"}),
            html.Div(
                [
                    html.H1(
                        "Partner Network — Claude AI",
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
                            "Live partner intelligence powered by ",
                            html.Span("Claude",               style={"color": "#A78BFA", "fontWeight": 700}), " · ",
                            html.Span("EULER Partner Network", style={"color": "#2563EB", "fontWeight": 700}), " · ",
                            html.Span("MCP Live Tools",        style={"color": "#38BDF8", "fontWeight": 700}),
                        ],
                        style={"margin": "4px 0 0", "color": "#94A3B8", "fontSize": "13px"},
                    ),
                ]
            ),
            html.Div(
                [
                    dbc.Button("🔌 Connect to EULER", id="euler-connect-btn", color="primary", size="sm", style={"fontWeight": "600"}),
                    dbc.Button("❌ Disconnect", id="euler-disconnect-btn", color="danger", size="sm", style={"display": "none", "fontWeight": "600"}),
                ],
                className="ms-auto", style={"display": "flex", "gap": "8px"}
            ),
        ],
        style={"display": "flex", "alignItems": "center", "gap": "16px"},
    ),
    className="header-banner",
)

# GLOBAL_FILTERS — commented out (synthetic data removed)
# GLOBAL_FILTERS = dbc.Row(
#     [
#         dbc.Col(
#             [
#                 html.Label("🌍 Region", className="filter-label"),
#                 dcc.Dropdown(id="g-region", options=[], value="All", clearable=False),
#             ],
#             md=2, sm=6, xs=12,
#         ),
#         dbc.Col(
#             [
#                 html.Label("🏅 Tier", className="filter-label"),
#                 dcc.Dropdown(id="g-tier", options=[], value="All", clearable=False),
#             ],
#             md=2, sm=6, xs=12,
#         ),
#     ],
#     className="mb-4 mt-3 g-3",
# )

# ── Tabs 1–6 (Synthetic data) — commented out ─────────────────────────────
# tab_overview = dbc.Tab([...], label="🏠 Overview",        tab_id="tab-overview")
# tab_ms       = dbc.Tab([...], label="🪟 Partners & Deals", tab_id="tab-ms")
# tab_sf       = dbc.Tab([...], label="❄️ Snowflake",        tab_id="tab-sf")
# tab_pipes    = dbc.Tab([...], label="⚙️ dbt / Coalesce",   tab_id="tab-pipes")
# tab_usage    = dbc.Tab([...], label="🔷 Usage & Cost",     tab_id="tab-usage")
# tab_health   = dbc.Tab([...], label="🧠 Partner Health",   tab_id="tab-health")

# ─────────────────────────────────────────────────────────────────────────────
# TAB 7 — AI QUERY HYBRID QUERY
# ─────────────────────────────────────────────────────────────────────────────
SCHEMA_PANEL = html.Details(
    [
        html.Summary("📋 Available EULER MCP Tools"),
        html.Div(
            [
                html.P([html.B("partners", style={"color": "#E2E8F0"}),
                        " — List and search partners in your EULER account"]),
                html.P([html.B("company_deals", style={"color": "#E2E8F0"}),
                        " — View and filter company deals"]),
                html.P([html.B("partner_directory_search", style={"color": "#E2E8F0"}),
                        " — Search the partner directory"]),
                html.P([html.B("partner_artifacts", style={"color": "#E2E8F0"}),
                        " — Browse partner artifacts and documents"]),
                html.P([html.B("referrals", style={"color": "#E2E8F0"}),
                        " — View and manage referrals"]),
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
                html.H2("🤖 AI Query — EULER MCP Chat",
                        style={"color": "#E9D5FF", "fontSize": "19px", "fontWeight": 700, "margin": "0 0 6px"}),
                html.P("Ask natural language questions. Claude uses live EULER MCP tools to answer with current data.",
                       style={"color": "#A78BFA", "fontSize": "13px", "margin": 0}),
            ],
            className="dbgpt-header mb-3",
        ),

        # ── Hidden filter stores (preserve callback compatibility) ──
        dcc.Store(id="rag-region", data="All"),
        dcc.Store(id="rag-tier", data="All"),
        dcc.Store(id="rag-source", data="All"),

        dbc.Row([
            # ── LEFT COLUMN: Chat Interface ─────────────────────────────
            dbc.Col([
                html.Div(
                    id="chat-history-container",
                    style={
                        "height": "500px", "overflowY": "auto", "padding": "12px",
                        "background": "#1E293B", "borderRadius": "8px", "border": "1px solid #334155",
                        "marginBottom": "12px", "display": "flex", "flexDirection": "column", "gap": "12px"
                    }
                ),
                html.P("💡 Example questions", style={"color": "#94A3B8", "fontSize": "12px", "fontWeight": 600, "margin": "0 0 8px"}),
                html.Div([
                    dbc.Button(q, id={"type": "example-btn", "index": i}, size="sm", outline=True, color="secondary",
                               style={"margin": "2px", "fontSize": "11px", "textAlign": "left", "whiteSpace": "normal"})
                    for i, q in enumerate(EXAMPLE_QUESTIONS[:4])
                ], className="mb-3"),

                html.Label("🤖 Model Provider", className="filter-label"),
                dcc.Dropdown(
                    id="rag-provider",
                    options=[
                        {"label": "Claude", "value": "Claude"},
                        {"label": "Groq (Llama 3.3)", "value": "Groq (Llama 3.3)"},
                        {"label": "Groq (GPT-OSS 120B)", "value": "Groq (GPT-OSS 120B)"},
                        {"label": "Groq (Qwen 3.6-27B)", "value": "Groq (Qwen 3.6-27B)"},
                    ],
                    value="Groq (Llama 3.3)",
                    clearable=False,
                    className="mb-3",
                ),
                html.Small(
                    "Live EULER tool access is used automatically on either provider once EULER is connected.",
                    style={"color": "#64748B", "display": "block", "marginTop": "-8px", "marginBottom": "12px"},
                ),

                dbc.Row([
                    dbc.Col(
                        dcc.Textarea(
                            id="dbgpt-input", placeholder="e.g. Which Gold partners in EMEA have high churn risk?",
                            style={"width": "100%", "height": "80px", "background": "#0F172A", "color": "#E2E8F0",
                                   "border": "1px solid #475569", "borderRadius": "8px", "padding": "10px", "resize": "none",
                                   "fontFamily": "Inter, sans-serif", "fontSize": "13px"}
                        ), md=9, style={"paddingRight": "4px"}
                    ),
                    dbc.Col([
                        dbc.Button("▶ Send", id="dbgpt-run-btn", color="primary", className="w-100 mb-1", n_clicks=0),
                        dbc.Button("🗑 Clear", id="dbgpt-clear-btn", color="secondary", outline=True, className="w-100", n_clicks=0),
                    ], md=3, style={"paddingLeft": "4px", "display": "flex", "flexDirection": "column", "justifyContent": "center"}),
                ], className="g-0"),
                html.Div(id="dbgpt-status", className="mt-2"),
                dcc.Store(id="dbgpt-history", data=[]),
            ], md=4),

            # ── RIGHT COLUMN: Dynamic Dashboard ─────────────────────────
            dbc.Col([
                SCHEMA_PANEL,
                html.Div(id="dynamic-charts-container", className="mt-3", style={"display": "flex", "flexWrap": "wrap", "gap": "16px"}),
                html.Div(id="dbgpt-sql", style={"display": "none"}), # hidden
                html.Div(make_graph("dbgpt-chart"), style={"display": "none"}), # hidden to avoid callback error, will dynamically generate
                html.Div(className="mt-3"),
                empty_grid("dbgpt-grid", "300px"),
                html.Label("📚 RAG Context / Trace", className="filter-label mt-3"),
                dcc.Textarea(
                    id="dbgpt-rag-context", readOnly=True, value="",
                    style={"width": "100%", "height": "110px", "background": "#1E293B", "color": "#64748B",
                           "border": "1px solid #334155", "borderRadius": "8px", "padding": "10px",
                           "fontFamily": "JetBrains Mono, monospace", "fontSize": "11px", "resize": "vertical"}
                ),
            ], md=8)
        ]),
    ],
    label="🤖 AI Query",
    tab_id="tab-dbgpt",
)

# ── Full app layout ───────────────────────────────────────────────────────────
app.layout = dbc.Container(
    [
        dcc.Location(id="url", refresh=False),
        dcc.Location(id="oauth-redirect", refresh=True),
        HEADER,
        dbc.Tabs(
            [tab_dbgpt],
            id="main-tabs",
            active_tab="tab-dbgpt",
        ),
        html.Hr(style={"margin": "24px 0 12px"}),
        html.P(
            [
                "Partner Network — Claude AI · ",
                html.Span("Claude Sonnet",          style={"color": "#A78BFA"}), " · ",
                html.Span("EULER Live Partner Data", style={"color": "#2563EB"}), " · ",
                html.Span("MCP Tools",               style={"color": "#38BDF8"}),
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

# ── Callbacks for Tabs 1–6 (Synthetic data) — commented out ─────────────────
# @callback(Output("kpi-cards", ...), ...) def update_overview(...): ...
# @callback(Output("partners-grid", ...), ...) def update_partners(...): ...
# @callback(Output("deals-grid", ...), ...) def update_deals(...): ...
# @callback(Output("certs-grid", ...), ...) def update_certs(...): ...
# @callback(Output("sf-grid", ...), ...) def update_snowflake(...): ...
# @callback(Output("usage-grid", ...), ...) def update_usage(...): ...
# @callback(Output("health-grid", ...), ...) def update_health(...): ...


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


def render_chat_bubbles(history):
    bubbles = []
    for msg in (history or []):
        is_user = msg["role"] == "user"
        bubbles.append(html.Div(
            msg["content"],
            style={
                "padding": "10px 14px", "borderRadius": "8px", "maxWidth": "85%",
                "alignSelf": "flex-end" if is_user else "flex-start",
                "background": "#38BDF8" if is_user else "#334155",
                "color": "#0F172A" if is_user else "#E2E8F0",
                "fontSize": "13px", "whiteSpace": "pre-wrap",
            }
        ))
    return bubbles

# ── Tab 7 — Run AI query ──────────────────────────────────────────────────────
@callback(
    Output("dbgpt-history",     "data"),
    Output("dbgpt-sql",         "children"),
    Output("dbgpt-grid",        "columnDefs"),
    Output("dbgpt-grid",        "rowData"),
    Output("dbgpt-chart",       "figure"),
    Output("dbgpt-status",      "children"),
    Output("dbgpt-rag-context", "value"),
    Output("chat-history-container", "children"),
    Output("dynamic-charts-container", "children"),
    Input("dbgpt-run-btn",  "n_clicks"),
    State("dbgpt-input",    "value"),
    State("dbgpt-history",  "data"),
    State("rag-region",     "data"),
    State("rag-tier",       "data"),
    State("rag-source",     "data"),
    State("rag-provider",   "value"),
    prevent_initial_call=True,
    running=[(Output("dbgpt-status", "children"), html.Div("LLM is thinking...", className="dbgpt-status-pending"), html.Div(""))],
)
def run_dbgpt(n_clicks, question, history, region, tier, source, provider):
    _empty_fig = go.Figure(layout=dict(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)"))

    if not question or not question.strip():
        return history, "", [], [], _empty_fig, "", "", [], []

    try:
        result = tablerag_ask(question, history or [], region=region, tier=tier, source=source, model_provider=provider or "Groq (Llama 3.3)")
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
        return history, "", [], [], _empty_fig, status, "", render_chat_bubbles(history), []

    new_history = (history or []) + [
        {"role": "user",      "content": question},
        {"role": "assistant", "content": result.get("answer", "")},
    ]

    df        = result["dataframe"]
    
    chart_specs = result.get("chart_specs", [])
    dynamic_charts = []
    for i, spec in enumerate(chart_specs):
        fig = render_chart(df, spec)
        if fig:
            dynamic_charts.append(html.Div(
                dcc.Graph(figure=fig, config={"displayModeBar": False}),
                style={"flex": "1 1 300px", "minWidth": "300px", "background": "#1E293B", "borderRadius": "8px", "padding": "8px", "border": "1px solid #334155"}
            ))
            
    chart = _empty_fig # keep the dummy one empty
    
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

    return new_history, result["sql"], col_defs, row_data, chart, status, result.get("trace", ""), render_chat_bubbles(new_history), dynamic_charts


# ── Tab 7 — Clear ─────────────────────────────────────────────────────────────
@callback(
    Output("dbgpt-history",     "data",    allow_duplicate=True),
    Output("dbgpt-sql",         "children",   allow_duplicate=True),
    Output("dbgpt-grid",        "columnDefs", allow_duplicate=True),
    Output("dbgpt-grid",        "rowData",    allow_duplicate=True),
    Output("dbgpt-chart",       "figure",  allow_duplicate=True),
    Output("dbgpt-status",      "children",allow_duplicate=True),
    Output("dbgpt-rag-context", "value",   allow_duplicate=True),
    Output("chat-history-container", "children", allow_duplicate=True),
    Output("dynamic-charts-container", "children", allow_duplicate=True),
    Output("dbgpt-input",       "value",   allow_duplicate=True),
    Input("dbgpt-clear-btn", "n_clicks"),
    prevent_initial_call=True,
)
def clear_dbgpt(_):
    _empty_fig = go.Figure(layout=dict(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)"))
    return [], "", [], [], _empty_fig, "", "", [], [], ""


# ── EULER OAuth Callbacks ─────────────────────────────────────────────────────
@callback(
    Output("oauth-redirect", "href"),
    Input("euler-connect-btn", "n_clicks"),
    prevent_initial_call=True
)
def euler_connect_click(n_clicks):
    if n_clicks:
        import flask
        host = flask.request.host_url.strip('/')
        redirect_uri = f"{host}/euler-callback"
        auth_url = build_auth_url(redirect_uri)
        return auth_url
    return no_update

@callback(
    Output("euler-connect-btn", "style"),
    Output("euler-disconnect-btn", "style"),
    Output("url", "hash"),
    Input("url", "hash"),
    Input("euler-disconnect-btn", "n_clicks"),
    prevent_initial_call=False
)
def handle_oauth_state(hash_val, disconnect_clicks):
    ctx_id = ctx.triggered_id if ctx.triggered_id else None
    
    if ctx_id == "euler-disconnect-btn":
        clear_token_set()
        return {"display": "block", "fontWeight": "600"}, {"display": "none"}, no_update
        
    if hash_val and 'euler_code=' in hash_val:
        params = dict(urllib.parse.parse_qsl(hash_val.lstrip('#')))
        if 'euler_code' in params:
            try:
                exchange_code(params['euler_code'], params.get('euler_state'))
            except Exception as e:
                print(f"OAuth error: {e}")
                
    connected = is_connected()
    if connected:
        clear_hash = "" if 'euler_code=' in (hash_val or "") else no_update
        return {"display": "none"}, {"display": "block", "fontWeight": "600"}, clear_hash
    else:
        return {"display": "block", "fontWeight": "600"}, {"display": "none"}, no_update


# ── Flask OAuth Callback Route ─────────────────────────────────────────────────
from flask import request
@app.server.route("/euler-callback")
def euler_callback():
    code = request.args.get("code", "")
    state = request.args.get("state", "")
    error = request.args.get("error", "")

    if error:
        return f"<html><body><h2>OAuth Error</h2><p>{error}</p><p><a href='/'>Return</a></p></body></html>", 400
    if not code:
        return "<html><body><h2>No code received</h2><p><a href='/'>Return</a></p></body></html>", 400

    safe_code  = code.replace("'", "").replace('"', "")
    safe_state = state.replace("'", "").replace('"', "")
    return f"<html><head><meta http-equiv='refresh' content=\"0;url=/#euler_code={safe_code}&euler_state={safe_state}\"></head><body>Redirecting to app...</body></html>"


# ═════════════════════════════════════════════════════════════════════════════
# ENTRY POINT  —  pyngrok tunnel for shareable public link
# ═════════════════════════════════════════════════════════════════════════════
if __name__ == "__main__":
    PORT = 8050

    sep = "=" * 62
    print(f"\n{sep}")
    print("  Partner Network — Claude AI")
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

    from utils.bm25_rag_engine import index_euler_data
    from utils.euler_api import fetch_partners, fetch_deals, EULER_CONFIGURED

    if EULER_CONFIGURED:
        print("  [BM25RAG] Live EULER API configured. Indexing live data...")
        index_euler_data()
    else:
        print("  [BM25RAG] EULER API not configured. Skipping index build. No synthetic data will be used.")

    app.run(host="0.0.0.0", port=PORT, debug=True)