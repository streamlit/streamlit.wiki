"""Measure which app patterns change behavior. Run with uv run python."""

from streamlit.testing.v1 import AppTest


def reset_button_app() -> None:
    import streamlit as st

    st.text_input("A", value="adef", key="a")
    st.selectbox("B", ["b1", "b2"], key="b")
    st.checkbox("C", value=False, key="c")
    st.session_state.setdefault("counter", 0)
    st.button("Reset", on_click=st.session_state.clear)
    st.write(
        "a=%r b=%r c=%r counter=%r"
        % (
            st.session_state.get("a"),
            st.session_state.get("b"),
            st.session_state.get("c"),
            st.session_state.get("counter"),
        )
    )


def cleanup_pop_app() -> None:
    import streamlit as st

    st.text_input("A", value="adef", key="a")
    st.write("a=%r" % st.session_state.get("a"))
    # Cleanup pattern: pop a key on every run in the script body.
    st.session_state.pop("a", None)
    st.button("Noop")


def guarded_pop_app() -> None:
    import streamlit as st

    st.text_input("A", value="adef", key="a")
    st.write("a=%r" % st.session_state.get("a"))
    if st.session_state.pop("do_reset", False):
        st.session_state.pop("a", None)
    st.button("Reset", on_click=lambda: st.session_state.__setitem__("do_reset", True))
    st.button("Noop")


print("=== Pattern A: Reset button calling st.session_state.clear() in a callback ===")
at = AppTest.from_function(reset_button_app).run()
at.text_input[0].set_value("typed").run()
print("  after typing:      ", at.markdown[0].value)
at.text_input[0].set_value("typed")
at.button[0].click().run()
print("  after Reset click: ", at.markdown[0].value)
print(
    "    text_input proto set_value=%r value=%r"
    % (at.text_input[0].proto.set_value, at.text_input[0].proto.value)
)

print()
print("=== Pattern B: script-body pop of a widget key on EVERY run ===")
at = AppTest.from_function(cleanup_pop_app).run()
at.text_input[0].set_value("typed").run()
print("  after typing:      ", at.markdown[0].value)
at.text_input[0].set_value("typed")
at.button[0].click().run()
print("  after Noop:        ", at.markdown[0].value)
print(
    "    text_input proto set_value=%r value=%r"
    % (at.text_input[0].proto.set_value, at.text_input[0].proto.value)
)

print()
print("=== Pattern C: guarded script-body pop (intentional reset) ===")
at = AppTest.from_function(guarded_pop_app).run()
at.text_input[0].set_value("typed").run()
print("  after typing:      ", at.markdown[0].value)
at.text_input[0].set_value("typed")
at.button[0].click().run()
print("  after Reset click: ", at.markdown[0].value)
at.text_input[0].set_value("typed")
at.button[1].click().run()
print("  after Noop:        ", at.markdown[0].value)
print(
    "    text_input proto set_value=%r value=%r"
    % (at.text_input[0].proto.set_value, at.text_input[0].proto.value)
)
