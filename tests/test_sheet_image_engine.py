# ComfyUI-H3-Character-Sheet - the image engine (MiniMax-H3-Image).
# Distributed under GNU GPL v3.0. See repository LICENSE.

"""MiniMax-H3-Image as the sheet's second renderer.

What these tests pin is the contract the engine has to keep: a one-pass sheet rendered as ONE
still by ``MiniMaxH3ImageConditioning`` (no sigma shift, no video or audio nodes), the checkpoint's
own recipe (6 steps, CFG 1, euler/simple), a canvas inside the model's own 4-16 MP window, and a
prompt that still describes every panel while leaving out the audio blocks the image model cannot
draw. The video engine's own graph is pinned by ``test_sheet_one_pass`` and must stay untouched.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from comfy_execution.graph_utils import GraphBuilder

from h3cs import one_pass as op
from h3cs import sheet_spec as ss
from h3cs.nodes import sheet as sheet_node
from h3cs.planner import grid_payload, reference_plan

from tests.test_sheet_one_pass import (
    ALLOWED_ONE_PASS_TYPES,
    _autogrow_prefix,
    _declared_inputs,
    _installed_node_classes,
    _payload,
    _spec,
)

#: The image engine adds exactly one core node to the one-pass vocabulary.
IMAGE_TYPES = ALLOWED_ONE_PASS_TYPES | {"MiniMaxH3ImageConditioning"}


def _image_spec(**overrides) -> ss.SheetSpec:
    render = {"engine": "image"}
    render.update(overrides.pop("render", {}))
    return _spec(render=render, **overrides)


def _build_image(graph: GraphBuilder, spec: ss.SheetSpec, *, model: Any = "MODEL", **kwargs):
    plan = op.one_pass_plan(spec)
    outputs = sheet_node.build_one_pass_graph(
        graph,
        model=model,
        clip="CLIP",
        video_vae="VVAE",
        audio_vae="AVAE",
        plan=plan,
        refs=reference_plan(spec),
        payload=grid_payload(spec, name="image sheet"),
        name="image sheet",
        engine="image",
        image_vae="IVAE",
        **kwargs,
    )
    return plan, outputs


# --------------------------------------------------------------------------- #
# the render: one still, the checkpoint's recipe, no video plumbing
# --------------------------------------------------------------------------- #
def test_the_image_engine_is_one_still_from_one_conditioning_node():
    spec = _image_spec()
    graph = GraphBuilder()
    plan, outputs = _build_image(graph, spec)
    assert len(outputs) == 4, "the same four outputs the video engine hands over"
    assert plan["frames"] == 1 and plan["sheetFrame"] == 0, "a still, not a 5-frame clip"

    built = graph.finalize()
    types = [node["class_type"] for node in built.values()]
    assert set(types) <= IMAGE_TYPES, sorted(set(types) - IMAGE_TYPES)
    assert types.count("MiniMaxH3ImageConditioning") == 1
    for absent in (
        "MiniMaxH3ReferenceToVideo",
        "MiniMaxH3SigmaShift",
        "LoadVideo",
        "GetVideoComponents",
        "LoadAudio",
        "VAEDecodeAudio",
    ):
        assert absent not in types, f"{absent} has no meaning for the image engine"

    conditioning = next(
        node for node in built.values() if node["class_type"] == "MiniMaxH3ImageConditioning"
    )
    assert conditioning["inputs"]["prompt"] == plan["prompt"]
    assert conditioning["inputs"]["width"] == plan["width"]
    assert conditioning["inputs"]["height"] == plan["height"]
    assert conditioning["inputs"]["vae"] == "IVAE", "the image VAE anchors the reference latents"
    assert "length" not in conditioning["inputs"], "the image node takes no frame count"
    assert conditioning["inputs"]["images.image_0"][0] in {
        nid for nid, node in built.items() if node["class_type"] == "LoadImage"
    }

    sampler = next(node for node in built.values() if node["class_type"] == "KSamplerSelect")
    assert sampler["inputs"]["sampler_name"] == "euler"
    sigmas = next(node for node in built.values() if node["class_type"] == "BasicScheduler")
    assert sigmas["inputs"]["steps"] == sheet_node.IMAGE_STEPS == 6
    assert sigmas["inputs"]["scheduler"] == "simple"
    decode = next(node for node in built.values() if node["class_type"] == "VAEDecode")
    assert decode["inputs"]["vae"] == "IVAE"


def test_the_video_engine_is_left_exactly_as_it_was():
    spec = _spec()
    graph = GraphBuilder()
    plan = op.one_pass_plan(spec)
    sheet_node.build_one_pass_graph(
        graph,
        model="MODEL",
        clip="CLIP",
        video_vae="VVAE",
        audio_vae="AVAE",
        plan=plan,
        refs=reference_plan(spec),
        payload=grid_payload(spec, name="video sheet"),
        name="video sheet",
    )
    types = [node["class_type"] for node in graph.finalize().values()]
    assert "MiniMaxH3ReferenceToVideo" in types and "MiniMaxH3SigmaShift" in types
    assert "MiniMaxH3ImageConditioning" not in types, "video stays the default engine"
    assert plan["frames"] == 5


def test_the_image_graph_wires_inputs_the_installed_node_actually_declares():
    """A typo in ``images.image_N`` would only surface after a model load, so check the schema."""
    mapping = _installed_node_classes()
    if "MiniMaxH3ImageConditioning" not in mapping:
        pytest.skip("this ComfyUI is older than 0.45 (no MiniMaxH3ImageConditioning)")
    graph = GraphBuilder()
    _build_image(graph, _image_spec())
    node = next(
        item for item in graph.finalize().values()
        if item["class_type"] == "MiniMaxH3ImageConditioning"
    )
    declared = _declared_inputs(mapping["MiniMaxH3ImageConditioning"])
    group, _, child = "images", None, None
    for name in node["inputs"]:
        if name in declared:
            continue
        group, _, child = name.partition(".")
        entry = declared.get(group)
        assert entry is not None, f"MiniMaxH3ImageConditioning has no input {name!r}"
        prefix = _autogrow_prefix(entry)
        assert child and prefix and child.startswith(prefix), (
            f"images children start with {prefix!r}, not {child!r}"
        )


# --------------------------------------------------------------------------- #
# the canvas: H3-Image's own 4-16 MP window
# --------------------------------------------------------------------------- #
def test_the_canvas_stays_inside_h3_image_s_working_window():
    small = op.one_pass_plan(
        _image_spec(sheet={"layout": "hero-left", "aspect": "3:2", "shortEdge": 1088})
    )
    assert small["width"] * small["height"] >= op.IMAGE_MIN_PIXELS
    assert small["width"] % ss.ONE_PASS_ALIGN == 0
    assert small["height"] % ss.ONE_PASS_ALIGN == 0
    assert abs((small["width"] / small["height"]) - 1.5) < 0.02, "the aspect is preserved"

    huge = op.one_pass_plan(
        _image_spec(sheet={"layout": "hero-left", "aspect": "3:2", "shortEdge": 4096})
    )
    assert huge["width"] * huge["height"] <= op.IMAGE_NATIVE_PIXELS * 1.05
    assert abs((huge["width"] / huge["height"]) - 1.5) < 0.02


# --------------------------------------------------------------------------- #
# the prompt: every panel, no audio branch, pictures only
# --------------------------------------------------------------------------- #
def test_the_image_prompt_keeps_the_panels_and_drops_the_video_blocks():
    plan = op.one_pass_plan(_image_spec())
    prompt = plan["prompt"]
    assert "subject_definitions:" in prompt
    assert "detailed_description:" in prompt
    assert prompt.count("- Panel ") == len(plan["panels"])
    assert "overall_soundscape:" not in prompt, "the image model has no audio branch"
    assert "non_diegetic_music:" not in prompt
    assert "unchanged to the last frame" not in prompt, "there are no frames to hold still"
    assert "one still image" in prompt


def test_the_image_prompt_never_names_a_reference_it_cannot_send():
    spec = _image_spec(
        refs={
            "pictures": [
                {"imageFile": "face.png", "role": "face and hair"},
                {"imageFile": "body.png", "role": "body and clothing"},
            ],
            "videos": [{"videoFile": "cloth.mp4", "role": "clothing"}],
            "audios": [{"audioFile": "voice.wav", "role": "voice"}],
        }
    )
    plan = op.one_pass_plan(spec)
    prompt = plan["prompt"]
    assert "<Picture 1>" in prompt and "<Picture 2>" in prompt
    assert "<Video 1>" not in prompt
    assert "<Audio 1>" not in prompt
    assert any("video/audio reference" in line for line in plan["warnings"])
    assert any("6 steps" in line for line in plan["notes"])


# --------------------------------------------------------------------------- #
# references: the image model takes more pictures than the video node
# --------------------------------------------------------------------------- #
def test_the_image_engine_accepts_more_pictures_than_the_video_node():
    pictures = [{"imageFile": f"p{i}.png", "role": "body"} for i in range(12)]
    image = ss.parse_sheet_spec(_payload(refs={"pictures": pictures}, render={"engine": "image"}))
    video = ss.parse_sheet_spec(_payload(refs={"pictures": pictures}))
    assert len(image.pictures) == 12 and len(reference_plan(image)["pictures"]) == 12
    assert len(video.pictures) == ss.MAX_PICTURES == 9
    assert len(reference_plan(video)["pictures"]) == 9


# --------------------------------------------------------------------------- #
# the node's own guard rails
# --------------------------------------------------------------------------- #
def test_the_engine_widget_reaches_the_expansion():
    """The widget has to beat the payload, and the sink has to receive the engine it ran with."""
    payload = _payload(render={"engine": "video"})
    out = sheet_node.MiniMaxH3CharacterSheet.execute(
        model="MODEL",
        video_vae="VVAE",
        audio_vae="AVAE",
        clip="CLIP",
        image_vae="IVAE",
        sheet_data=json.dumps(payload),
        output_name="image sheet",
        engine="image",
        single_pass=True,
    )
    built = getattr(out, "expand")
    types = [node["class_type"] for node in built.values()]
    assert "MiniMaxH3ImageConditioning" in types
    assert "MiniMaxH3ReferenceToVideo" not in types, "the widget wins over the payload"

    sink = next(node for node in built.values() if node["class_type"] == "H3SheetOnePassSink")
    sent = json.loads(sink["inputs"]["sheet_data"])
    assert sent["render"]["engine"] == "image", "the sink slices with the engine it ran with"
    assert any("6 steps" in line for line in sent["notes"]), sent["notes"]


def test_the_model_class_is_read_for_each_engine():
    def patcher(name: str):
        model_cls = type(name, (), {})
        return type("Patcher", (), {"model": model_cls()})()

    assert sheet_node.engine_of_model(patcher("MiniMaxH3Image")) == ss.ENGINE_IMAGE
    assert sheet_node.engine_of_model(patcher("MiniMaxH3")) == ss.ENGINE_VIDEO
    assert sheet_node.engine_of_model("MODEL") == "", "an unknown model is not second-guessed"


def test_an_image_checkpoint_on_the_video_engine_is_refused():
    """The crash this prevents: the video graph handing a packed AV latent to the image model."""
    model_cls = type("MiniMaxH3Image", (), {})
    patcher = type("Patcher", (), {"model": model_cls()})()
    with pytest.raises(ValueError, match="MiniMax-H3-Image"):
        sheet_node.MiniMaxH3CharacterSheet.execute(
            model=patcher,
            video_vae="VVAE",
            audio_vae="AVAE",
            clip="CLIP",
            image_vae="IVAE",
            engine="video",
            single_pass=True,
        )


def test_a_video_checkpoint_on_the_image_engine_is_refused():
    model_cls = type("MiniMaxH3", (), {})
    patcher = type("Patcher", (), {"model": model_cls()})()
    with pytest.raises(ValueError, match="video model"):
        sheet_node.MiniMaxH3CharacterSheet.execute(
            model=patcher,
            video_vae="VVAE",
            audio_vae="AVAE",
            clip="CLIP",
            image_vae="IVAE",
            engine="image",
            single_pass=True,
        )


def test_the_image_engine_renders_one_still_per_cell():
    """Per-cell image mode: one still per cell, still no clips/audio/continuation."""
    payload = _payload()
    cells = len(ss.parse_sheet_spec(payload).enabled_cells)
    out = sheet_node.MiniMaxH3CharacterSheet.execute(
        model="MODEL",
        video_vae="VVAE",
        audio_vae="AVAE",
        clip="CLIP",
        image_vae="IVAE",
        sheet_data=json.dumps(payload),
        output_name="image sheet",
        engine="image",
        single_pass=False,
    )
    built = getattr(out, "expand")
    types = [node["class_type"] for node in built.values()]
    assert types.count("MiniMaxH3ImageConditioning") == cells, "one conditioning node per cell"
    assert types.count("H3SheetCellSink") == cells
    assert types.count("H3SheetOrderGate") == cells
    assert "H3SheetGrid" in types, "the cells are composited exactly like the video per-cell pass"
    for absent in (
        "MiniMaxH3ReferenceToVideo",
        "MiniMaxH3SigmaShift",
        "LoadVideo",
        "GetVideoComponents",
        "VAEDecodeAudio",
        "CreateVideo",
        "SaveVideo",
    ):
        assert absent not in types, f"{absent} has no meaning for a still per cell"

    assert {n["inputs"]["sampler_name"] for n in built.values()
            if n["class_type"] == "KSamplerSelect"} == {"euler"}
    assert {n["inputs"]["steps"] for n in built.values()
            if n["class_type"] == "BasicScheduler"} == {sheet_node.IMAGE_STEPS}
    assert {n["inputs"]["vae"] for n in built.values()
            if n["class_type"] == "VAEDecode"} == {"IVAE"}

    sink = next(node for node in built.values() if node["class_type"] == "H3SheetCellSink")
    sent = json.loads(sink["inputs"]["sheet_data"])
    assert sent["render"]["singlePass"] is False
    assert any("each cell is ONE still" in line for line in sent["notes"]), sent["notes"]


def test_the_image_engine_cell_prompts_only_name_pictures():
    """A video/audio tag the conditioning node cannot wire would renumber the pictures."""
    payload = _payload(
        refs={
            "pictures": [{"imageFile": "face.png", "role": "face and hair"}],
            "videos": [{"videoFile": "cloth.mp4", "role": "clothing"}],
            "audios": [{"audioFile": "voice.wav", "role": "voice"}],
        }
    )
    out = sheet_node.MiniMaxH3CharacterSheet.execute(
        model="MODEL",
        video_vae="VVAE",
        audio_vae="AVAE",
        clip="CLIP",
        image_vae="IVAE",
        sheet_data=json.dumps(payload),
        output_name="image sheet",
        engine="image",
        single_pass=False,
    )
    built = getattr(out, "expand")
    assert "LoadVideo" not in [n["class_type"] for n in built.values()]
    assert "LoadAudio" not in [n["class_type"] for n in built.values()]

    conditionings = [n for n in built.values() if n["class_type"] == "MiniMaxH3ImageConditioning"]
    prompts = " ".join(n["inputs"]["prompt"] for n in conditionings)
    assert "<Picture 1>" in prompts
    assert "<Video 1>" not in prompts and "<Audio 1>" not in prompts
    for node in conditionings:
        wired = [name for name in node["inputs"] if name.startswith("images.")]
        assert wired == ["images.image_0"], "only the one picture is wired"

    sink = next(node for node in built.values() if node["class_type"] == "H3SheetCellSink")
    sent = json.loads(sink["inputs"]["sheet_data"])
    assert any("video/audio reference" in warning for warning in sent["warnings"]), sent["warnings"]


def test_the_image_engine_needs_its_own_vae():
    with pytest.raises(ValueError, match="image_vae"):
        sheet_node.MiniMaxH3CharacterSheet.execute(
            model="MODEL",
            video_vae="VVAE",
            audio_vae="AVAE",
            clip="CLIP",
            image_vae=None,
            engine="image",
            single_pass=True,
        )


# --------------------------------------------------------------------------- #
# the panel's live stream: the still is streamed too (approximately)
# --------------------------------------------------------------------------- #
def test_the_image_sheet_streams_its_step_into_the_panel():
    """The same wrapper as the video path, marked ``still`` so the latent is pooled first."""
    from h3cs import preview_stream as ps
    from tests.test_preview_stream import _StubModel

    if ps.comfy is None:
        pytest.skip("no ComfyUI on the path")
    model = _StubModel()
    graph = GraphBuilder()
    _build_image(graph, _image_spec(), model=model, live_preview=True, node_id=12)

    built = graph.finalize()
    models = [value for node in built.values() for value in node["inputs"].values()
              if isinstance(value, _StubModel)]
    assert models, "the model must reach the graph"
    key = (ps.comfy.patcher_extension.WrappersMP.OUTER_SAMPLE, ps.STREAM_KEY)
    wrapper = models[0].wrappers.get(key)
    assert isinstance(wrapper, ps._SheetPreviewWrapper), "the image render must reach the panel"
    assert wrapper.still is True and wrapper.stream is True
    assert wrapper.whole_sheet is True, "one sampler call is the whole sheet"


def test_a_still_latent_is_pooled_before_it_is_decoded():
    """A full-size still would cost seconds per step at the CPU decoders; a video cell fits."""
    torch = pytest.importorskip("torch")
    from h3cs import preview_stream as ps

    big = torch.zeros(1, 24, 1, 204, 296)  # a 3264x4736 one-pass sheet
    pooled = ps._pool_still_latent(big)
    assert pooled.shape[:3] == (1, 24, 1) and pooled.shape[3:] != big.shape[3:]
    assert max(pooled.shape[3:]) * 16 <= ps.PREVIEW_STILL_SIDE, pooled.shape

    small = torch.zeros(1, 24, 1, 24, 32)  # already preview sized
    assert ps._pool_still_latent(small) is small


# --------------------------------------------------------------------------- #
# the medium: the one line the image engine cannot infer
# --------------------------------------------------------------------------- #
def test_the_image_prompt_names_the_medium_and_the_video_prompt_does_not():
    """The video model's medium is its own prior; H3-Image takes it from the prompt."""
    spec = _image_spec()
    graph = GraphBuilder()
    _build_image(graph, spec)
    image_prompt = next(
        node["inputs"]["prompt"] for node in graph.finalize().values()
        if node["class_type"] == "MiniMaxH3ImageConditioning"
    )
    default_medium = ss.IMAGE_MEDIUMS[ss.DEFAULT_IMAGE_MEDIUM_KIND]
    assert default_medium in image_prompt
    assert image_prompt.index(default_medium) < image_prompt.index("subject_definitions"), (
        "the medium is stated before the prompt describes what is in the picture"
    )
    assert ss.IMAGE_MEDIUMS["none"] == "", "one preset is 'say nothing'"

    video = _spec()  # the video engine, same sheet
    graph = GraphBuilder()
    sheet_node.build_one_pass_graph(
        graph,
        model="MODEL", clip="CLIP", video_vae="VVAE", audio_vae="AVAE",
        plan=op.one_pass_plan(video), refs=reference_plan(video),
        payload=grid_payload(video, name="video sheet"), name="video sheet",
        engine="video",
    )
    video_prompt = next(
        node["inputs"]["prompt"] for node in graph.finalize().values()
        if node["class_type"] == "MiniMaxH3ReferenceToVideo"
    )
    assert default_medium not in video_prompt, "the video engine is never told its own medium"


