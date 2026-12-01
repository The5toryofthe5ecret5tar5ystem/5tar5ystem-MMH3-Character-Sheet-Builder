# v3.0: the image engine

**MiniMax-H3-Image draws the sheet now.** Same node, same panel, same sheet, but the default
renderer is the still model: **one ~16 MP image per render in 6 steps at CFG 1**, instead of a
22-frame clip at 25 steps. The H3 video engine is still here, one switch away, for what only it can
do (clips, generated audio, video references, latent continuation). Wire both checkpoints once and
the Video/Image chip in the panel header is the only thing you touch.

![The v3 workflow: both checkpoints on one node, the panel on an elf character sheet, the RefMod export beside it](https://raw.githubusercontent.com/The5toryofthe5ecret5tar5ystem/5tar5ystem-MMH3-Character-Sheet-Builder/main/images/v3.0%20comfyui.png)

## Same character, same prompts, two engines

Left: the H3 **video** engine. Right: the **image** engine, one still per cell.

![Video engine vs image engine: full sheet](https://raw.githubusercontent.com/The5toryofthe5ecret5tar5ystem/5tar5ystem-MMH3-Character-Sheet-Builder/main/images/v3%20ElfGirl%20Comparison.png)

![Video engine vs image engine: face detail](https://raw.githubusercontent.com/The5toryofthe5ecret5tar5ystem/5tar5ystem-MMH3-Character-Sheet-Builder/main/images/v3%20ElfGirl%20Comparison-closeup.png)

Skin, hair strands and eye detail survive at panel sizes the video engine had to upscale into. What
you trade is motion: no clips, no generated audio, no video references, which is why the video
engine still ships and is still one chip away.

## Speed: 10+ minutes to 110 seconds

The same per-cell 4K character sheet, on the same RTX 5090: **over 10 minutes** on the video engine,
**110 seconds** on the image engine. Five cells of 22 frames at ~25 steps became five stills at 6
steps, and nothing about the sheet changed except that the panels are sharper.

That is the practical difference between "set it going and come back" and "try another prompt".

## What's new

### Image engine (default)

- `MiniMaxH3ImageConditioning` into the core sampler at the checkpoint's own recipe, decoded through
  the image VAE. **One-pass** draws the whole sheet as a single still; **per-cell** draws one still
  per cell at the cell's size, each with its own seed, composed by the same grid node, so a panel
  can be re-rolled without touching the others.
- **4 to 16 MP canvas window**, stated in the report. Per-cell honours `Cell size`; the image model
  is tuned for 4 MP and up, and smaller cells are flagged as soft.
- **16 picture references** (the video node caps at 9).
- **Live preview works here too**: each step's still is pooled to preview size and decoded by the
  same taeh3 / latent2rgb path, so the LIVE strip keeps moving through a still render.

### Medium: a dropdown, not a magic word

H3-Image takes its style from the prompt. Ask for a "character sheet" with no medium named and it
will happily paint a reference photograph as concept art. So the node carries a **Medium** field:
*Match the reference, Photograph, Cinematic film still, CGI, 3D render, Cartoon, Anime, Comic book,
Painting, Watercolour, Pixel art, None*, over a box you can type any sentence into. It sits on the
main tab above Character, and in Settings; both write the same widget. Default: **Photograph**,
which is the one measured to hold both likeness and outfit on a real reference.

### One node, both checkpoints

`image_model` sits above `model`; all six sockets are optional (so the order could be chosen) and
labelled *Image model / Video model / Video VAE / Audio VAE / CLIP (text encoder) / Image VAE*. The
engine picks the socket that fits, and the report says which one ran. A wrong pairing is refused
with a sentence instead of dying inside the sampler as `IndexError: tuple index out of range`.

### Prompt work that came out of real renders

- **The outfit is pinned in every panel.** With a reference whose role was left empty, no outfit
  sentence was emitted at all, and five per-cell renders of one photo came back in five outfits: a
  bare-shouldered face close-up and a topless back view, while the hair stayed consistent. The
  clothing clause is unconditional now, a head-only framing says the collar and shoulders are the
  reference's clothes, and the report says when nothing in the run specifies an outfit.
- **One stated light.** A soft key from the upper front-left in every panel, detail kept in the
  shadow, no cast shadow on the backdrop. A per-cell sheet is one render per cell; without a stated
  direction each panel picked its own.
- **Poses that do not fight the framing.** No pose names a camera direction any more (`walking`
  said "toward the camera", which a back view resolves by turning the figure around), floor poses
  say what touches the floor, `lying` is no longer gendered, and `reach-camera` has a side/back
  variant.
- **Direction-aware views**: `profile-left` and `profile-right`, the matching head-profile pair,
  and `three-quarter-right`. "90 degrees, side" left the side to the model, so a turnaround could
  come back twice from the same side, and the two sides of a person are different data for a RefMod.

### Panel

- **Video / Image chips** in the header, beside *Character Sheet Builder*.
- **Medium** on the main tab, above Character.
- **Thumbnail size S / M / L** for the reference tiles, remembered with the sheet.
- The **Add Media** tile no longer inflates before an image reports its aspect.

## Models

Six files for both engines, four of them an H3 install already has.

| What | File | Folder | Link |
|---|---|---|---|
| **Image model** | `minimax_h3_image_pruned_int8_convrot.safetensors` (21 GB, wired in the example) or `minimax_h3_image_pruned_w4a8.safetensors` (12.5 GB) | `models/diffusion_models/` | [Comfy-Org/MiniMax-H3-Image](https://huggingface.co/Comfy-Org/MiniMax-H3-Image/tree/main/diffusion_models) / [MiniMaxAI/MiniMax-H3-Image](https://huggingface.co/MiniMaxAI/MiniMax-H3-Image) |
| **Image VAE** | `minimax_h3_image_vae_fp16.safetensors` (1.2 GB) | `models/vae/` | [Comfy-Org/MiniMax-H3-Image · vae](https://huggingface.co/Comfy-Org/MiniMax-H3-Image/tree/main/vae) |
| Video model *(optional)* | `10Eros_Max_8stepTurbo_v1.0_hybrid-int8_HQ.safetensors` (23 GB), or `dasiwa_minimax_h3_ref2va_..._turbo_int8...` (21 GB, wired in the example) | `models/diffusion_models/` | [TenStrip/10Eros-Max](https://huggingface.co/TenStrip/10Eros-Max/tree/main) / [Comfy-Org/MiniMax-H3](https://huggingface.co/Comfy-Org/MiniMax-H3/tree/main/diffusion_models) |
| Video VAE | `minimax_h3_video_vae_fp16.safetensors` (5.2 GB) | `models/vae/` | [Comfy-Org/MiniMax-H3 · vae](https://huggingface.co/Comfy-Org/MiniMax-H3/tree/main/vae) |
| Audio VAE | `minimax_h3_audio_vae_fp32.safetensors` (600 MB) | `models/vae/` | same repo |
| **Text encoder** | `qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors` (what the example wires) | `models/text_encoders/` | [Comfy-Org/MiniMax-H3 · text_encoders](https://huggingface.co/Comfy-Org/MiniMax-H3/tree/main/text_encoders), `CLIPLoader` type **minimax** |
| Text encoder *(alternative)* | `qwen3vl_32b_heretic_minimax_h3_nvfp4.safetensors`, the same encoder abliterated | `models/text_encoders/` | [sakamakismile/Qwen3-VL-32B-Heretic-MiniMax-H3-NVFP4](https://huggingface.co/sakamakismile/Qwen3-VL-32B-Heretic-MiniMax-H3-NVFP4) |

The **image engine is the cheapest way in**: two files on top of the text encoder, and no audio VAE.
Needs **ComfyUI 0.45 or newer**, the first release with `MiniMaxH3ImageConditioning`.

## Upgrading from 2.x

- **Existing workflows keep the engine they recorded.** A 2.x file still opens and renders video
  until you flip the chip. Nothing in the payload was removed.
- Switching one to Image needs `image_vae` wired; the node says so instead of failing obscurely.
- The two old example workflows are replaced by **one**:
  `5tar5ystem MMH3 Character Sheet + RefMod Builder v3.0.json`, with both checkpoints wired and the
  export node appended.
- The engine and the medium are also on the main tab of the panel now. Hard refresh (Ctrl+Shift+R)
  after updating, since panel modules are cache-busted by build tag.

## Under the hood

- **757 tests** (was 726): the image engine's graph in both modes, the model guard,
  `resolve_engine_model`, the medium presets, the outfit sentence and its report note, the light
  clause, socket order and labels, the panel build tag, and the v3 example workflow.
- The video engine's graph is unchanged apart from the payload's `"engine": "video"`.
- Nothing extra required: the renders use **ComfyUI core MiniMax H3 nodes** only.

**Licence**: this pack is GPL-3.0. The **MiniMax-H3-Image weights carry their own community
licence**, and written authorisation from MiniMax is required above 1M USD annual revenue or when
hosting it for third parties.
