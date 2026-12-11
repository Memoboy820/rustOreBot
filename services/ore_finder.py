import asyncio
import json
import time
from dataclasses import dataclass, field
from pathlib import Path

import discord
import httpx

from rustmap_parser import (
    ExportConfig,
    ExportOptions,
    HeatmapOptions,
    RustMapExporter,
    TerrainOptions,
)

from services.requests.RustRequests import (
    download_map,
    download_ore_nodes,
    exists,
    find_key,
    find_url,
    get_api_client,
    get_level_url,
    get_map_info,
    get_rqs_client,
    save_index,
    search_server,
)
from services.utils.RustImageGenerator.NodGenerator import render_ore_images
from services.constants import (
    URL_CACHE, OUT_DIR, FLIP_Y, RESULT_CACHE, RESULT_TTL,
)

_locks: dict[str, asyncio.Lock] = {}
_export_sem = asyncio.Semaphore(1)


class OreMapError(Exception):
    """Понятная пользователю ошибка"""


@dataclass
class OreResult:
    server_name: str
    map_id: str
    images: dict = field(default_factory=dict)
    cached: bool = False


# ---------- чистка output ----------

def cleanup_output(root: Path = OUT_DIR) -> int:
    """Удаляет в root всё, кроме .png, и пустые папки. Возвращает число удалённых файлов."""
    root = Path(root)
    if not root.exists():
        return 0
    removed = 0
    for p in sorted(root.rglob("*"), key=lambda x: len(x.parts), reverse=True):
        try:
            if p.is_file() and p.suffix.lower() != ".png":
                p.unlink()
                removed += 1
            elif p.is_dir() and not any(p.iterdir()):
                p.rmdir()
        except OSError as e:
            print(f"cleanup: не удалось удалить {p}: {e}")
    return removed


# ---------- кэш готовых результатов (по названию сервера) ----------

def _norm_name(name: str) -> str:
    return " ".join((name or "").lower().split())


def _results_load() -> dict:
    if RESULT_CACHE.exists():
        try:
            return json.loads(RESULT_CACHE.read_text("utf-8"))
        except json.JSONDecodeError:
            return {}
    return {}


def _results_save(data: dict):
    RESULT_CACHE.parent.mkdir(parents=True, exist_ok=True)
    RESULT_CACHE.write_text(
        json.dumps(data, ensure_ascii=False, indent=2), "utf-8"
    )


def _entry_files_ok(entry: dict) -> bool:
    images = entry.get("images") or {}
    return bool(images) and all(Path(p).exists() for p in images.values())


def _entry_to_result(entry: dict) -> OreResult:
    return OreResult(
        server_name=entry["title"],
        map_id=entry["map_id"],
        images={k: Path(p) for k, p in entry["images"].items()},
        cached=True,
    )


def _results_put(server_name, title, map_id, paths):
    data = _results_load()
    entry = {
        "title": title,
        "map_id": str(map_id),
        "ts": time.time(),
        "images": {k: str(p) for k, p in paths.items()},
    }
    data[_norm_name(server_name)] = entry
    data[_norm_name(title)] = entry
    _results_save(data)


def _results_touch(server_name, entry):
    data = _results_load()
    entry["ts"] = time.time()
    data[_norm_name(server_name)] = entry
    data[_norm_name(entry["title"])] = entry
    _results_save(data)


# ---------- кэш пути к .map ----------

def _cache_get(map_id):
    if URL_CACHE.exists():
        return json.loads(URL_CACHE.read_text("utf-8")).get(str(map_id))
    return None


def _cache_put(map_id, path):
    URL_CACHE.parent.mkdir(parents=True, exist_ok=True)
    data = json.loads(URL_CACHE.read_text("utf-8")) if URL_CACHE.exists() else {}
    data[str(map_id)] = str(path)
    URL_CACHE.write_text(json.dumps(data, ensure_ascii=False, indent=2), "utf-8")


# ---------- экспорт и загрузка ----------