def test_an_empty_medium_says_nothing_and_is_reported():
    spec = _image_spec()
    spec.render.image_medium = ""
    graph = GraphBuilder()
    _build_image(graph, spec)
    prompt = next(
        node["inputs"]["prompt"] for node in graph.finalize().values()
        if node["class_type"] == "MiniMaxH3ImageConditioning"
    )
    assert "photorealistic" not in prompt
    assert ss.medium_clause(spec) == ""


def test_the_medium_round_trips_and_defaults_for_an_old_payload():
    spec = _image_spec()
    spec.render.image_medium = "A charcoal drawing on textured paper."
    assert spec.to_dict()["render"]["imageMedium"] == "A charcoal drawing on textured paper."

    old = _payload(render={"engine": "image"})  # a payload written before the field existed
    default_medium = ss.IMAGE_MEDIUMS[ss.DEFAULT_IMAGE_MEDIUM_KIND]
    assert ss.parse_sheet_spec(old).render.image_medium == default_medium
    blank = _payload(render={"engine": "image", "imageMedium": "   "})
    assert ss.parse_sheet_spec(blank).render.image_medium == "", "blank means 'let it choose'"

    # three shapes of value all have to keep working
    assert ss.parse_sheet_spec(_payload(render={"engine": "image", "imageMedium": "anime"})).render.image_medium == ss.IMAGE_MEDIUMS["anime"]
    assert ss.parse_sheet_spec(_payload(render={"engine": "image", "imageMedium": "Oil on linen."})).render.image_medium == "Oil on linen."
    sentence = ss.IMAGE_MEDIUMS["photo"]  # what older payloads carry: the sentence itself
    assert ss.parse_sheet_spec(_payload(render={"engine": "image", "imageMedium": sentence})).render.image_medium == sentence


