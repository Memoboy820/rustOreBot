import json
import a2s
import dotenv
import httpx
from asyncio import gather, sleep, to_thread
from datetime import datetime, timedelta
from pathlib import Path
import asyncio

from services.constants import (
    INDEX_FILE,
    MAPS_DIR,
    ORE_DIR,
    QUERY_PORT_CACHE,
    SERVER_PREFIXES,
    map_token,
    rustBearer,
    _HEADER_SETS
)

dotenv.load_dotenv()

_api_client = None
_rqs_client = None


def get_api_client() -> httpx.AsyncClient:
    global _api_client
    if _api_client is None or _api_client.is_closed:
        _api_client = httpx.AsyncClient(
            base_url="https://api.rustmaps.com",
            headers={
                "User-Agent": "Mozilla/5.0",
                "Accept": "application/json",
                "Origin": "https://rustmaps.com",
                "Referer": "https://rustmaps.com/",
                "Authorization": f"Bearer {rustBearer}",
            },
            timeout=httpx.Timeout(10.0),
            follow_redirects=True,
        )
    return _api_client


def get_rqs_client() -> httpx.AsyncClient:
    global _rqs_client
    if _rqs_client is None or _rqs_client.is_closed:
        _rqs_client = httpx.AsyncClient(
            headers={"User-Agent": "Mozilla/5.0"},
            timeout=httpx.Timeout(15.0, read=60.0),
            follow_redirects=True,
        )
    return _rqs_client


async def close_client():
    for client in (_api_client, _rqs_client):
        if client is not None and not client.is_closed:
            await client.aclose()


def _rules_sync(ip, port):
    return a2s.rules((ip, port), timeout=3)


def _extract_level_url(rules):
    for name in ("world.levelurl", "level_url"):
        value = rules.get(name)
        if value:
            return value
    return None


def _norm_name(s: str) -> str:
    return " ".join((s or "").lower().split())


def candidate_prefixes(map_data, server_name=""):
    name = _norm_name(server_name)

    # Сначала длинные ключи
    for key in sorted(SERVER_PREFIXES, key=len, reverse=True):
        if _norm_name(key) in name:
            return [SERVER_PREFIXES[key]]

    if map_data.get("isCustomMap") is False:
        return ["procedural"]

    print("кастомная карта, префикс не известен:", server_name)
    return []


async def probe_port(ip, port, map_id):
    try:
        rules = await to_thread(_rules_sync, ip, port)
    except Exception:
        return None
    level_url = _extract_level_url(rules)
    print(port, "ответил, level_url:", level_url)
    if level_url and map_id in level_url:
        return port, level_url
    return None


def save_index(map_id, map_path, ore_path):
    INDEX_FILE.parent.mkdir(parents=True, exist_ok=True)
    data = {}
    if INDEX_FILE.exists():
        data = json.loads(INDEX_FILE.read_text(encoding="utf-8"))
    data[str(map_id)] = {
        "map": Path(map_path).name if map_path else None,
        "nodes": Path(ore_path).name if ore_path else None,
    }
    INDEX_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


async def search_server(api_client: httpx.AsyncClient, name: str,
                        only_with_players: bool = True):
    response = await api_client.get(
        "/internal/v1/servers/search",
        params={"input": name, "onlyServersWithPlayers": only_with_players},
    )
    response.raise_for_status()
    return response.json()


async def get_map_info(api_client: httpx.AsyncClient, mapId: str):
    response = await api_client.get(
        f"/v4/maps/{mapId}",
        headers={"X-API-Key": map_token},
    )
    response.raise_for_status()
    return response.json()["data"]


async def exists(rqs_client: httpx.AsyncClient, url, tries=3):
    for i in range(tries):
        try:
            return (await rqs_client.head(url)).status_code == 200
        except httpx.TransportError:
            await sleep(1.5 * (i + 1))
    return False


async def find_url(rqs_client: httpx.AsyncClient, map_data, wipe_iso,
                   server_name="", back=14, prefixes=None):
    wipe = datetime.fromisoformat(wipe_iso.replace("Z", "+00:00")).date()
    prefixes = prefixes or candidate_prefixes(map_data, server_name)
    for prefix in prefixes:
        for i in range(back + 1):
            date = (wipe - timedelta(days=i)).strftime("%m-%d-%Y")
            url = (f"https://maps.rustmaps.com/{map_data['saveVersion']}/{map_data['id']}/"
                   f"{prefix}_{map_data['size']}_{map_data['seed']}_{date}.map")
            if await exists(rqs_client, url):
                print("префикс найден:", prefix)
                return url
            await sleep(0.1)
    return None




async def download_file(rqs_client: httpx.AsyncClient, url, dest_dir, filename=None):
    dest_dir = Path(dest_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)
    path = dest_dir / (filename or url.rsplit("/", 1)[-1])
    if path.exists() and path.stat().st_size > 0:
        return path

    tmp = path.with_suffix(path.suffix + ".part")
    last_err = None
    for headers in _HEADER_SETS:
        try:
            async with rqs_client.stream("GET", url, headers=headers) as response:
                response.raise_for_status()
                with open(tmp, "wb") as f:
                    async for chunk in response.aiter_bytes(1024 * 1024):
                        f.write(chunk)
            tmp.replace(path)
            return path
        except httpx.HTTPStatusError as e:
            last_err = e
            if e.response.status_code not in (401, 403):
                raise
    raise last_err


async def download_map(rqs_client: httpx.AsyncClient, url):
    return await download_file(rqs_client, url, MAPS_DIR)


async def download_ore_nodes(rqs_client: httpx.AsyncClient, url, map_id):
    return await download_file(rqs_client, url, ORE_DIR, f"{map_id}.json")


async def get_map(rqs_client: httpx.AsyncClient, map_data, last_wipe_utc,
                  back, server_name=""):
    map_url = await find_url(rqs_client, map_data, last_wipe_utc,
                             server_name=server_name, back=back)
    if map_url:
        return await download_map(rqs_client, map_url)
    return None


def _norm(s: str) -> str:
    return " ".join((s or "").lower().split())


async def _probe(ip: str, port: int, want: str) -> str | None:
    try:
        info = await a2s.ainfo((ip, port), timeout=3.0)
    except Exception:
        return None
    got = _norm(info.server_name)
    print(f"a2s {ip}:{port}: отвечает как «{info.server_name}»")
    if want and not (got.startswith(want[:25]) or want.startswith(got[:25])):
        return None
    try:
        rules = await a2s.arules((ip, port), timeout=5.0)
    except Exception:
        return None
    for key in ("world.levelurl", "level_url"):
        val = rules.get(key)
        if isinstance(val, str) and val.startswith("http"):
            return val
    return None


async def get_level_url(ip: str, port: int, map_id=None,
                        server_name: str = "") -> str | None:
    if a2s is None:
        return None
    want = _norm(server_name)
    ports = [p for p in range(port - 5, port + 21) if p > 0]
    results = await asyncio.gather(
        *(_probe(ip, p, want) for p in ports), return_exceptions=True
    )
    for r in results:
        if isinstance(r, str) and r:
            return r
    return None


def find_key(obj, needle):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if needle in k.lower() and isinstance(v, str) and v.startswith("http"):
                return v
            found = find_key(v, needle)
            if found:
                return found
    elif isinstance(obj, list):
        for v in obj:
            found = find_key(v, needle)
            if found:
                return found
    return None