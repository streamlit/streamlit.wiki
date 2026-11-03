import streamlit as st


def home() -> None:
    st.title("Home")
    st.button("Refresh", icon=":material/refresh:")
    st.success("Loaded", icon=":material/check_circle:")


def settings() -> None:
    st.title("Settings")


pg = st.navigation(
    [
        st.Page(home, title="Home", icon=":material/home:"),
        st.Page(settings, title="Settings", icon=":material/settings:"),
    ]
)
pg.run()