def test_the_medium_is_a_widget_after_the_engine():
    schema = sheet_node.MiniMaxH3CharacterSheet.INPUT_TYPES()["required"]
    names = list(schema)
    assert "image_medium" in names
    assert names.index("image_medium") == names.index("engine") + 1, (
        "appended last: a saved workflow's positional widgets_values must stay aligned"
    )
    assert schema["image_medium"][0] == "STRING"
    assert schema["image_medium"][1]["default"] == ss.IMAGE_MEDIUMS[ss.DEFAULT_IMAGE_MEDIUM_KIND]
    assert schema["image_medium"][1]["multiline"] is True


def test_the_cell_prompt_names_the_medium_too():
    spec = _image_spec()
    cell = next(cell for cell in spec.cells if cell.enabled)
    default_medium = ss.IMAGE_MEDIUMS[ss.DEFAULT_IMAGE_MEDIUM_KIND]
    assert default_medium in ss.build_cell_prompt(spec, cell)
    spec.render.engine = ss.ENGINE_VIDEO
    assert default_medium not in ss.build_cell_prompt(spec, cell)


def test_the_medium_is_a_dropdown_of_named_media_with_a_free_text_box():
    """The knob says what it needs: a pick of presets over the sentence, and a text box behind."""
    from h3cs import knobs

    entry = next(knob for knob in knobs.knob_list() if knob["name"] == "image_medium")
    assert entry["kind"] == "medium"
    assert [preset["name"] for preset in entry["presets"]] == list(ss.IMAGE_MEDIUMS)
    assert {"match", "photo", "anime", "pixel", "none"} <= {p["name"] for p in entry["presets"]}
    for preset in entry["presets"]:
        assert preset["text"] == ss.IMAGE_MEDIUMS[preset["name"]], preset["name"]
    assert entry["presets"][0]["label"] == "Match the reference"


