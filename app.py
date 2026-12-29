from __future__ import annotations

import ast

import streamlit as st

from swc.compare import compare


EXAMPLES = {
    "Clamp negatives": {
        "old": "def f(value: int):\n    return value\n",
        "new": "def f(value: int):\n    return max(0, value)\n",
        "function": "f",
        "intent": "Clamp negative values to zero.",
    },
    "Keep unique order": {
        "old": "def f(items: list[int]):\n    return list(dict.fromkeys(items))\n",
        "new": "def f(items: list[int]):\n    return sorted(set(items))\n",
        "function": "f",
        "intent": "Remove duplicates while preserving the first-seen order.",
    },
    "Avoid input mutation": {
        "old": "def f(items: list[int]):\n    items.sort()\n    return items\n",
        "new": "def f(items: list[int]):\n    return sorted(items)\n",
        "function": "f",
        "intent": "Return sorted values without changing the caller's list.",
    },
}

st.set_page_config(page_title="Guess what this change does", page_icon="🧪", layout="centered")
st.title("Guess what this change does")
st.caption("Compare two Python functions by running both in isolated Docker sandboxes. No model calls.")

example_name = st.selectbox("Choose an example or paste your own", ["Paste my own", *EXAMPLES])
example = EXAMPLES.get(example_name, {})
old_code = st.text_area("Old function", value=example.get("old", "def f(value):\n    return value\n"), height=180)
new_code = st.text_area("New function", value=example.get("new", "def f(value):\n    return value\n"), height=180)
function_name = st.text_input("Function name", value=example.get("function", "f"))
intent = st.text_input("Stated intent (optional)", value=example.get("intent", ""))

# A guess and its result belong to one exact pair of functions.
current = (old_code, new_code, function_name)
if st.session_state.get("inputs") != current:
    st.session_state.inputs = current
    st.session_state.guess = None
    st.session_state.result = None

if "guess" not in st.session_state:
    st.session_state.guess = None

guess = st.radio("Your guess", ["same behaviour", "different"], horizontal=True)
if st.button("Lock in guess", type="primary"):
    st.session_state.guess = guess
    st.session_state.locked_guess = guess
    st.session_state.result = None

if st.session_state.guess is not None:
    st.info(f"Your guess: **{st.session_state.guess}**. Now run both versions to reveal the evidence.")
    if st.button("Run comparison"):
        try:
            with st.spinner("Running both versions in isolated Docker containers…"):
                try:
                    ast.parse(old_code)
                    ast.parse(new_code)
                except SyntaxError as exc:
                    st.session_state.result = {
                        "verdict": "NOT TESTED",
                        "reason": f"Syntax error on line {exc.lineno}: {exc.msg}",
                    }
                else:
                    st.session_state.result = compare(
                        old_code,
                        new_code,
                        function_name,
                        seed=20250617,
                        max_examples=20,
                    )
                    st.session_state.result["guess"] = st.session_state.locked_guess
        except Exception as exc:
            st.session_state.result = {"verdict": "NOT TESTED", "reason": f"{type(exc).__name__}: {exc}"}

result = st.session_state.get("result")
if result:
    verdict = result.get("verdict")
    if verdict == "DIFFERENT":
        old_result = result.get("old", {})
        new_result = result.get("new", {})
        if "timeout" in {old_result.get("status"), new_result.get("status")}:
            st.error("Timed out: a function exceeded the sandbox time limit. No behavior verdict is available.")
            st.stop()
        if "ContainerError" in {old_result.get("type"), new_result.get("type")}:
            st.warning("Unsupported code or sandbox/container error. No behavior verdict is available.")
            st.stop()
        st.success("DIFFERENT")
        st.subheader("Differing input")
        st.json(result["smallest_differing_input"])
        left, right = st.columns(2)
        with left:
            st.markdown("**Old output**")
            st.json(result["old"])
        with right:
            st.markdown("**New output**")
            st.json(result["new"])
    elif verdict == "NO DIFFERENCE FOUND":
        st.info(f"No difference found in {result['inputs_tried']} tries.")
    else:
        reason = result.get("reason", "unsupported code or runner failure")
        if "timed out" in reason.lower() or "timeout" in reason.lower():
            st.error(f"Timed out: {reason}")
        elif "unsupported" in reason.lower() or "importerror" in reason.lower() or "modulenotfounderror" in reason.lower():
            st.warning(f"Unsupported code: {reason}")
        else:
            st.warning(f"Not tested: {reason}")
    if result.get("seed") is not None:
        st.caption(f"Seed: {result['seed']} · Inputs tried: {result.get('inputs_tried', 0)}")
    if result.get("guess") and verdict in {"DIFFERENT", "NO DIFFERENCE FOUND"}:
        st.caption("Your guess: " + result["guess"])
        observed_change = verdict == "DIFFERENT"
        expected_change = result["guess"] == "different"
        st.caption("Your guess matched the observed result." if observed_change == expected_change else "Your guess did not match the observed result.")
