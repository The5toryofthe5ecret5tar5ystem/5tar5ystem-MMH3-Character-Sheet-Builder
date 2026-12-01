# 5tar5ystem MMH3 Character Sheet + RefMod Builder v3.0

**MiniMax-H3-Image now draws the character sheets.** One ~16 MP image per render, 6 steps, up to 16
reference pictures, and a prompt that pins the outfit, the light and which side of the body you are
looking at. The H3 video model is still in the node, one switch away, for clips, generated audio and
video references.

This is a ComfyUI custom-node pack: one node, a panel, and a sheet of consistent character views out
the other end. No other custom node pack is required. Renders use ComfyUI core MiniMax H3 nodes only.

---

## Why v3 exists

The old engine rendered a 22-frame clip per cell and picked one frame. It worked, but every panel
was a ~1 MP image upscaled into the sheet, and asking for a still from a video model meant writing
video language into the prompt ("the sheet is already complete in the first frame and stays
unchanged to the last frame").

v3 renders stills with a still model. Same character, same reference, same prompts, both engines:

![Video engine vs image engine, full sheet](images/v3 ElfGirl Comparison.png)

![Video engine vs image engine, face detail](images/v3 ElfGirl Comparison-closeup.png)

Skin texture, hair strands and eye detail survive without upscaling. Layouts are followed more
closely because the model was asked for an image, not a frame.

---

## Speed: 10+ minutes down to 110 seconds

The same per-cell 4K character sheet, on the same RTX 5090:

| | Video engine | Image engine |
|---|---|---|
| A standard per-cell 4K sheet | **over 10 minutes** | **110 seconds** |

Five cells of 22 frames at ~25 steps became five stills at 6 steps. Same sheet, same reference,
sharper panels. In practice that is the difference between setting a render going and coming back
later, and trying another prompt while you are still looking at the first result.

---

## What you get

**Both engines, one node.** Wire the image checkpoint to `image_model` and the video one to `model`,
and the Video / Image chips in the panel header decide which renders. Swapping engines means
clicking a chip, not re-wiring a graph.

**The engine that fits the job:**

| | H3 video engine | H3-Image engine |
|---|---|---|
| Output | 22-frame clip per cell + generated audio | one still per cell, or the whole sheet in one pass |
| Sampling | ~25 steps over 22 frames | 6 steps over 1 frame |
| Panel size | ~1 MP, sheet composited at 4K | 4 to 16 MP native, stated in the report |
| References | 9 pictures, 3 videos, 3 audios | 16 pictures |
| Extra | clips, audio, latent continuation, video refs | layout control, detail, speed |
| Best for | likeness-critical sheets, motion, voice | final sheets, layout, iteration |

**A medium dropdown that means something.** H3-Image takes the style from the prompt, and a prompt
that says "character sheet" with no medium named comes back as concept art. Pick *Photograph*,
*Cinematic film still*, *CGI*, *3D render*, *Cartoon*, *Anime*, *Comic book*, *Painting*,
*Watercolour*, *Pixel art*, *Match the reference* or *None*, or type your own sentence into the box.
Default is Photograph, the setting that held both likeness and outfit on a real reference.

**References with roles.** Each picture gets a free-text role ("face and hair", "body and clothes"),
and the prompt tells the model which picture owns which attribute. Face blur handles the reference
that must not lend a face: auto by role, or paint the area by hand.

**A cell matrix.** 22 views (face, portrait, three quarter, full body front, both sides, back, 45
degree views, high and low angle, over the shoulder, hands, feet, eyes, mouth and more), 13 poses
and 20 expressions including the in-betweens a video spends most of its frames in. Tick what you
want and every cell prompt is generated from the vocabulary.

**A sheet, and every panel of it.** One composited sheet plus every panel sliced out, the picked
stills, and each cell's own render. Re-picking a frame and recompositing costs no GPU time.

**A RefMod bundle, appearance and voice.** The `H3 Sheet -> RefMod` node turns the sheet into a
no-training reference adapter that loads with `Load H3 RefMods`.

**Live preview while it renders.** The panel's LIVE strip shows each sampling step as it happens,
on both engines, decoded on the CPU so it never competes with the sampler.

---

## What v3 fixed

- **The outfit.** With a reference whose role was left empty, no outfit sentence was emitted at
  all, and five per-cell renders of one photo came back in five outfits, a bare-shouldered face
  close-up and a topless back view, while the hair stayed consistent. The clothing clause is
  unconditional now, cropped panels are told the collar and shoulders are the reference's clothes,
  and the report says when nothing in the run specifies an outfit.
- **The light.** One soft key from the same side in every panel, detail kept in the shadow, no cast
  shadow on the backdrop. A per-cell sheet is one render per cell, so without a stated direction
  each panel picked its own.
- **The poses.** No pose names a camera direction any more, floor poses say what touches the floor,
  and the reach-at-camera pose has a side and back variant.
- **The views.** Both sides now exist as their own framings, so a turnaround cannot come back twice
  from the same side.
- **The guard.** Wiring the image checkpoint to the video engine used to die inside the sampler as
  `IndexError: tuple index out of range`. It is now a sentence that names the socket and the file.

---

## Models you will need

Six files for both engines, four of them an H3 install already has.

| What | File | Folder |
|---|---|---|
| Image model | `minimax_h3_image_pruned_int8_convrot.safetensors` (21 GB) or `minimax_h3_image_pruned_w4a8.safetensors` (12.5 GB) | `models/diffusion_models/` |
| Image VAE | `minimax_h3_image_vae_fp16.safetensors` (1.2 GB) | `models/vae/` |
| Video model | `10Eros_Max_8stepTurbo_v1.0_hybrid-int8_HQ.safetensors` (23 GB) | `models/diffusion_models/` |
| Video VAE | `minimax_h3_video_vae_fp16.safetensors` (5.2 GB) | `models/vae/` |
| Audio VAE | `minimax_h3_audio_vae_fp32.safetensors` (600 MB) | `models/vae/` |
| Text encoder | `qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors` | `models/text_encoders/` |

Links:

- Image models: https://huggingface.co/Comfy-Org/MiniMax-H3-Image/tree/main/diffusion_models
  - 21 GB int8: https://huggingface.co/Comfy-Org/MiniMax-H3-Image/blob/main/diffusion_models/minimax_h3_image_pruned_int8_convrot.safetensors
  - 12.5 GB w4a8: https://huggingface.co/Comfy-Org/MiniMax-H3-Image/blob/main/diffusion_models/minimax_h3_image_pruned_w4a8.safetensors
  - original BF16: https://huggingface.co/MiniMaxAI/MiniMax-H3-Image
- Image VAE: https://huggingface.co/Comfy-Org/MiniMax-H3-Image/tree/main/vae
- Video model, 10Eros Max: https://huggingface.co/TenStrip/10Eros-Max/tree/main
- Video VAE and Audio VAE: https://huggingface.co/Comfy-Org/MiniMax-H3/tree/main/vae
- Text encoder (what the example wires): https://huggingface.co/Comfy-Org/MiniMax-H3/tree/main/text_encoders
- Text encoder, Heretic alternative: https://huggingface.co/sakamakismile/Qwen3-VL-32B-Heretic-MiniMax-H3-NVFP4
- Face detector, optional: https://huggingface.co/Bingsu/adetailer/tree/main

The image engine is the cheapest way in: two files on top of the text encoder, and no audio VAE.
Needs ComfyUI 0.45 or newer.

---

## Install

1. Drop this folder into `ComfyUI/custom_nodes/` (ComfyUI-H3-Character-Sheet), or install it with
   ComfyUI-Manager from the zip.
2. Put the model files in the folders above.
3. Restart ComfyUI and reload the page.
4. Open `example_workflows/5tar5ystem MMH3 Character Sheet + RefMod Builder v3.0.json`: both
   checkpoints wired, the export node appended, one queue renders the sheet and writes the RefMod.
5. Drop a picture on the References box, name its role, tick the views, press Build cells, then
   Render.

The in-node **Help** tab carries the full guide and checks your model files against the running
install, so a missing VAE shows up as a red line instead of a failed queue.

---

## Upgrading

Existing workflows keep the engine they recorded, so a 2.x file still opens and renders video until
you flip the chip. Switching one to Image needs `image_vae` wired, and the node will say so. The two
old example workflows are replaced by one file with both checkpoints wired.

Hard refresh (Ctrl+Shift+R) after updating, since the panel module is cache-busted by build tag.

---

## Notes

- **Licence**: this pack is GPL-3.0. MiniMax-H3-Image weights carry their own community licence, and
  written authorisation from MiniMax is required above 1M USD annual revenue or when hosting the
  model for third parties.
- **Identity**: H3-Image holds a face well but has no identity lock; for likeness-critical work the
  video engine (or a character-swap LoRA) is still the safer renderer. Give the image engine a
  full-body reference where you can, since a head-and-shoulders photo cannot dress the full-body
  panels.
- **Tests**: 757 tests, run against ComfyUI 0.46.

Repo, issues and the full guide:
https://github.com/The5toryofthe5ecret5tar5ystem/5tar5ystem-MMH3-Character-Sheet-Builder