# --------------------------------------------------------------------------- #
# the outfit: the one thing a role-less reference used to leave unsaid
# --------------------------------------------------------------------------- #
def _roleless_spec(**render):
    """One photo dropped in with no role - what most sheets actually start as."""
    payload = {
        "name": "outfit",
        "refs": {"pictures": [{"imageFile": "who.jpg", "role": "", "enabled": True}]},
        "cells": [{"id": view, "view": view} for view in ("face", "portrait", "front", "profile", "back")],
        "render": render,
    }
    return ss.parse_sheet_spec(payload)


def test_a_role_less_reference_still_pins_the_outfit():
    """Without this sentence a per-cell image-engine sheet invented clothes in every cell.

    Measured: five cells of one photo came back in five outfits - a black top, lace lingerie,
    black trousers, jeans and a bare back - while the hair stayed put, because the hair has an
    unconditional "does not change with the camera" sentence and the outfit had none at all.
    """
    spec = _roleless_spec(engine="image", singlePass=False)
    for view in ("face", "back", "front"):
        cell = next(cell for cell in spec.cells if cell.view == view)
        refs = ss.cell_references(spec, cell)
        prompt = ss.build_cell_prompt(spec, cell, refs=refs)
        assert "Wear the same clothes as <Picture 1>" in prompt, view
        assert "nothing added, removed, opened, shortened or swapped" in prompt, view
    # the head-only and from-behind framings say out loud what they frame
    face = next(cell for cell in spec.cells if cell.view == "face")
    assert "not bare skin" in ss.build_cell_prompt(spec, face, refs=ss.cell_references(spec, face))


