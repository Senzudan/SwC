import ast
from pathlib import Path


APP_SOURCE = Path(__file__).parents[1] / "app.py"


def test_app_clears_guess_and_result_when_code_changes():
    source = APP_SOURCE.read_text(encoding="utf-8")
    assert 'current = (old_code, new_code, function_name)' in source
    assert 'if st.session_state.get("inputs") != current:' in source
    assert "st.session_state.guess = None" in source
    assert "st.session_state.result = None" in source
