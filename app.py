"""
Partner Management Command Center
Unified Gradio dashboard across Microsoft, Snowflake, dbt, Databricks & Coalesce
Linear RAG natural-language query layer (Tab 7)
EULER MCP live partner data connector (Tab 8)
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

# ── EULER OAuth integration ─────────────────────────────────────────────────
from dotenv import load_dotenv
load_dotenv()

try:
    import utils.euler_oauth as euler_oauth
    _EULER_OAUTH_AVAILABLE = True
except ImportError:
    _EULER_OAUTH_AVAILABLE = False
    euler_oauth = None  # type: ignore

try:
    from utils.claude_llm import set_euler_token, get_euler_status
except ImportError:
    def set_euler_token(token: str) -> None:  # type: ignore
        pass
    def get_euler_status() -> dict:  # type: ignore
        return {"enabled": False, "preview": ""}

# Redirect URI — configurable for production deployments via EULER_REDIRECT_URI env var
_EULER_REDIRECT_URI = os.getenv(
    "EULER_REDIRECT_URI",
    "http://localhost:7860/euler-callback"
)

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

# ── Synthetic data loading (commented out — Claude Partner Network mode) ──────
# DATA = os.path.join(os.path.dirname(__file__), "data")
# ms_partners   = pd.read_csv(f"{DATA}/microsoft/partners.csv")
# ms_certs      = pd.read_csv(f"{DATA}/microsoft/certifications.csv")
# ms_deals      = pd.read_csv(f"{DATA}/microsoft/deals.csv")
# sf_fact_deals = pd.read_csv(f"{DATA}/snowflake/fact_deals.csv")
# sf_dim        = pd.read_csv(f"{DATA}/snowflake/dim_partners.csv")
# db_usage      = pd.read_csv(f"{DATA}/databricks/product_usage.csv")
# db_health     = pd.read_csv(f"{DATA}/databricks/partner_health_scores.csv")
# dbt_models    = pd.read_csv(f"{DATA}/dbt/model_run_results.csv")
# coal_pipe     = pd.read_csv(f"{DATA}/coalesce/pipeline_runs.csv")
# ALL_PARTNERS  = ["All"] + sorted(ms_partners["partner_name"].tolist())
# ALL_REGIONS   = ["All"] + sorted(ms_partners["region"].unique().tolist())
# ALL_TIERS     = ["All", "Gold", "Silver", "Bronze"]
# COLORS = {
#     "Gold":    "#F59E0B", "Silver": "#94A3B8", "Bronze": "#B45309",
#     "Active":  "#10B981", "Inactive":"#EF4444",
#     "bg":      "#0F172A", "card":   "#1E293B", "accent": "#38BDF8",
#     "success": "#10B981", "warn":   "#F59E0B",  "error":  "#EF4444",
# }
# STAGE_ORDER = ["Prospect","Qualification","Proposal","Negotiation","Closed-Won","Closed-Lost"]
# Pre-warm the SQLite DB so the first query is fast
get_connection()

# ── Shared filter helper (commented out — only needed for synthetic data tabs) ─
# def filter_partners(df, region="All", tier="All", id_col="partner_id"):
#     ids = ms_partners.copy()
#     if region != "All": ids = ids[ids["region"] == region]
#     if tier   != "All": ids = ids[ids["tier"]   == tier]
#     valid = ids["partner_id"].tolist()
#     return df[df[id_col].isin(valid)]

# ─────────────────────────────────────────────────────────────────────────────
# TABS 1–6 — SYNTHETIC DATA (commented out — Claude Partner Network mode)
# ─────────────────────────────────────────────────────────────────────────────
# def build_overview(region, tier):
#     fp  = filter_partners(ms_partners, region, tier, "partner_id")
#     ... (synthetic data functions omitted)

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
        Partner Network — Claude AI</h1>
      <p style="margin:4px 0 0;color:#94A3B8;font-size:14px">
        Live partner intelligence powered by
        <span style="color:#A78BFA;font-weight:700">Claude</span> ·
        <span style="color:#2563EB;font-weight:700">EULER Partner Network</span> ·
        <span style="color:#38BDF8;font-weight:700">MCP Live Tools</span>
      </p>
    </div>
  </div>
</div>"""