def test_the_one_pass_sheet_pins_the_outfit_once():
    spec = _roleless_spec(engine="image", singlePass=True)
    graph = GraphBuilder()
    _build_image(graph, spec)
    prompt = next(
        node["inputs"]["prompt"] for node in graph.finalize().values()
        if node["class_type"] == "MiniMaxH3ImageConditioning"
    )
    assert prompt.count("Wear the same clothes as <Picture 1>") == 1, "once, in retention_analysis"
    assert "not bare skin" not in prompt, (
        "the sheet shows every panel, so no panel's crop is the whole story"
    )


def test_the_report_says_when_nothing_specifies_the_outfit():
    """A role-less reference cannot dress a full-body panel; say so instead of blaming the model."""
    from h3cs.nodes import sheet as node

    spec = _roleless_spec(engine="image", singlePass=True)
    note = ss.missing_outfit_note(spec)
    assert "no reference names the clothing" in note

    payload = _payload(render={"engine": "image"})
    payload["refs"] = {"pictures": [{"imageFile": "who.jpg", "role": "face and hair"}]}
    assert ss.missing_outfit_note(ss.parse_sheet_spec(payload)), "a face-only role is the same gap"

    payload["refs"] = {"pictures": [{"imageFile": "who.jpg", "role": "body and clothes"}]}
    assert ss.missing_outfit_note(ss.parse_sheet_spec(payload)) == "", (
        "a picture that names the outfit closes the gap"
    )
    assert node.missing_outfit_note is ss.missing_outfit_note


