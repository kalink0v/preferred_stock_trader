from services import api_cache


class FakeCacheClient:
    def __init__(self) -> None:
        self.store: dict[str, str] = {}

    def get(self, key: str):
        return self.store.get(key)

    def setex(self, key: str, _ttl: int, value: str) -> None:
        self.store[key] = value

    def delete(self, *keys: str) -> int:
        deleted = 0
        for key in keys:
            if key in self.store:
                deleted += 1
                del self.store[key]
        return deleted

    def scan_iter(self, match: str):
        prefix = match[:-1] if match.endswith("*") else match
        for key in list(self.store):
            if key.startswith(prefix):
                yield key


def test_invalidate_securities_cache_clears_list_and_selected_detail_keys(monkeypatch) -> None:
    client = FakeCacheClient()
    cache = api_cache.APICache(client=client)
    monkeypatch.setattr(api_cache, "_default_cache", cache)

    cache.set_json("api:securities:list:one", {"value": 1}, 60)
    cache.set_json("api:securities:list:two", {"value": 2}, 60)
    cache.set_json("api:securities:detail:ABRPD", {"symbol": "ABRPD"}, 60)
    cache.set_json("api:securities:detail:BACPRB", {"symbol": "BACPRB"}, 60)

    deleted = api_cache.invalidate_securities_cache(["ABRPD"])

    assert deleted == 3
    assert "api:securities:list:one" not in client.store
    assert "api:securities:list:two" not in client.store
    assert "api:securities:detail:ABRPD" not in client.store
    assert "api:securities:detail:BACPRB" in client.store