def _export_map(map_path: Path, out_dir: Path) -> Path:
    image_file = out_dir / "map_render_full.png"
    if image_file.exists():
        return image_file
    config = ExportConfig(
        map_path=map_path,
        output_dir=out_dir,
        exports=ExportOptions(
            heatmaps=HeatmapOptions(resolution=None, previews=False),
            terrain=TerrainOptions(full_size=True),
        ),
    )
    result = RustMapExporter(config).run()
    return Path(result.full_map_image)


async def _get_map_path(rqs, s: dict, map_data: dict, server_name: str) -> Path:
    map_id = map_data["id"]
    cached = _cache_get(map_id)
    if cached and Path(cached).exists():
        return Path(cached)

    url = await get_level_url(s["ip"], s["gamePort"], map_id)
    if not url:
        url = await find_url(rqs, map_data, s["lastWipeUtc"],
                             server_name=s.get("name", server_name), back=30)
    if not url:
        raise OreMapError(f"Не удалось найти файл карты сервера {server_name}")

    path = Path(await download_map(rqs, url))
    _cache_put(map_id, path)
    return path


async def _get_ore_path(rqs, map_data: dict):
    map_id = map_data["id"]
    ore_url = find_key(map_data, "orenodes")
    if not ore_url:
        candidate = (f"https://content.rustmaps.com/maps/"
                     f"{map_data['saveVersion']}/{map_id}/ore_nodes.json")
        if await exists(rqs, candidate):
            ore_url = candidate
    if not ore_url:
        raise OreMapError("Для этой карты нет данных о рудах")
    try:
        return await download_ore_nodes(rqs, ore_url, map_id)
    except httpx.HTTPStatusError as e:
        raise OreMapError(
            f"Данные о рудах не скачались (код {e.response.status_code})"
        )


# ---------- основная функция ----------

async def build_ore_maps(server_name: str, interaction: discord.Interaction) -> OreResult:
    step = "старт"
    try:
        # 1. Быстрый путь: свежий результат по названию, без запросов
        step = "проверка кэша"
        entry = _results_load().get(_norm_name(server_name))
        if entry and _entry_files_ok(entry):
            if time.time() - entry.get("ts", 0) < RESULT_TTL:
                return _entry_to_result(entry)

        api = get_api_client()
        rqs = get_rqs_client()

        step = "поиск сервера"
        data = await search_server(api, server_name)
        items = data.get("data") or []
        if not items:
            raise OreMapError("Сервер не найден")
        await interaction.followup.send("Сервер найден, начинаю собирать инфу")

        s = next((x for x in items if x.get("name") == server_name), items[0])

        step = "данные карты"
        map_data = await get_map_info(api, s["mapId"])
        map_id = map_data["id"]

        # 2. Кэш устарел по времени, но карта та же (вайпа не было)
        if entry and _entry_files_ok(entry) and entry.get("map_id") == str(map_id):
            _results_touch(server_name, entry)
            return _entry_to_result(entry)

        lock = _locks.setdefault(map_id, asyncio.Lock())
        async with lock:
            step = "поиск и скачивание .map"
            map_path = await _get_map_path(rqs, s, map_data, server_name)

            out_dir = OUT_DIR / str(map_id)
            out_dir.mkdir(parents=True, exist_ok=True)

            step = "экспорт картинки карты"
            async with _export_sem:
                image_file = await asyncio.to_thread(_export_map, map_path, out_dir)

            step = "ноды руды"
            ore_path = await _get_ore_path(rqs, map_data)
            save_index(map_id, map_path, ore_path)

            step = "рисование картинок"
            title = s.get("name", server_name)
            paths = await asyncio.to_thread(
                render_ore_images, ore_path, image_file, out_dir, title, FLIP_Y
            )

            step = "чистка output"
            await asyncio.to_thread(cleanup_output, out_dir)

            step = "сохранение кэша"
            _results_put(server_name, title, map_id, paths)

        return OreResult(server_name=title, map_id=map_id, images=paths)

    except OreMapError:
        raise
    except Exception as e:
        raise OreMapError(
            f"Ошибка на шаге «{step}»: {type(e).__name__}: {e}"
        ) from e