def test_the_image_engine_is_the_default_renderer():
    """3.0: a sheet is drawn by the still model unless the node says otherwise."""
    from h3cs.nodes import sheet as node

    schema = node.MiniMaxH3CharacterSheet.INPUT_TYPES()["required"]["engine"]
    assert ss.DEFAULT_ENGINE == ss.ENGINE_IMAGE
    assert schema[1]["default"] == ss.ENGINE_IMAGE
    # a payload with no engine at all follows the default too
    assert ss.parse_sheet_spec({"cells": [{"id": "c", "view": "front"}]}).render.engine == ss.ENGINE_IMAGE
    # and the video engine is still offered, not removed
    assert set(schema[1]["options"]) == {ss.ENGINE_IMAGE, ss.ENGINE_VIDEO}


def test_cartoon_and_cgi_are_mediums_of_their_own():
    """Both are named media with their own sentence, not aliases of anime or of the 3D render."""
    assert ss.IMAGE_MEDIUMS["cartoon"] and ss.IMAGE_MEDIUMS["cgi"]
    assert ss.IMAGE_MEDIUM_LABELS["cartoon"] == "Cartoon"
    assert ss.IMAGE_MEDIUM_LABELS["cgi"] == "CGI"
    for name in ("cartoon", "cgi", "anime", "render3d"):
        others = [text for other, text in ss.IMAGE_MEDIUMS.items() if other != name]
        assert ss.IMAGE_MEDIUMS[name] not in others, name
    assert "outlines" in ss.IMAGE_MEDIUMS["cartoon"]
    assert "CGI" in ss.IMAGE_MEDIUMS["cgi"]
    assert ss.resolve_image_medium("Cartoon") == ss.IMAGE_MEDIUMS["cartoon"], "labels resolve too"
    assert ss.resolve_image_medium("cgi") == ss.IMAGE_MEDIUMS["cgi"]


