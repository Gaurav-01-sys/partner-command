"""
utils/mcp_agent_engine.py
-------------------------
Groq + live EULER MCP tools with a clean agentic loop:

  1. Route the user question to the right tool(s)
  2. Call EULER MCP
  3. Answer in natural human language
  4. Attach structured tool_results + DataFrame for the UI grid

Primary API:
    result = run_euler_agent(messages, question="Show partners", model=...)
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any

import pandas as pd

from utils.euler_mcp_client import EulerMCPClient
from utils.groq_llm import chat_completion as groq_chat
from utils.token_budget import (
    trim_tool_raw,
    fit_messages,
    backend_name as _token_backend,
)

log = logging.getLogger(__name__)

MAX_TOOL_ROUNDS = 4

# Intent → preferred tool (order matters: first match wins)
_INTENT_ROUTES: list[tuple[tuple[str, ...], str, dict]] = [
    (("artifact", "artifacts", "document", "documents", "file", "files"), "partner_artifacts", {}),
    (("referral", "referrals"), "referrals", {}),
    (("deal", "deals", "pipeline"), "company_deals", {}),
    (("commission", "commissions", "payout"), "commissions", {}),
    (("invoice", "invoices"), "company_invoices", {}),
    (("performance", "kpi", "scorecard"), "performance", {}),
    (("directory", "search partner", "find partner"), "partner_directory_search", {}),
    (("account", "accounts", "who am i", "my access"), "list_accounts", {}),
    (("partner", "partners"), "partners", {}),
    (("ping", "health", "connectivity"), "ping", {}),
]


def _tools_for_prompt(tools: list[dict[str, Any]]) -> str:
    lines = []
    for t in tools:
        name = t.get("name", "?")
        desc = (t.get("description") or "").strip().replace("\n", " ")[:160]
        lines.append(f"- {name}: {desc}")
    return "\n".join(lines) if lines else "(no tools)"


def _extract_tool_calls(text: str) -> list[dict[str, Any]]:
    text = text.strip()
    candidates: list[str] = []
    for m in re.finditer(r"```(?:tool|json)?\s*(\{.*?\}|\[.*?\])\s*```", text, re.DOTALL):
        candidates.append(m.group(1))
    if text.startswith("{") or text.startswith("["):
        candidates.append(text)
    if not candidates:
        m = re.search(r"\{[^{}]*\"name\"\s*:\s*\"[^\"]+\"[^{}]*\}", text, re.DOTALL)
        if m:
            candidates.append(m.group(0))

    calls: list[dict[str, Any]] = []
    for raw in candidates:
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            continue
        items = parsed if isinstance(parsed, list) else [parsed]
        for item in items:
            if not isinstance(item, dict):
                continue
            name = item.get("name") or item.get("tool") or item.get("tool_name")
            if not name:
                continue
            args = item.get("arguments") or item.get("args") or item.get("parameters") or {}
            if isinstance(args, str):
                try:
                    args = json.loads(args)
                except json.JSONDecodeError:
                    args = {}
            # Guard: never pass multi-paragraph prompt blobs as args
            if isinstance(args, dict):
                args = {
                    k: v
                    for k, v in args.items()
                    if not (isinstance(v, str) and (len(v) > 120 or "\n" in v))
                }
            calls.append({"name": str(name), "arguments": args if isinstance(args, dict) else {}})
    return calls


def _route_intent(question: str, tool_names: set[str]) -> tuple[str, dict] | None:
    """Map natural language to a concrete tool without involving the LLM."""
    q = (question or "").lower().strip()
    if not q:
        return None

    # Explicit "Call <tool>" form
    for name in sorted(tool_names, key=len, reverse=True):
        if re.search(rf"\bcall\s+{re.escape(name)}\b", q) or re.search(
            rf"\b{re.escape(name)}\b", q.replace(" ", "_")
        ):
            args: dict[str, Any] = {}
            m = re.search(r'["\']([^"\']+)["\']', question)
            if m:
                args["query"] = m.group(1)
            return name, args

    for keywords, tool, default_args in _INTENT_ROUTES:
        if tool not in tool_names:
            continue
        if any(kw in q for kw in keywords):
            args = dict(default_args)
            # Optional search string in quotes
            m = re.search(r'["\']([^"\']+)["\']', question)
            if m and tool in {"partner_directory_search", "partners", "content_search"}:
                args["query"] = m.group(1)
            return tool, args
    return None


def _try_parse_json(text: str) -> Any | None:
    if not text or not isinstance(text, str) or text.startswith("[tool error]"):
        return None
    s = text.strip()
    if s.startswith("```"):
        s = re.sub(r"^```(?:json)?\s*", "", s)
        s = re.sub(r"\s*```$", "", s)
    try:
        return json.loads(s)
    except json.JSONDecodeError:
        for a, b in (("{", "}"), ("[", "]")):
            start, end = s.find(a), s.rfind(b)
            if start >= 0 and end > start:
                try:
                    return json.loads(s[start : end + 1])
                except json.JSONDecodeError:
                    pass
    return None


def _cell(value: Any) -> Any:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, list):
        if all(isinstance(x, (str, int, float, bool)) or x is None for x in value):
            return ", ".join("" if x is None else str(x) for x in value)
        return json.dumps(value, default=str)[:400]
    if isinstance(value, dict):
        return json.dumps(value, default=str)[:400]
    return str(value)[:400]


def _records_from_payload(payload: Any, *, tool: str = "") -> list[dict[str, Any]]:
    if payload is None:
        return []
    if isinstance(payload, list):
        rows = []
        for i, item in enumerate(payload):
            if isinstance(item, dict):
                rows.append({"_tool": tool, **{k: _cell(v) for k, v in item.items()}})
            else:
                rows.append({"_tool": tool, "value": _cell(item)})
        return rows
    if isinstance(payload, dict):
        for key in ("data", "items", "results", "partners", "deals", "accounts", "records", "rows", "artifacts"):
            if isinstance(payload.get(key), list):
                return _records_from_payload(payload[key], tool=tool)
        return [{"_tool": tool, **{k: _cell(v) for k, v in payload.items()}}]
    return [{"_tool": tool, "value": _cell(payload)}]


def _df_from_tool_results(tool_results: list[dict[str, Any]]) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for tr in tool_results:
        tool = tr.get("name", "")
        parsed = tr.get("parsed")
        if parsed is None and not tr.get("error"):
            parsed = _try_parse_json(tr.get("raw") or "")
        if parsed is None:
            continue
        rows.extend(_records_from_payload(parsed, tool=tool))
    return pd.DataFrame(rows) if rows else pd.DataFrame()


def _record_tool(
    tool_results: list[dict[str, Any]],
    name: str,
    arguments: dict,
    result_text: str,
) -> None:
    raw = result_text or ""
    error = raw if raw.startswith("[tool error]") else ""
    parsed = None if error else _try_parse_json(raw)
    tool_results.append(
        {
            "name": name,
            "arguments": arguments or {},
            "raw": raw,
            "parsed": parsed,
            "error": error,
        }
    )


def _summarize_for_human(
    question: str,
    tool_results: list[dict[str, Any]],
    *,
    model: str | None,
    temperature: float,
    top_p: float,
    max_tokens: int,
) -> str:
    """Second-stage LLM call: natural language answer only, no tool JSON."""
    if not tool_results:
        return "I wasn't able to retrieve live EULER data for that question."

    blocks = []
    for tr in tool_results:
        raw = trim_tool_raw(tr.get("raw") or "", max_tokens=3500, model=model)
        blocks.append(
            f"Tool: {tr.get('name')}\n"
            f"Args: {json.dumps(tr.get('arguments') or {}, default=str)}\n"
            f"Result:\n{raw}"
        )
    payload = "\n\n---\n\n".join(blocks)

    messages = [
        {
            "role": "system",
            "content": (
                "You are a helpful partner-operations assistant for the EULER Partner Platform. "
                "Answer in clear, natural language for a business user. "
                "Use short paragraphs or bullets. Name concrete partners, IDs, and fields from the data. "
                "Do not dump raw JSON. Do not mention tool names unless useful. "
                "If the data is empty or errored, say so plainly and suggest what to try next. "
                "Never mention Project Euler or the mathematician Euler."
            ),
        },
        {
            "role": "user",
            "content": (
                f"User question:\n{question}\n\n"
                f"Live data from EULER:\n{payload}\n\n"
                "Write the answer now."
            ),
        },
    ]
    # Keep the summarizer prompt itself under a safe budget
    messages = fit_messages(messages, max_tokens=6000, model=model)
    log.debug("token_budget backend=%s for summary", _token_backend())

    try:
        return groq_chat(
            messages,
            model=model,
            temperature=temperature,
            top_p=top_p,
            max_tokens=max_tokens,
            use_cache=False,
        ).strip()
    except Exception as exc:
        log.warning("Summary LLM failed: %s", exc)
        df = _df_from_tool_results(tool_results)
        if df.empty:
            return f"Retrieved tool data but could not summarize it ({exc})."
        cols = [c for c in df.columns if not c.startswith("_")]
        lines = [f"Found {len(df)} record(s). Fields: {', '.join(cols)}.", ""]
        for _, row in df.head(5).iterrows():
            bits = [f"{c}: {row[c]}" for c in cols if str(row.get(c, "")).strip()]
            lines.append("- " + "; ".join(bits[:8]))
        return "\n".join(lines)


def run_euler_agent(
    messages: list[dict[str, str]],
    *,
    question: str | None = None,
    model: str | None = None,
    temperature: float = 0.2,
    top_p: float = 0.95,
    max_tokens: int = 1200,
    max_rounds: int = MAX_TOOL_ROUNDS,
) -> dict[str, Any]:
    """
    Agentic loop against EULER MCP.

    Returns human-readable `answer` plus structured `tool_results` and `dataframe`.
    """
    empty = {
        "answer": "",
        "markdown": "",
        "tool_results": [],
        "dataframe": pd.DataFrame(),
        "error": "",
        "tools_available": [],
    }

    # Prefer the explicit short question; fall back to last user message
    if not question:
        for m in reversed(messages):
            if m.get("role") == "user":
                # Prefer a line after "User question:" if present
                content = m.get("content") or ""
                if "User question:" in content:
                    question = content.split("User question:")[-1].strip()
                else:
                    question = content.strip()
                break
    question = (question or "").strip()

    client = EulerMCPClient()
    tool_results: list[dict[str, Any]] = []
    try:
        tools = client.list_tools()
        tool_names = {t.get("name") for t in tools if t.get("name")}
        log.info("mcp_agent tools: %s | question=%r", sorted(tool_names), question[:120])

        # ── 1) Intent route or LLM-chosen tool ───────────────────────────
        routed = _route_intent(question, tool_names)
        if routed:
            name, args = routed
            log.info("Intent route → %s %s", name, args)
            try:
                result_text = client.call_tool(name, args)
            except Exception as exc:
                result_text = f"[tool error] {exc}"
            _record_tool(tool_results, name, args, result_text)
        else:
            # Let the model pick a tool once
            pick_messages = [
                {
                    "role": "system",
                    "content": (
                        "You pick ONE EULER tool for the user question. "
                        "Reply with ONLY a JSON tool block, no prose.\n\n"
                        f"Tools:\n{_tools_for_prompt(tools)}\n\n"
                        "Format:\n```tool\n{\"name\": \"tool_name\", \"arguments\": {}}\n```"
                    ),
                },
                {"role": "user", "content": question},
            ]
            pick = groq_chat(
                pick_messages,
                model=model,
                temperature=0.1,
                top_p=top_p,
                max_tokens=200,
                use_cache=False,
            )
            calls = [c for c in _extract_tool_calls(pick) if c["name"] in tool_names]
            if not calls:
                # Safe default
                calls = [{"name": "list_accounts", "arguments": {}}] if "list_accounts" in tool_names else []

            for call in calls[:2]:
                name, args = call["name"], call.get("arguments") or {}
                log.info("LLM-picked tool → %s %s", name, args)
                try:
                    result_text = client.call_tool(name, args)
                except Exception as exc:
                    result_text = f"[tool error] {exc}"
                _record_tool(tool_results, name, args, result_text)

        # ── 2) Follow-up tool if artifacts/deals need a partner_id ────────
        if tool_results and not tool_results[-1].get("error"):
            q_lower = question.lower()
            needs_artifacts = any(k in q_lower for k in ("artifact", "document", "file"))
            parsed0 = tool_results[0].get("parsed")
            partner_id = None
            if isinstance(parsed0, dict):
                accts = parsed0.get("accounts") or parsed0.get("partners") or []
                if isinstance(accts, list) and accts and isinstance(accts[0], dict):
                    partner_id = accts[0].get("partner_id") or accts[0].get("id")
            if needs_artifacts and partner_id and "partner_artifacts" in tool_names:
                if not any(tr.get("name") == "partner_artifacts" for tr in tool_results):
                    args = {"partner_id": partner_id}
                    log.info("Follow-up partner_artifacts %s", args)
                    try:
                        result_text = client.call_tool("partner_artifacts", args)
                    except Exception as exc:
                        result_text = f"[tool error] {exc}"
                    _record_tool(tool_results, "partner_artifacts", args, result_text)

        # ── 3) Human-readable answer ─────────────────────────────────────
        answer = _summarize_for_human(
            question,
            tool_results,
            model=model,
            temperature=temperature,
            top_p=top_p,
            max_tokens=max_tokens,
        )
        df = _df_from_tool_results(tool_results)

        return {
            "answer": answer,
            "markdown": answer,
            "tool_results": tool_results,
            "dataframe": df,
            "error": "",
            "tools_available": sorted(tool_names),
        }
    except Exception as exc:
        log.exception("run_euler_agent failed")
        empty["error"] = str(exc)
        empty["answer"] = f"Something went wrong talking to EULER: {exc}"
        empty["markdown"] = empty["answer"]
        empty["tool_results"] = tool_results
        if tool_results:
            empty["dataframe"] = _df_from_tool_results(tool_results)
        return empty
    finally:
        client.close()


def chat_with_euler_tools(
    messages: list[dict[str, str]],
    *,
    model: str | None = None,
    temperature: float = 0.2,
    top_p: float = 0.95,
    max_tokens: int = 1200,
    max_rounds: int = MAX_TOOL_ROUNDS,
) -> str:
    result = run_euler_agent(
        messages,
        model=model,
        temperature=temperature,
        top_p=top_p,
        max_tokens=max_tokens,
        max_rounds=max_rounds,
    )
    return result.get("answer") or result.get("error") or ""
