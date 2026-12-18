"""Repro for https://github.com/streamlit/streamlit/issues/18408.

streamlit_read() stats ~/.streamlit/<path> but opens ./.streamlit/<path>
(relative to CWD), while streamlit_write() writes ~/.streamlit/<path>.

HOME and CWD are redirected to separate temp dirs so the real ~/.streamlit
is never touched.
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

fake_home = Path(tempfile.mkdtemp(prefix="st18408-home-")).resolve()
fake_cwd = Path(tempfile.mkdtemp(prefix="st18408-cwd-")).resolve()

# Must happen before importing streamlit so nothing resolves the real HOME.
os.environ["HOME"] = str(fake_home)
os.environ["USERPROFILE"] = str(fake_home)  # Windows equivalent of HOME
os.chdir(fake_cwd)

from streamlit import file_util  # noqa: E402

assert Path.home() == fake_home, Path.home()
print(f"HOME = {fake_home}")
print(f"CWD  = {Path.cwd()}")
print(
    f"get_streamlit_file_path('bar.txt') = {file_util.get_streamlit_file_path('bar.txt')}"
)
print()

# (a) Round-trip a relative path: write then read.
print("(a) streamlit_write('bar.txt') then streamlit_read('bar.txt')")
with file_util.streamlit_write("bar.txt") as f:
    f.write("written-to-home")
home_file = fake_home / ".streamlit" / "bar.txt"
print(f"    file written at {home_file}: exists={home_file.exists()}")
try:
    with file_util.streamlit_read("bar.txt") as f:
        print(f"    read OK: {f.read()!r}")
except FileNotFoundError as ex:
    print(f"    BUG: {type(ex).__name__}: {ex}")
print()

# (b) Same relative path exists in both CWD/.streamlit and HOME/.streamlit.
print("(b) bar.txt exists in both HOME/.streamlit and CWD/.streamlit")
cwd_file = fake_cwd / ".streamlit" / "bar.txt"
cwd_file.parent.mkdir(parents=True, exist_ok=True)
cwd_file.write_text("from-cwd")
home_file.write_text("from-home")
with file_util.streamlit_read("bar.txt") as f:
    data = f.read()
if data == "from-home":
    print(f"    read OK: {data!r} (HOME contents)")
else:
    print(f"    BUG: read returned {data!r} (CWD contents), expected 'from-home'")
print()

# (c) Zero-byte check and opened file disagree: an empty HOME file is
# rejected even though the CWD file it would open has content, and vice versa.
print("(c) HOME file empty, CWD file non-empty")
home_file.write_text("")
try:
    with file_util.streamlit_read("bar.txt") as f:
        print(f"    read: {f.read()!r}")
except Exception as ex:
    print(f"    {type(ex).__name__}: {ex}")
print()

# Control: absolute paths (what existing callers pass) work, masking the bug.
print("(control) absolute path from get_streamlit_file_path")
home_file.write_text("from-home")
abs_path = file_util.get_streamlit_file_path("bar.txt")
with file_util.streamlit_read(abs_path) as f:
    print(f"    read OK: {f.read()!r}")