# --------------------------------------------------------------------------- #
# two checkpoints, one node: the engine picks the socket
# --------------------------------------------------------------------------- #
def _fake_model(kind: str):
    """A MODEL whose ComfyUI class name is what engine_of_model reads."""
    class Inner:
        pass

    Inner.__name__ = "MiniMaxH3Image" if kind == "image" else "MiniMaxH3"

    class Wrapper:
        model = Inner()

    return Wrapper


def test_both_model_sockets_are_resolved_by_the_engine():
    from h3cs.nodes import sheet as node

    video, image = _fake_model("video"), _fake_model("image")
    assert node.resolve_engine_model(video, image, "image")[0] is image
    assert node.resolve_engine_model(video, image, "video")[0] is video
    # one socket only: both engines fall back to it
    assert node.resolve_engine_model(video, None, "video")[0] is video
    assert node.resolve_engine_model(video, None, "image")[0] is video, (
        "the guard, not the resolver, reports a missing image checkpoint"
    )
    # wired the wrong way round: the right class is used anyway, and said so
    picked, note = node.resolve_engine_model(image, video, "video")
    assert picked is video and note
    picked, note = node.resolve_engine_model(image, video, "image")
    assert picked is image
    # an unknown class (a stub) is taken at face value
    assert node.resolve_engine_model("MODEL", None, "image")[0] == "MODEL"


