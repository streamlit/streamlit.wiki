"""QA app for PR #17114 (OIDC auth cookies under header limits)."""

from __future__ import annotations

import streamlit as st

st.header("Auth cookie QA")

if st.button("TEST LOGIN"):
    st.login("testprovider")

cookie_header = st.context.headers.get("Cookie", "") or ""
auth_cookie_names = sorted(
    n for n in st.context.cookies if n.startswith("_streamlit_user")
)
st.text(f"WS_COOKIE_HEADER_LEN={len(cookie_header)}")
st.text(f"WS_AUTH_COOKIES={','.join(auth_cookie_names) or '-'}")

if st.user.get("is_logged_in"):
    st.markdown(f"YOU ARE LOGGED IN: {st.user.email}")
    st.markdown(st.user["name"])
    groups = st.user.get("groups") or []
    st.text(f"GROUP_COUNT={len(groups)}")
    if groups:
        st.text(f"LAST_GROUP={groups[-1]}")
    token_keys = sorted(st.user.tokens.keys())
    st.text(f"TOKEN_KEYS={','.join(token_keys) or '-'}")
    for key in token_keys:
        st.text(f"TOKEN_LEN_{key}={len(st.user.tokens[key])}")
    if st.user.tokens:
        st.markdown("TOKENS AVAILABLE")
        if "id" in st.user.tokens:
            st.markdown("HAS ID TOKEN")
        if "access" in st.user.tokens:
            st.markdown("HAS ACCESS TOKEN")
    if st.button("TEST LOGOUT"):
        st.logout()
else:
    st.markdown("NOT LOGGED IN")
