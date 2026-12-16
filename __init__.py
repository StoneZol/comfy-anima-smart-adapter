from pathlib import Path
from threading import Lock, Thread

import folder_paths
from aiohttp import web
from server import PromptServer

from .adapter import sync
from .nodes import NODE_CLASS_MAPPINGS, NODE_DISPLAY_NAME_MAPPINGS, index_path

WEB_DIRECTORY = "./js"
__all__ = ["NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS", "WEB_DIRECTORY"]
_lock = Lock()
_status = {"running": False}


def _worker(verify):
    def progress(done, total, name):
        _status.update(done=done, total=total, name=name)

    try:
        files = set()
        for category in ("loras", "checkpoints", "diffusion_models"):
            for name in folder_paths.get_filename_list(category):
                if name.lower().endswith(".safetensors"):
                    path = folder_paths.get_full_path(category, name)
                    if path:
                        files.add(Path(path))
        result = sync(sorted(files), index_path(), progress, verify)
        _status.update(done=len(files), total=len(files), result=result)
    except Exception as exc:
        _status.update(error=str(exc))
    finally:
        _status.update(running=False)
        _lock.release()


@PromptServer.instance.routes.post("/anima-smart-adapter/sync")
async def start_sync(request):
    if _lock.acquire(blocking=False):
        _status.clear()
        _status.update(running=True)
        Thread(target=_worker, args=(request.query.get("verify") == "1",), daemon=True).start()
    return web.json_response(_status.copy())


@PromptServer.instance.routes.get("/anima-smart-adapter/status")
async def status(request):
    return web.json_response(_status.copy())