def test_the_node_offers_a_second_model_socket():
    schema = sheet_node.MiniMaxH3CharacterSheet.INPUT_TYPES()
    assert "image_model" in schema["optional"]
    assert schema["optional"]["image_model"][0] == "MODEL"


def test_the_light_is_stated_once_and_points_the_same_way_in_both_passes():
    """A per-cell sheet is one render per cell: without a stated direction each panel picks its
    own, and a sheet whose light flips between panels is worse reference data than a flat one."""
    spec = _image_spec()
    cell = next(cell for cell in spec.cells if cell.enabled)
    assert ss.LIGHT_CLAUSE in ss.build_cell_prompt(spec, cell)
    graph = GraphBuilder()
    _build_image(graph, spec)
    prompt = next(
        node["inputs"]["prompt"] for node in graph.finalize().values()
        if node["class_type"] == "MiniMaxH3ImageConditioning"
    )
    assert ss.LIGHT_CLAUSE in prompt
    assert prompt.count(ss.LIGHT_CLAUSE) == 1, "stated once, not per panel"
    # the two halves of the request are both there: a shaped face, a clean backdrop
    assert "soft key" in ss.LIGHT_CLAUSE and "no cast shadow on the backdrop" in ss.LIGHT_CLAUSE


def test_the_sockets_are_ordered_image_first_then_video():
    """The pair reads as "this is what the switch picks between": image on top, video under it.

    All six sockets are optional for exactly this reason - ComfyUI draws required inputs before
    optional ones, so no amount of reordering puts an optional socket above a required one.
    """
    schema = sheet_node.MiniMaxH3CharacterSheet.define_schema()
    sockets = [item.id for item in schema.inputs
               if item.io_type in ("MODEL", "VAE", "CLIP")]
    assert sockets == ["image_model", "model", "video_vae", "audio_vae", "clip", "image_vae"], sockets


def test_an_unwired_socket_says_what_to_wire():
    """What the old required flag enforced, now with a sentence that names the socket."""
    base = dict(video_vae="VVAE", audio_vae="AVAE", clip="CLIP", image_vae="IVAE")
    with pytest.raises(ValueError, match="Wire a miniMax checkpoint"):
        sheet_node.MiniMaxH3CharacterSheet.execute(sheet_data="{}", **base)
    with pytest.raises(ValueError, match="'clip'"):
        sheet_node.MiniMaxH3CharacterSheet.execute(
            model="MODEL", video_vae="VVAE", audio_vae="AVAE", image_vae="IVAE",
        )
    with pytest.raises(ValueError, match="'video_vae'"):
        sheet_node.MiniMaxH3CharacterSheet.execute(
            model="MODEL", clip="CLIP", audio_vae="AVAE", engine="video",
        )
