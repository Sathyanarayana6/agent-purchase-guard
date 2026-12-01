"""Demo UI: chat with the shopping agent, confirm step-ups, and watch the guard's decisions.

Run: streamlit run ui/streamlit_app.py
"""

import asyncio
import os
import sys
from pathlib import Path

import httpx
import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from agents.shopping_agent import run_agent  # noqa: E402
from guard.policy import load_policy  # noqa: E402

GUARD_URL = os.getenv("GUARD_URL", "http://127.0.0.1:8001")
COLORS = {"APPROVE": "#1a7f37", "STEP_UP": "#9a6700", "DECLINE": "#cf222e"}

st.set_page_config(page_title="Agent Purchase Guard", layout="wide")
policy = load_policy()

with st.sidebar:
    st.header("Cardholder")
    cardholder = st.selectbox(
        "Shopping for", list(policy.cardholders), format_func=lambda c: f"{c} - {policy.cardholders[c].name}"
    )
    rules = policy.cardholders[cardholder].agent_rules
    st.caption(
        f"Per purchase ${rules.max_per_purchase:,.0f} · per day ${rules.max_per_day:,.0f} · "
        f"confirm above ${rules.confirm_above:,.0f}\n\nAllowed: {', '.join(sorted(rules.allowed_categories))}"
    )
    try:
        health = httpx.get(f"{GUARD_URL}/health", timeout=2).json()
        st.success(f"Guard up · model v{health['scorer'].get('version', '?')}" if health["scorer"].get("status") == "ok"
                   else "Guard up · ML scorer DOWN (rules-only mode)")
    except httpx.HTTPError:
        st.error(f"Guard not reachable at {GUARD_URL}")

chat_tab, dash_tab = st.tabs(["Shopping agent", "Guard dashboard"])

with chat_tab:
    st.session_state.setdefault("chat", [])
    for turn in st.session_state.chat:
        with st.chat_message(turn["role"]):
            st.markdown(turn["text"])
            for p in turn.get("purchases", []):
                st.markdown(
                    f"<span style='color:{COLORS[p['outcome']]};font-weight:600'>{p['outcome']}</span> "
                    f"{p['item']} at {p['merchant']} · ${p['amount']:,.2f}",
                    unsafe_allow_html=True,
                )

    pending = [p for t in st.session_state.chat for p in t.get("purchases", []) if p["outcome"] == "STEP_UP"
               and p["decision_id"] not in st.session_state.get("answered", set())]
    for p in pending:
        st.warning(f"Confirm {p['item']} (${p['amount']:,.2f}) at {p['merchant']}? Reasons: {'; '.join(p['reasons'])}")
        c1, c2, _ = st.columns([1, 1, 6])
        for col, label, ok in ((c1, "Confirm", True), (c2, "Reject", False)):
            if col.button(label, key=f"{label}-{p['decision_id']}"):
                httpx.post(f"{GUARD_URL}/decisions/{p['decision_id']}/respond", json={"confirmed": ok}, timeout=5)
                st.session_state.setdefault("answered", set()).add(p["decision_id"])
                st.rerun()

    if prompt := st.chat_input("e.g. Book dinner for 2 tonight under $100"):
        st.session_state.chat.append({"role": "user", "text": prompt})
        with st.spinner("Agent working..."):
            try:
                result = asyncio.run(run_agent(cardholder, prompt))
                st.session_state.chat.append(
                    {"role": "assistant", "text": result["final_text"] or "(no reply)", "purchases": result["purchases"]}
                )
            except Exception as e:
                st.session_state.chat.append({"role": "assistant", "text": f"Agent error: {e}"})
        st.rerun()

with dash_tab:
    if st.button("Refresh"):
        st.rerun()
    try:
        stats = httpx.get(f"{GUARD_URL}/stats", timeout=2).json()
        rows = httpx.get(f"{GUARD_URL}/decisions", params={"limit": 100}, timeout=2).json()
    except httpx.HTTPError:
        st.error("Guard not reachable")
        st.stop()

    cols = st.columns(6)
    cols[0].metric("Decisions", stats["total"])
    for col, outcome in zip(cols[1:4], ("APPROVE", "STEP_UP", "DECLINE")):
        col.metric(outcome, stats["counts"][outcome])
    cols[4].metric("Latency p95", f"{stats['latency_p95_ms']} ms")
    cols[5].metric("ML unavailable", stats["ml_unavailable"])

    if rows:
        df = pd.DataFrame(rows)[
            ["id", "created_at", "cardholder_id", "merchant_name", "category", "amount", "outcome",
             "risk_score", "cardholder_response", "latency_ms", "reasons"]
        ]
        df["reasons"] = df["reasons"].map("; ".join)
        st.dataframe(
            df.style.map(lambda v: f"color:{COLORS.get(v, 'inherit')};font-weight:600", subset=["outcome"]),
            hide_index=True, use_container_width=True,
        )
        explained = [r for r in rows if r.get("explanation")]
        if explained:
            st.subheader("Investigator explanations")
            for r in explained[:10]:
                with st.expander(f"#{r['id']} {r['outcome']} · {r['merchant_name']} · ${r['amount']:,.2f}"):
                    st.markdown(r["explanation"])
    else:
        st.info("No decisions yet. Ask the agent to buy something.")
