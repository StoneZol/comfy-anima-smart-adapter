import json
import logging
from pathlib import Path

import comfy.sd
import comfy.utils
import folder_paths

from .adapter import MAPS, detect, mappings, read_index, signature, translate

LOG = logging.getLogger("AnimaSmartAdapter")


def index_path():
    return Path(folder_paths.get_user_directory()) / "anima-smart-adapter" / "index.json"


def stack(link, dynprompt, unique_id):
    node = dynprompt.get_node(str(link[0]))
    if node["class_type"] != "UltimateLoraLoaderCivitai" or link[1] != 0:
        raise ValueError("Connect Ultimate Lora Loader (Civitai) MODEL directly to ultimate_model")
    if node["inputs"]["model"] != dynprompt.get_node(str(unique_id))["inputs"]["base_model"]:
        raise ValueError("Connect the same MODEL output to Ultimate and base_model")
    raw = json.loads(node["inputs"]["loras_data"] or "[]")
    entries = raw["entries"] if isinstance(raw, dict) else raw
    for row, item in enumerate(entries, 1):
        if not item.get("enabled", True) or not item.get("lora"):
            continue
        strength = float(item.get("strengthModel", item.get("strength", 1)))
        if strength:
            yield row, Path(folder_paths.get_full_path_or_raise("loras", item["lora"])), strength


class SmartAdapter:
    CATEGORY = "loaders/anima"
    FUNCTION = "apply"
    RETURN_TYPES = ("MODEL", "STRING")
    RETURN_NAMES = ("model", "report")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "base_model": ("MODEL",),
                "ultimate_model": ("MODEL", {"rawLink": True, "lazy": True}),
                "experimental_reverse": ("BOOLEAN", {"default": False}),
                "source_overrides": ("STRING", {"default": "", "tooltip": "Optional Ultimate row=source blocks, e.g. 1=28,3=40. Includes disabled rows."}),
            },
            "hidden": {"dynprompt": "DYNPROMPT", "unique_id": "UNIQUE_ID"},
        }

    @classmethod
    def IS_CHANGED(cls, **kwargs):
        files = sorted(MAPS.glob("*.json"))
        if index_path().exists():
            files.append(index_path())
        return str([(str(p), signature(p)) for p in files])

    def apply(self, base_model, ultimate_model, experimental_reverse, source_overrides, dynprompt, unique_id):
        model = base_model.model
        if model.model_config.unet_config.get("image_model") != "anima":
            raise ValueError("Anima Smart Adapter requires an Anima base model")
        target = len(model.diffusion_model.blocks)
        graph = mappings()
        if target not in graph:
            raise ValueError(f"No installed map for Anima {target}")
        overrides = {}
        for pair in source_overrides.split(","):
            if pair.strip():
                row, count = map(int, pair.split("="))
                if row < 1 or count not in graph:
                    raise ValueError(f"Invalid Ultimate row or block count: {pair}")
                overrides[row] = count
        index = read_index(index_path())
        lines = [f"Anima | {target} blocks"]
        result = base_model
        for row, path, strength in stack(ultimate_model, dynprompt, unique_id):
            rec = index.get(str(path), {})
            sd = comfy.utils.load_torch_file(str(path), safe_load=True)
            source = overrides.get(row)
            if not source and rec.get("stat") == signature(path):
                source = rec.get("blocks")
            source = source or detect(sd, graph)
            if source not in graph:
                raise ValueError(f"Row {row} ({path.name}): ambiguous source. Set source_overrides e.g. {row}=28 if verified.")
            mapped, lost, removed = translate(sd, source, target, graph, experimental_reverse)
            before = sum(map(len, result.patches.values()))
            result, _ = comfy.sd.load_lora_for_models(result, None, mapped, strength, 0.0)
            applied = sum(map(len, result.patches.values())) - before
            if not applied:
                raise ValueError(f"No MODEL patches applied for {path.name}")
            lines.append(f"#{row} {path.name} x{strength:g} | {source}->{target} | {applied} patches | dropped {lost} blocks, {removed}/{len(sd)} tensors")
        report = "\n".join(lines)
        LOG.info(report)
        return {"ui": {"report": [report]}, "result": (result, report)}


NODE_CLASS_MAPPINGS = {"AnimaSmartAdapter": SmartAdapter}
NODE_DISPLAY_NAME_MAPPINGS = {"AnimaSmartAdapter": "Anima Smart Adapter"}