with gr.Blocks(css=CUSTOM_CSS, title="Partner Network — Claude AI", theme=gr.themes.Base()) as demo:

    gr.HTML(HEADER_HTML)

    # ── TABs 1–6 (Synthetic data) — commented out ─────────────────────────────
    # with gr.Tab("🏠 Overview"): ...
    # with gr.Tab("🪟 Partners & Deals"): ...
    # with gr.Tab("❄️ Snowflake"): ...
    # with gr.Tab("⚙️ dbt / Coalesce"): ...
    # with gr.Tab("🔷 Usage & Cost"): ...
    # with gr.Tab("🧠 Partner Health"): ...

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
            llm_provider = gr.Radio(
                ["Claude", "Groq (Llama 3.3)", "Groq (GPT-OSS 120B)", "Groq (Qwen 3.6-27B)"], 
                value="Claude", 
                label="🤖 Model Provider", 
                scale=1
            )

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
        def hybrid_dbgpt_query(question, history, region, tier, source, model_provider, progress=gr.Progress(track_tqdm=False)):
            if not question.strip():
                return history, "", pd.DataFrame(), None, "", ""
            
            try:
                progress(0.05, desc="Retrieving markdown context...")
                result = tablerag_ask(question, history, region=region, tier=tier, source=source, model_provider=model_provider)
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
            inputs=[nl_input, chat_history_state, rag_region, rag_tier, rag_source, llm_provider],
            outputs=[chat_history_state, sql_out, result_tbl, result_chart, status_out, rag_context_out],
        )
        nl_input.submit(
            fn=hybrid_dbgpt_query,
            inputs=[nl_input, chat_history_state, rag_region, rag_tier, rag_source, llm_provider],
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

    # ── TAB 8: EULER CONNECT ─────────────────────────────────────────
    with gr.Tab("🔗 EULER Connect"):

        gr.HTML("""
        <div style="background:linear-gradient(135deg,#06173D 0%,#0E3A9A 60%,#2563EB 100%);
                    border-radius:14px;padding:28px 32px;margin-bottom:20px;
                    border:1px solid #2563EB;box-shadow:0 4px 24px rgba(37,99,235,0.25)">
          <div style="display:flex;align-items:center;gap:16px">
            <div style="font-size:42px">&#128279;</div>
            <div>
              <h2 style="margin:0;font-size:24px;font-weight:800;color:#F1F5FE;letter-spacing:-0.02em">
                EULER Partner Platform</h2>
              <p style="margin:6px 0 0;color:#93C5FD;font-size:14px;line-height:1.5">
                Connect your EULER account to give Claude live access to partners,
                deals, commissions, referrals, and 45+ tools — via OAuth 2.1.
              </p>
            </div>
          </div>
        </div>""")

        # — Status banner (updates dynamically) —
        euler_status_html = gr.HTML(elem_id="euler-status-banner")

        def _render_status() -> str:
            status = get_euler_status()
            if status["enabled"]:
                return (
                    '<div style="background:#0F2D1B;border:1px solid #10B981;border-radius:10px;'
                    'padding:14px 18px;display:flex;align-items:center;gap:12px;margin-bottom:12px">'
                    '<span style="font-size:22px">🟢</span>'
                    '<div><div style="color:#6EE7B7;font-weight:700;font-size:15px">Connected to EULER</div>'
                    f'<div style="color:#34D399;font-size:12px;font-family:monospace">'
                    f'Token: {status["preview"]}</div></div>'
                    '<div style="margin-left:auto;color:#6EE7B7;font-size:12px">'
                    '⚡ Live partner tools active in AI Query tab</div></div>'
                )
            else:
                return (
                    '<div style="background:#1C1917;border:1px solid #57534E;border-radius:10px;'
                    'padding:14px 18px;display:flex;align-items:center;gap:12px;margin-bottom:12px">'
                    '<span style="font-size:22px">🔴</span>'
                    '<div><div style="color:#D6D3D1;font-weight:700;font-size:15px">Not connected</div>'
                    '<div style="color:#A8A29E;font-size:12px">'
                    'AI Query uses local CSV data only.</div></div></div>'
                )

        # — Action buttons row —
        with gr.Row():
            euler_connect_btn    = gr.Button("🔐 Connect EULER Account",  variant="primary",   scale=2)
            euler_test_btn       = gr.Button("🧪 Test Connection",          variant="secondary", scale=1)
            euler_disconnect_btn = gr.Button("❌ Disconnect",                  variant="stop",      scale=1)

        # Auth URL display (hidden until user clicks Connect)
        euler_auth_link = gr.HTML(visible=False)

        # Result / message area
        euler_msg = gr.HTML()

        # Pending-code input (hidden — the callback populates this via JS)
        euler_code_input = gr.Textbox(visible=False, elem_id="euler-code-input")
        euler_state_input = gr.Textbox(visible=False, elem_id="euler-state-input")
        euler_exchange_btn = gr.Button("Exchange Code", visible=False, elem_id="euler-exchange-btn")

        # Instructions
        gr.HTML("""
        <div style="background:#1E293B;border-radius:10px;padding:20px 24px;margin-top:16px;
                    border:1px solid #334155">
          <h3 style="margin:0 0 12px;color:#E2E8F0;font-size:15px;font-weight:700">
            📝 How to connect</h3>
          <ol style="margin:0;padding-left:20px;color:#94A3B8;font-size:13.5px;line-height:2">
            <li>Click <strong style="color:#38BDF8">🔐 Connect EULER Account</strong> — a new browser tab opens with the EULER login page.</li>
            <li>Sign in with your EULER credentials and approve the permissions.</li>
            <li>The app automatically captures the callback and activates live tools.</li>
            <li>Switch to the <strong style="color:#A78BFA">🤖 Linear RAG Query</strong> tab and ask about your live partner data!</li>
          </ol>
          <div style="margin-top:14px;padding-top:12px;border-top:1px solid #334155;
                      color:#64748B;font-size:12px">
            🔒 OAuth 2.1 + PKCE &nbsp;·&nbsp; Token refreshed automatically
            &nbsp;·&nbsp; Persisted between restarts
          </div>
        </div>"""
        )

        # What EULER tools can do
        gr.HTML("""
        <div style="margin-top:16px;background:#1E293B;border-radius:10px;padding:20px 24px;
                    border:1px solid #334155">
          <h3 style="margin:0 0 12px;color:#E2E8F0;font-size:15px;font-weight:700">
            ⚡ What Claude can do once connected</h3>
          <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(200px,1fr));gap:10px">
            <div style="background:#0F172A;border-radius:8px;padding:12px 14px;color:#94A3B8;font-size:13px;font-style:italic;border:1px solid #1E293B">
              &#8220;Show me our top 5 partners by revenue this quarter&#8221;</div>
            <div style="background:#0F172A;border-radius:8px;padding:12px 14px;color:#94A3B8;font-size:13px;font-style:italic;border:1px solid #1E293B">
              &#8220;Which partners have pending commissions this month?&#8221;</div>
            <div style="background:#0F172A;border-radius:8px;padding:12px 14px;color:#94A3B8;font-size:13px;font-style:italic;border:1px solid #1E293B">
              &#8220;Submit a referral for Acme Corp to our sales team&#8221;</div>
            <div style="background:#0F172A;border-radius:8px;padding:12px 14px;color:#94A3B8;font-size:13px;font-style:italic;border:1px solid #1E293B">
              &#8220;What is the onboarding progress for our new partners?&#8221;</div>
          </div>
          <div style="margin-top:10px;color:#64748B;font-size:12px">
            45 tools &nbsp;·&nbsp; 19 categories &nbsp;·&nbsp; 30 read / 15 write
          </div>
        </div>""")

        # — Button handlers —

        def on_connect_click():
            """Start the OAuth flow: DCR + PKCE + return the auth URL."""
            if not _EULER_OAUTH_AVAILABLE:
                return (
                    gr.update(visible=False),
                    '<div style="color:#FCA5A5">euler_oauth module not found.</div>',
                    _render_status(),
                )
            try:
                auth_url = euler_oauth.build_auth_url(_EULER_REDIRECT_URI)
                link_html = (
                    '<div style="background:#1E3A5F;border:1px solid #2563EB;border-radius:10px;'
                    'padding:16px 20px;margin-top:4px">'
                    '<div style="color:#93C5FD;font-size:13px;margin-bottom:10px">'
                    '⏳ Waiting for you to authorize in the browser...</div>'
                    f'<a href="{auth_url}" target="_blank" '
                    'style="display:inline-flex;align-items:center;gap:8px;'
                    'background:#2563EB;color:#fff;padding:10px 20px;border-radius:8px;'
                    'font-weight:700;font-size:14px;text-decoration:none">'
                    '🔗 Open EULER Authorization Page &rarr;</a>'
                    '<div style="margin-top:10px;color:#64748B;font-size:12px">'
                    'After authorizing, the page will redirect back here automatically.</div>'
                    '</div>'
                )
                return (
                    gr.update(value=link_html, visible=True),
                    '<div style="color:#93C5FD;font-size:13px">🔗 Authorization page ready — click the button above.</div>',
                    _render_status(),
                )
            except Exception as exc:
                return (
                    gr.update(visible=False),
                    f'<div style="color:#FCA5A5">❌ Error starting OAuth flow: {exc}</div>',
                    _render_status(),
                )

        def on_test_click():
            """Call list_accounts via the Claude MCP connector to verify the token."""
            status = get_euler_status()
            if not status["enabled"]:
                return '<div style="color:#FBBF24">⚠️ Not connected. Click “Connect EULER Account” first.</div>'
            try:
                from utils.claude_llm import chat_completion
                result = chat_completion(
                    [{"role": "user",
                      "content": "Using the euler MCP tools, call list_accounts and return a brief summary of the accounts you have access to."}],
                    max_tokens=400,
                )
                return (
                    '<div style="background:#0F2D1B;border:1px solid #10B981;border-radius:8px;'
                    'padding:14px 16px;color:#6EE7B7;font-size:13.5px;white-space:pre-wrap">'
                    f'✅ Connection verified!\n\n{result}</div>'
                )
            except Exception as exc:
                return f'<div style="color:#FCA5A5">❌ Test failed: {exc}</div>'

        def on_disconnect_click():
            if _EULER_OAUTH_AVAILABLE:
                euler_oauth.clear_token_set()
            set_euler_token("")
            return (
                gr.update(visible=False),
                '<div style="color:#D6D3D1">🔴 Disconnected. AI Query will use local CSV data.</div>',
                _render_status(),
            )

        def on_exchange_code(code: str, state: str):
            """Exchange authorization code for tokens (called from JS after callback)."""
            if not code or not _EULER_OAUTH_AVAILABLE:
                return _render_status(), '<div style="color:#FCA5A5">No code received.</div>'
            try:
                ts = euler_oauth.exchange_code(code.strip(), state.strip() or None)
                set_euler_token(ts.access_token)
                return (
                    _render_status(),
                    '<div style="background:#0F2D1B;border:1px solid #10B981;border-radius:8px;'
                    'padding:12px 16px;color:#6EE7B7;font-weight:600">✅ EULER connected successfully! '
                    'Switch to the AI Query tab and ask about your live partner data.</div>',
                )
            except Exception as exc:
                return (
                    _render_status(),
                    f'<div style="color:#FCA5A5">❌ Token exchange failed: {exc}</div>',
                )

        # Wire buttons
        euler_connect_btn.click(
            fn=on_connect_click,
            outputs=[euler_auth_link, euler_msg, euler_status_html],
        )
        euler_test_btn.click(
            fn=on_test_click,
            outputs=[euler_msg],
        )
        euler_disconnect_btn.click(
            fn=on_disconnect_click,
            outputs=[euler_auth_link, euler_msg, euler_status_html],
        )
        euler_exchange_btn.click(
            fn=on_exchange_code,
            inputs=[euler_code_input, euler_state_input],
            outputs=[euler_status_html, euler_msg],
        )

        # Load the status badge on startup
        demo.load(fn=_render_status, outputs=[euler_status_html])

        # JS to listen for the OAuth callback and trigger code exchange
        gr.HTML("""
        <script>
        // Poll the URL for ?euler_code= param that our FastAPI route injects
        // via a redirect to /#euler_code=...&euler_state=...
        (function() {
          function checkHash() {
            const params = new URLSearchParams(window.location.hash.slice(1));
            const code  = params.get('euler_code');
            const state = params.get('euler_state');
            if (code) {
              // Clear the hash so it doesn't trigger again on reload
              history.replaceState(null, '', window.location.pathname);
              // Populate hidden inputs and click the hidden button
              const codeInput  = document.querySelector('#euler-code-input  textarea');
              const stateInput = document.querySelector('#euler-state-input textarea');
              const btn        = document.querySelector('#euler-exchange-btn button');
              if (codeInput && stateInput && btn) {
                // Trigger React-style input events so Gradio picks them up
                function setVal(el, val) {
                  var nativeSetter = Object.getOwnPropertyDescriptor(
                    window.HTMLTextAreaElement.prototype, 'value').set;
                  nativeSetter.call(el, val);
                  el.dispatchEvent(new Event('input', { bubbles: true }));
                }
                setVal(codeInput,  code);
                setVal(stateInput, state || '');
                setTimeout(() => btn.click(), 200);
              }
            }
          }
          // Run once on load
          checkHash();
          // Also listen for hash changes (in case the redirect fires after load)
          window.addEventListener('hashchange', checkHash);
        })();
        </script>""")

    gr.HTML("""
    <div style="text-align:center;color:#475569;font-size:12px;padding:16px 0 4px">
      Partner Network — Claude AI ·
      <span style="color:#A78BFA">Claude Sonnet</span> ·
      <span style="color:#2563EB">EULER Live Partner Data</span> ·
      <span style="color:#38BDF8">MCP Tools</span>
    </div>""")

if __name__ == "__main__":
    # ── Mount a FastAPI callback route for the EULER OAuth redirect ─────────
    # We use Gradio's built-in ability to mount alongside a FastAPI app.
    try:
        from fastapi import FastAPI
        from fastapi.responses import HTMLResponse
        from starlette.requests import Request as StarletteRequest
        import uvicorn

        fastapi_app = FastAPI()

        @fastapi_app.get("/euler-callback", response_class=HTMLResponse)
        async def euler_callback(request: StarletteRequest):
            """OAuth 2.1 redirect endpoint. Passes code/state to the Gradio
            UI via a JS hash redirect so the Gradio JS listener can pick them up."""
            code  = request.query_params.get("code", "")
            state = request.query_params.get("state", "")
            error = request.query_params.get("error", "")

            if error:
                return HTMLResponse(
                    f"<html><body><h2>OAuth Error</h2><p>{error}</p>"
                    "<p><a href='/'>Return to app</a></p></body></html>",
                    status_code=400,
                )

            if not code:
                return HTMLResponse(
                    "<html><body><h2>No code received</h2>"
                    "<p><a href='/'>Return to app</a></p></body></html>",
                    status_code=400,
                )

            # Redirect to the Gradio root with the code in the URL hash
            # The JS in the EULER Connect tab will pick it up.
            safe_code  = code.replace("'", "").replace('"', "")
            safe_state = state.replace("'", "").replace('"', "")
            return HTMLResponse(
                f"<html><head>"
                f"<meta http-equiv='refresh' content=\"0;url=/#euler_code={safe_code}&euler_state={safe_state}\">"
                f"</head><body>"
                f"<p>Redirecting back to the app... "
                f"<a href='/#euler_code={safe_code}&euler_state={safe_state}'>Click here if not redirected</a></p>"
                f"</body></html>"
            )

        @fastapi_app.get("/health")
        async def health():
            return {"status": "ok"}

        # Mount Gradio onto FastAPI
        demo.queue()
        import gradio as _gr
        app_with_gradio = _gr.mount_gradio_app(fastapi_app, demo, path="/")

        uvicorn.run(
            app_with_gradio,
            host="0.0.0.0",
            port=7860,
            log_level="info",
        )

    except ImportError:
        # Fallback: run plain Gradio if fastapi/uvicorn not installed
        demo.queue()
        demo.launch(server_name="127.0.0.1", server_port=7860, share=True)

