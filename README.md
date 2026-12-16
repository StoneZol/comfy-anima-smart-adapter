# Anima Smart Adapter

Use Anima LoRAs from different generations in a single [Ultimate Lora Loader (Civitai)](https://github.com/StoneZol/comfyui-ultimate-lora-loader-civitai-toolkit-supported) stack. Pick files and adjust their strengths in Ultimate as usual. Anima Smart Adapter maps each enabled LoRA to the connected Anima model in memory. It leaves the original files untouched and creates no converted copies.

## Installation

1. Install Ultimate Lora Loader (Civitai) by StoneZol.
2. Place or symlink this project under `ComfyUI/custom_nodes/comfy-anima-smart-adapter`. Make sure `safetensors` is installed in ComfyUI's Python environment.
3. Restart ComfyUI and search for **Anima Smart Adapter** under `loaders/anima`.

The block maps are bundled. You can run your first generation without installing a separate remapper or scanning the library.

## Wiring

```text
Load Diffusion Model
  MODEL ──┬──────────────────────────► Anima Smart Adapter · base_model
          └─► Ultimate · model
              Ultimate · MODEL ──────► Anima Smart Adapter · ultimate_model

Anima Smart Adapter · model  ────────► KSampler · model
Anima Smart Adapter · report ────────► Preview Any  (optional)
```

**Branch the same MODEL output** into Ultimate and `base_model`. Connect Ultimate's MODEL output directly to `ultimate_model`. If you use a model patch such as Anima Regional Conditioning, place it between the adapter and KSampler.

Keep your usual CLIP connections. If a LoRA modifies CLIP, route CLIP through Ultimate to your text encoders. For model-only LoRAs, you can connect the CLIP loader directly to the encoders.

The adapter reads the built-in `loras_data` list from one connected `UltimateLoraLoaderCivitai` node. It applies the stack once to `base_model`, preserving row order and MODEL strengths. Disabled rows and rows with zero MODEL strength are skipped. Ultimate may also run if another branch needs its CLIP or MODEL output.

To compare with standard loading, connect Ultimate's MODEL output directly to the sampler. For a baseline with no LoRAs, use the base model directly or disable all rows in Ultimate.

## How remapping works

The connected Anima model determines the target block count. For example, with Anima 2.9B as the target, each row follows these rules.

| LoRA source | Result on a 40-block model |
| --- | --- |
| Original Anima (28 blocks) | Maps the 28 original blocks to their corresponding positions. The 12 inserted blocks receive no LoRA patches. |
| Anima 2.9B (40 blocks) | Applies the LoRA at its original block positions. |
| Anima 3.8B (52 blocks) | Stops unless `experimental_reverse` is enabled. Reverse mapping discards patches for the 12 inserted blocks. |
| Unknown block count | Stops and identifies the row that needs a source override. |

**Reverse mapping is lossy** and defaults to off. Connect `report` to Preview Any to see each file's strength, source and target block counts, applied patch count, and discarded block and tensor counts. These counts cannot predict how much the character or style will change.

### Source detection and overrides

Use Anima LoRAs only. The adapter checks the base model family, but it infers a LoRA's generation from the block indices in its tensor keys. File names, folder names, and Civitai metadata are optional. An unrelated architecture can have the same block count.

Leave `source_overrides` empty for automatic detection. For partial LoRAs, enter the Ultimate row number and the **original model's block count**. For example, `1=28,3=40` assigns 28 blocks to the first row and 40 to the third. Rows start at 1 and include disabled entries. Review overrides after reordering the stack.

A 40-block LoRA trained only on blocks 0–27 can look like a 28-block LoRA. If it occupies the second row, use `2=40`.

## Library sync

Both buttons run a background scan of all `.safetensors` files in ComfyUI's configured `loras`, `checkpoints`, and `diffusion_models` paths. Files from other model families are included. An unknown block count does not necessarily mean a file is damaged.

- **Sync library** reads each file in full for SHA-256 on the first scan. Later scans skip files whose size and modification time are unchanged.
- **Verify all SHA-256** hashes every file again. Use this if you replaced weights while preserving both file size and modification time.

Matching hashes reuse previous analysis. The local index at `user/anima-smart-adapter/index.json` stores paths, hashes, block counts, and scan errors. Sync after replacing a LoRA under the same name. If you replaced the base checkpoint, reload it in ComfyUI as well.

## Block maps and credits

The adapter recognizes `.blocks.N.` and `_blocks_N_` keys and leaves `llm_adapter` indices unchanged. It composes 28 → 52 automatically from the two maps in [mapping](mapping/).

The maps come from [ComfyUI-Anima-Remap](https://github.com/shin131002/ComfyUI-Anima-Remap) and include the [upstream license](mapping/LICENSE). The 28 → 40 map is official. The upstream project reconstructed the 40 → 52 map by comparing checkpoints.

For a compatible expansion that inserts blocks, add `mapping/expand_manifest_OLD_NEW.json` with `old_block_count`, `new_block_count`, and `insertion_positions`, then restart ComfyUI. Changes to layer dimensions or key formats may require code changes.

See the [project license](LICENSE).
