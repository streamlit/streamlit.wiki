"""Check how scope="session" interacts with persist="disk" in DataCaches."""

from __future__ import annotations

import os
import tempfile
from unittest import mock

from streamlit.runtime.caching import cache_data_api
from streamlit.runtime.caching.storage import local_disk_cache_storage

tmp_dir = tempfile.mkdtemp()
manager = local_disk_cache_storage.LocalDiskCacheStorageManager()
fake_runtime = mock.MagicMock(cache_storage_manager=manager)

with (
    mock.patch.object(cache_data_api.runtime, "exists", return_value=True),
    mock.patch.object(
        cache_data_api.runtime, "get_instance", return_value=fake_runtime
    ),
    mock.patch.object(
        local_disk_cache_storage, "get_cache_folder_path", return_value=tmp_dir
    ),
):
    caches = cache_data_api.DataCaches()

    def get_cache_for(session_id: str) -> cache_data_api.DataCache:
        with mock.patch.object(
            cache_data_api, "get_session_id_or_throw", return_value=session_id
        ):
            return caches.get_cache(
                key="fk",
                persist="disk",
                max_entries=None,
                ttl=None,
                display_name="load",
                scope="session",
            )

    cache_a = get_cache_for("session-a")
    cache_a.write_result("vk", "secret-of-session-a", [])
    print("files after A writes:", os.listdir(tmp_dir))

    cache_b = get_cache_for("session-b")
    print("B reads same args:", cache_b.read_result("vk").value)

    cache_b.write_result("vk-b", "value-of-session-b", [])
    print("files after B writes:", sorted(os.listdir(tmp_dir)))

    caches.clear_session("session-a")
    print("files after A disconnects:", os.listdir(tmp_dir))
