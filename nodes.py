# Geekatplay Studio - Vladimir Chopine - geekatplay.com
import json
import os
import re
from pathlib import Path

import torch

import comfy.model_management
import comfy.model_state
import folder_paths
import node_helpers
from comfy_api.latest import io
from comfy_extras.nodes_textgen import _generate_text

from .packager import (
    AUTO_TEMPLATE_NAME,
    IMAGE_MODELS,
    BRIEF_FIELDS,
    DEFAULT_TEMPLATES_PATH,
    MAX_REFERENCE_IMAGES,
    PLATFORM_KEYS,
    build_asset_prompts,
    build_brief_request,
    build_campaign_plan,
    build_pe_prompt_and_system,
    build_reference_pack,
    build_scenes_request,
    build_vlm_copy_prompt,
    clean_seller_prompt,
    decode_json_at,
    export_marketing_package,
    format_plan_summary,
    format_vendor_specs_table,
    get_template_names,
    load_platforms_registry,
    load_reference_images_from_subfolder,
    parse_ai_brief,
    parse_ai_scenes,
    resolve_brief,
    resolve_platforms_file,
    synthesize_copy_bundle,
)

CATEGORY = "Geekatplay Studio/Marketing Packager"
REFS_TYPE = io.Custom("SENSENOVA_REFS")
RESIZE_MODES = [
    "smart_center_crop (fill exact frame)",
    "contain_with_pad (preserve full image, zero crop)",
]
BLANK_FIELD_TOOLTIP = "Blank = taken from your prompt. Type here to set it yourself, or - for none."
MISSING = object()


def _prompt_opens_thinking(clip, tokens) -> bool:
    """Qwen3.5 starts the reply inside <think>, SenseNova and Gemma decide for themselves (same check as TextGenerateV2)."""
    ids = next(iter(tokens.values()))
    if not isinstance(ids[-1], int):
        ids = [t[0] for t in ids[-1] if isinstance(t, tuple) and isinstance(t[0], int)]
    return clip.decode(ids[-4:]).rstrip().endswith("<think>")


def _run_llm(cls, *, clip, prompt: str, system_prompt: str, reference_pack, max_length: int, temperature: float, seed: int, thinking: bool = False) -> str:
    refs = list(reference_pack.get("tensors") or []) if isinstance(reference_pack, dict) else []
    state = comfy.model_state.ModelState()
    comfy.model_management.register_ephemeral_model(state)
    tokens = clip.tokenize(
        prompt,
        images=refs,
        skip_template=False,
        min_length=1,
        thinking=thinking,
        system_prompt=system_prompt or "",
    )
    node_id = cls.hidden.unique_id if cls.hidden is not None else None
    raw = _generate_text(
        clip,
        tokens,
        node_id,
        do_sample=True,
        max_length=max_length,
        temperature=temperature,
        top_k=40,
        top_p=0.95,
        min_p=0.02,
        repetition_penalty=1.05,
        presence_penalty=0.5,
        seed=seed,
        mtp=True,
        state=state,
    )
    _, sep, answer = raw.partition("</think>")
    if sep:
        text = answer.strip()
    elif raw.lstrip().startswith("<think>") or (thinking and _prompt_opens_thinking(clip, tokens)):
        text = ""  # reasoning ran into max_length, there is no answer to use
    else:
        text = raw.strip()
    # Without thinking, Qwen3.5 PE often reviews its finished prompt out loud in a new paragraph ("Wait — the rule says ...")
    text = re.split(r"\n\s*\n(?:Wait|Let me|Output only)\b", text, maxsplit=1)[0]
    # ... and sometimes wraps it in the JSON form it was trained on: {"prompt": "...", "type": ...}
    wrapped = re.match(r'\{\s*"prompt"\s*:\s*(?=")', text)
    if wrapped:
        text = decode_json_at(text, wrapped.end()) or ""
    return text


def _allowed_registry_roots() -> list[str]:
    roots: list[str] = []
    for getter in (folder_paths.get_input_directory, folder_paths.get_user_directory):
        try:
            path = getter()
            if path:
                roots.append(path)
        except Exception:
            pass
    return roots


class SenseNovaVendorSelector(io.ComfyNode):
    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="SenseNovaVendorSelector",
            display_name="Geekatplay Target Vendors & Media Pack Selector",
            category=CATEGORY,
            description=(
                "Select which marketplaces and social media channels to package. Every checked vendor automatically "
                "generates, resizes, scales, and exports its exact verified pixel dimensions, aspect ratios, DPI, "
                "and listing copy. By Geekatplay Studio — Vladimir Chopine."
            ),
            search_aliases=[
                "geekatplay",
                "vendor selector",
                "media packaging",
                "marketplace checkboxes",
                "shopify",
                "social media",
                "instagram",
                "facebook",
                "etsy",
                "gumroad",
                "ebay",
                "printify",
                "printful",
                "cafepress",
                "book cover",
            ],
            inputs=[
                io.Boolean.Input(
                    "shopify",
                    display_name="Shopify Storefront (3 · 1:1 2048px, 16:9, 16:10)",
                    default=True,
                    tooltip="Hero Square 2048x2048 (1:1), Lifestyle 2048x1152 (16:9), Collection Banner 1600x1000 (16:10).",
                ),
                io.Boolean.Input(
                    "social_media",
                    display_name="Social Media — IG/FB/Reels/Pin (5 · 4:5, 9:16, 1:1, 1.91:1, 2:3)",
                    default=True,
                    tooltip="Instagram 4:5 (1080x1350), Reels/Story 9:16 (1080x1920), Square 1:1 (1080x1080), Facebook 1200x630, Pinterest 1000x1500 — designer typography ON IMAGE.",
                ),
                io.Boolean.Input(
                    "etsy",
                    display_name="Etsy Marketplace (4 · 6:5 2400px, 1:1, 4:1 banner, icon)",
                    default=False,
                    tooltip="Listing Main 2400x2000 (60% square safe), Detail 2000x2000, Shop Banner 1600x400, Shop Icon 500x500 + 13 SEO tags.",
                ),
                io.Boolean.Input(
                    "gumroad",
                    display_name="Gumroad Digital / Creator (3 · 16:9 1280px, 1:1 1200px)",
                    default=False,
                    tooltip="Cover Hero 1280x720 (text), Discover Thumb 1200x1200, Feature Preview 1280x720 (text).",
                ),
                io.Boolean.Input(
                    "ebay",
                    display_name="eBay Listing & Store (4 · 1:1 1600px, 4.4:1 billboard)",
                    default=False,
                    tooltip="Clean Studio Gallery 1600x1600, Angle Detail 1600x1600, Store Billboard 1280x290 (text), Promo 640x640.",
                ),
                io.Boolean.Input(
                    "printify",
                    display_name="Printify POD (3 · 1:1 2048px, 4:5 3200x4000 @300DPI)",
                    default=False,
                    tooltip="Mockup Square 2048x2048, Lifestyle 2048x2048, 300 DPI Print Art 3200x4000 (4:5).",
                ),
                io.Boolean.Input(
                    "printful",
                    display_name="Printful POD (3 · 1:1 2048px, 9:16 Reels, 3000px @300DPI)",
                    default=False,
                    tooltip="Store Mockup 2048x2048, 9:16 Social Promo 1440x2560 (text), 300 DPI Square Print 3000x3000.",
                ),
                io.Boolean.Input(
                    "cafepress",
                    display_name="CafePress POD (3 · 1:1 2000px, 2:3 3600px, 7:11 @300DPI)",
                    default=False,
                    tooltip="300 DPI Apparel 2000x2000, Full-Bleed Poster 2400x3600 (text), Bleed-Safe Sticker/Card 1400x2200.",
                ),
                io.Boolean.Input(
                    "book_cover",
                    display_name="Book & Media Cover (2 · 1:1.6 1600x2560, 16:9 1920x1080)",
                    default=False,
                    tooltip="eBook Cover 1600x2560 @300DPI (text), 3D Promo Banner 1920x1080 (text).",
                ),
                io.Int.Input(
                    "images_per_pack",
                    display_name="Demo Images Per Pack (0 = Vendor Default · 1-12 = Exact Count)",
                    default=0,
                    min=0,
                    max=12,
                    tooltip="0 uses each checked vendor's native slot count. Set 1-12 to generate an exact number of varied demo images per selected vendor pack (safe on 24GB VRAM).",
                ),
                io.Combo.Input(
                    "resize_mode",
                    display_name="Aspect Ratio Resize Mode",
                    options=RESIZE_MODES,
                    default=RESIZE_MODES[0],
                    tooltip="Choose how generated images fit exact vendor pixel dimensions: smart center-crop fills the exact aspect ratio; contain_with_pad preserves 100% of the frame with a clean studio margin.",
                ),
            ],
            outputs=[
                io.String.Output(display_name="vendor_selection", tooltip="Selected vendors, images_per_pack & resize mode JSON for Geekatplay Product Brief."),
                io.String.Output(display_name="selected_specs_table", tooltip="Live summary of exact export pixel dimensions, aspect ratios, and DPI."),
            ],
        )

    @classmethod
    def execute(
        cls,
        *,
        shopify: bool,
        social_media: bool,
        etsy: bool,
        gumroad: bool,
        ebay: bool,
        printify: bool,
        printful: bool,
        cafepress: bool,
        book_cover: bool,
        images_per_pack: int,
        resize_mode: str,
    ) -> io.NodeOutput:
        toggles = {
            "shopify": shopify,
            "social_media": social_media,
            "etsy": etsy,
            "gumroad": gumroad,
            "ebay": ebay,
            "printify": printify,
            "printful": printful,
            "cafepress": cafepress,
            "book_cover": book_cover,
        }
        selected = [key for key in PLATFORM_KEYS if toggles.get(key)]
        if not selected:
            raise ValueError("Select at least one vendor checkbox in Geekatplay Target Vendors & Media Pack Selector.")
        registry = load_platforms_registry()
        payload = {
            "selected_platforms": selected,
            "images_per_pack": int(images_per_pack),
            "resize_mode": resize_mode,
        }
        table = format_vendor_specs_table(registry, selected, resize_mode=resize_mode, images_per_pack=images_per_pack)
        return io.NodeOutput(json.dumps(payload, ensure_ascii=False), table)


class SenseNovaReferencePack(io.ComfyNode):
    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="SenseNovaReferencePack",
            display_name="Geekatplay Multi-Reference Product Pack (@image1..@image8)",
            category=CATEGORY,
            description=(
                "Collect 0 to 8 product reference photos from Geekatplay Canvas, LoadImage sockets, OR a subfolder "
                "inside ComfyUI/input/. Tags them in exact order as @image1..@image8 and applies adaptive 24GB-VRAM-safe "
                "32-aligned scaling. Leave empty for pure Text-to-Marketing mode. By Geekatplay Studio — Vladimir Chopine."
            ),
            search_aliases=["geekatplay", "multi reference", "multi image", "@image1", "product photos", "sensenova"],
            inputs=[
                io.String.Input(
                    "input_subfolder",
                    default="",
                    advanced=True,
                    tooltip="Optional subfolder inside ComfyUI/input/ (e.g. 'bracelets') to batch-load up to 8 product photos automatically.",
                ),
                io.String.Input(
                    "reference_notes",
                    multiline=True,
                    default="",
                    placeholder="@image1: front view\n@image2: close-up of the clasp",
                    advanced=True,
                    tooltip="Optional per-photo role labels so Stage #1 Prompt Enhancer understands what @image1, @image2, @image3 represent.",
                ),
                io.Autogrow.Input(
                    "images",
                    optional=True,
                    template=io.Autogrow.TemplateNames(
                        io.Image.Input("image"),
                        names=[f"image_{i}" for i in range(1, MAX_REFERENCE_IMAGES + 1)],
                        min=0,
                    ),
                    tooltip="Connect 1 to 8 outputs from Geekatplay Canvas or LoadImage in @image1..@image8 order.",
                ),
            ],
            outputs=[
                REFS_TYPE.Output(display_name="reference_pack", tooltip="Single-wire multi-reference bundle for Prompt Enhancer, Copywriter, and SenseNova Conditioning."),
                io.String.Output(display_name="reference_catalog", tooltip="JSON manifest of @image1..@imageN roles for Product Brief."),
                io.Boolean.Output(display_name="has_references", tooltip="True when 1+ product photos are loaded; False in Text-to-Marketing mode."),
                io.Int.Output(display_name="reference_count", tooltip="Number of loaded reference photos (0..8)."),
                io.Image.Output(display_name="reference_sheet", tooltip="Labeled @image1..@imageN contact preview."),
            ],
        )

    @classmethod
    def fingerprint_inputs(cls, input_subfolder: str = "", **kwargs):
        sub = (input_subfolder or "").strip()
        if not sub:
            return ""
        try:
            target = Path(folder_paths.get_input_directory()) / sub
            if target.is_dir():
                return tuple((p.name, p.stat().st_mtime_ns) for p in sorted(target.iterdir()) if p.is_file())
        except Exception:
            pass
        return float("nan")

    @classmethod
    def execute(
        cls,
        *,
        input_subfolder: str = "",
        reference_notes: str = "",
        images: io.Autogrow.Type | None = None,
    ) -> io.NodeOutput:
        connected: list[tuple[torch.Tensor, str]] = []
        if images:
            for idx in range(1, MAX_REFERENCE_IMAGES + 1):
                key = f"image_{idx}"
                tensor = images.get(key)
                if isinstance(tensor, torch.Tensor) and tensor.numel() > 0:
                    connected.append((tensor, f"socket_{key}"))

        folder_imgs: list[tuple[torch.Tensor, str]] = []
        if (input_subfolder or "").strip():
            folder_imgs = load_reference_images_from_subfolder(
                folder_paths.get_input_directory(),
                input_subfolder,
                max_images=max(0, MAX_REFERENCE_IMAGES - len(connected)),
            )

        pack = build_reference_pack(connected, folder_imgs, reference_notes=reference_notes)
        return io.NodeOutput(
            pack,
            pack["catalog_json"],
            pack["has_references"],
            pack["count"],
            pack["sheet_tensor"],
        )


class SenseNovaAttachReferences(io.ComfyNode):
    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="SenseNovaAttachReferences",
            display_name="Geekatplay Attach Multi-References (SenseNova)",
            category=CATEGORY,
            description=(
                "Attaches all 1..8 product reference photos from Geekatplay Multi-Reference Product Pack onto "
                "SenseNova U1.6 positive and negative conditioning in exact @image1..@imageN order. "
                "Passes conditioning through untouched when 0 reference images are loaded."
            ),
            search_aliases=["geekatplay", "attach references", "sensenova reference images", "@image1"],
            inputs=[
                io.Conditioning.Input("positive"),
                io.Conditioning.Input("negative"),
                REFS_TYPE.Input("reference_pack", optional=True),
            ],
            outputs=[
                io.Conditioning.Output(display_name="positive"),
                io.Conditioning.Output(display_name="negative"),
            ],
        )

    @classmethod
    def execute(cls, *, positive, negative, reference_pack=None) -> io.NodeOutput:
        refs = list(reference_pack.get("tensors") or []) if isinstance(reference_pack, dict) else []
        if not refs:
            return io.NodeOutput(positive, negative)
        positive = node_helpers.conditioning_set_values(positive, {"reference_latents": refs}, append=True)
        negative = node_helpers.conditioning_set_values(negative, {"prompt_type": "negative"})
        negative = node_helpers.conditioning_set_values(negative, {"reference_latents": refs}, append=True)
        return io.NodeOutput(positive, negative)


class SenseNovaMultimodalTextGen(io.ComfyNode):
    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="SenseNovaMultimodalTextGen",
            display_name="Geekatplay Multimodal LLM Enhancer / Copywriter",
            category=CATEGORY,
            description=(
                "Runs ComfyUI's native LLM/VLM text generator (Qwen3.5-9B PE, Qwen3-VL, Gemma4, or SenseNova U1.6 "
                "built-in CLIP) using a single reference_pack wire. Lazily skips loading the LLM when disabled."
            ),
            search_aliases=["geekatplay", "prompt enhancer", "llm", "vlm", "copywriter", "sensenova"],
            inputs=[
                io.Boolean.Input("enabled", default=True, tooltip="When OFF, lazily skips the LLM and passes fallback_text through instantly."),
                io.String.Input("prompt", force_input=True),
                io.String.Input("system_prompt", optional=True, default=""),
                io.String.Input("fallback_text", optional=True, default="", tooltip="Returned untouched when enabled is OFF."),
                io.Clip.Input("clip", optional=True, lazy=True, tooltip="ComfyUI LLM/VLM CLIP (e.g. Qwen3.5-9B PE, Gemma4, or SenseNova U1.6 CLIP)."),
                REFS_TYPE.Input("reference_pack", optional=True, lazy=True, tooltip="Single-wire multi-reference product photos (@image1..@image8)."),
                io.Int.Input("max_length", default=2048, min=64, max=16384, advanced=True),
                io.Float.Input("temperature", default=0.6, min=0.01, max=2.0, step=0.05, advanced=True),
                io.Int.Input("seed", default=42, min=0, max=0xFFFFFFFFFFFFFFFF, control_after_generate=True, advanced=True),
                io.Boolean.Input("thinking", default=False, optional=True, tooltip="Let the model reason before it answers. Needed by the Qwen3.5 PE, which rambles or returns garbage without it. Slower: use max_length 8192."),
            ],
            outputs=[
                io.String.Output(display_name="text"),
            ],
            hidden=[io.Hidden.unique_id],
        )

    @classmethod
    def check_lazy_status(cls, enabled, clip=MISSING, reference_pack=MISSING, **kwargs):
        if not enabled:
            return []
        needed = []
        if clip is None:
            needed.append("clip")
        if reference_pack is None:
            needed.append("reference_pack")
        return needed

    @classmethod
    def execute(
        cls,
        *,
        enabled: bool,
        prompt: str,
        system_prompt: str = "",
        fallback_text: str = "",
        clip=None,
        reference_pack=None,
        max_length: int = 2048,
        temperature: float = 0.6,
        seed: int = 42,
        thinking: bool = False,
    ) -> io.NodeOutput:
        if not enabled:
            return io.NodeOutput(fallback_text or "")
        if clip is None:
            raise ValueError("Connect a ComfyUI CLIP/LLM (Qwen3.5-9B PE, Gemma4, or SenseNova CLIP) when enabled is ON.")

        text = _run_llm(
            cls,
            clip=clip,
            prompt=prompt,
            system_prompt=system_prompt,
            reference_pack=reference_pack,
            max_length=max_length,
            temperature=temperature,
            seed=seed,
            thinking=thinking,
        )
        return io.NodeOutput(text or fallback_text or "")


class SenseNovaPromptBrief(io.ComfyNode):
    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="SenseNovaPromptBrief",
            display_name="Geekatplay Smart Brief (Reads Your Prompt)",
            category=CATEGORY,
            description=(
                "Reads your one prompt and your photos and works out the product name, price, slogan, must-mention note, "
                "brand, description, style and the list of pictures you asked for. Connect it to the Product Brief, which "
                "uses it for every field you leave blank. By Geekatplay Studio — Vladimir Chopine."
            ),
            search_aliases=["geekatplay", "smart brief", "extract", "auto fill", "prompt reader", "sensenova"],
            inputs=[
                io.Boolean.Input(
                    "enabled",
                    display_name="Read My Prompt (OFF = Only What I Type)",
                    default=True,
                    tooltip="ON: blank brief fields are filled from your prompt and photos. OFF: skips the AI, only typed fields and the template are used.",
                ),
                io.String.Input("prompt", optional=True, force_input=True, tooltip="Your prompt, e.g. from Geekatplay Canvas."),
                io.Clip.Input("clip", optional=True, lazy=True, tooltip="SenseNova U1.6 CLIP (or another ComfyUI VLM)."),
                REFS_TYPE.Input("reference_pack", optional=True, tooltip="Product photos, so the AI can name and describe what it sees."),
                io.Int.Input("max_length", default=1600, min=256, max=16384, optional=True, advanced=True),
                io.Int.Input("seed", default=42, min=0, max=0xFFFFFFFFFFFFFFFF, control_after_generate=True, optional=True, advanced=True, tooltip="Change it to get another reading of the same prompt."),
            ],
            outputs=[io.String.Output(display_name="ai_brief")],
            hidden=[io.Hidden.unique_id],
        )

    @classmethod
    def check_lazy_status(cls, enabled, prompt=None, clip=MISSING, reference_pack=None, **kwargs):
        has_input = bool(clean_seller_prompt(prompt)) or bool(reference_pack and reference_pack["count"])
        return ["clip"] if enabled and has_input and clip is None else []

    @classmethod
    def execute(cls, *, enabled: bool, prompt: str = "", clip=None, reference_pack=None, max_length: int = 1600, seed: int = 42) -> io.NodeOutput:
        notes = clean_seller_prompt(prompt)
        ref_count = reference_pack["count"] if reference_pack else 0
        if not enabled or not (notes or ref_count):
            return io.NodeOutput("")
        if clip is None:
            raise ValueError("Connect the SenseNova CLIP to Smart Brief, or turn off Read My Prompt.")

        def ask(request: str, system_prompt: str, refs) -> str:
            return _run_llm(cls, clip=clip, prompt=request, system_prompt=system_prompt, reference_pack=refs, max_length=max_length, temperature=0.3, seed=seed)

        brief = parse_ai_brief(ask(*build_brief_request(notes, ref_count), reference_pack), notes)
        if brief and notes:
            brief["scenes"] = parse_ai_scenes(ask(*build_scenes_request(notes, brief.get("product_name", "")), None))
        return io.NodeOutput(json.dumps(brief, ensure_ascii=False) if brief else "")


class SenseNovaPlatformSelector(io.ComfyNode):
    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="SenseNovaPlatformSelector",
            display_name="Geekatplay Product Brief & Prompt Template Console",
            category=CATEGORY,
            description=(
                "Every field is optional: blank ones are filled from your prompt by Smart Brief, then from the template. "
                "Anything you type wins. Also holds the Draft Turbo, Prompt Enhancer and Copywriter switches. "
                "By Geekatplay Studio — Vladimir Chopine."
            ),
            search_aliases=["geekatplay", "product brief", "prompt templates", "campaign console", "marketing packager", "sensenova"],
            inputs=[
                io.Combo.Input(
                    "prompt_template",
                    display_name="Product Type / Template",
                    options=[AUTO_TEMPLATE_NAME, *get_template_names()],
                    default=AUTO_TEMPLATE_NAME,
                    tooltip=(
                        "Auto picks the type that matches your prompt and photos. Pick one yourself to use its look and, "
                        "when you wrote no prompt, its ready-made product text and staging."
                    ),
                ),
                io.String.Input(
                    "product_name",
                    display_name="Product Name",
                    default="",
                    tooltip="Headline on text ads. " + BLANK_FIELD_TOOLTIP,
                ),
                io.String.Input(
                    "item_price",
                    display_name="Price",
                    default="",
                    tooltip="Price badge on text ads and the price in listings. " + BLANK_FIELD_TOOLTIP,
                ),
                io.String.Input(
                    "tagline_or_offer",
                    display_name="Slogan / Offer",
                    default="",
                    tooltip="Second line on text ads, e.g. a slogan or free shipping. " + BLANK_FIELD_TOOLTIP,
                ),
                io.String.Input(
                    "must_mention",
                    display_name="Must Mention",
                    default="",
                    tooltip="What buyers must know, e.g. 'STL download only, not a physical item'. Small line on text ads and always in the listing text. " + BLANK_FIELD_TOOLTIP,
                ),
                io.String.Input(
                    "brand_name",
                    display_name="Brand",
                    default="",
                    tooltip="Brand credit on ads and in listings. " + BLANK_FIELD_TOOLTIP,
                ),
                io.Boolean.Input(
                    "draft_turbo_mode",
                    display_name="Draft Turbo Mode (ON: 8-Step LoRA · OFF: 50-Step + Self-Correction)",
                    default=True,
                    tooltip="SenseNova only. ON: 8-step Turbo LoRA (CFG 1.0), single-pass previews. OFF: 50-step Quality (CFG 4.0) + Native Self-Correction on text-bearing ads & covers.",
                ),
                io.Boolean.Input(
                    "enable_prompt_enhancer",
                    display_name="Stage #1 Prompt Enhancer (LLM Rewrite per Image)",
                    default=True,
                    tooltip="Writes a detailed SenseNova prompt for every image from your brief and photos. OFF is faster.",
                ),
                io.Boolean.Input(
                    "ai_copywriter_enabled",
                    display_name="AI Copywriter (Listings + Social Captions)",
                    default=True,
                    tooltip="ON: SenseNova VLM writes tailored titles, bullets, descriptions & hashtags. OFF: Instant structured templates.",
                ),
                io.Int.Input(
                    "base_seed",
                    display_name="Base Seed",
                    default=42,
                    min=0,
                    max=0xFFFFFFFFFFFFFFFF,
                    control_after_generate=True,
                    tooltip="Base deterministic seed; each asset slot increments by its slot index.",
                ),
                io.String.Input("vendor_selection", force_input=True, tooltip="Connect from Geekatplay Target Vendors & Media Pack Selector."),
                io.String.Input("ai_brief", optional=True, force_input=True, tooltip="Connect from Geekatplay Smart Brief. Fills every field you leave blank."),
                io.String.Input("reference_catalog", optional=True, force_input=True, tooltip="Connect from Geekatplay Multi-Reference Product Pack."),
                io.Boolean.Input("has_references", optional=True, force_input=True, tooltip="Connect from Geekatplay Multi-Reference Product Pack."),
                io.String.Input("canvas_prompt", optional=True, force_input=True, tooltip="Compiled prompt from Geekatplay Canvas."),
                io.String.Input("canvas_brief", optional=True, force_input=True, tooltip="Used only when canvas_prompt is not connected: the compiled canvas prompt already contains the pinned notes."),
                io.String.Input(
                    "product_description",
                    display_name="Product Description",
                    multiline=True,
                    default="",
                    placeholder="Product description (blank = from your prompt or template)",
                    optional=True,
                    advanced=True,
                    tooltip="What the buyer gets. " + BLANK_FIELD_TOOLTIP,
                ),
                io.String.Input(
                    "visual_style",
                    display_name="Visual Style & Lighting",
                    multiline=True,
                    default="",
                    placeholder="Visual style and lighting (blank = from your prompt or template)",
                    optional=True,
                    advanced=True,
                    tooltip="Shared look of all images. " + BLANK_FIELD_TOOLTIP,
                ),
                io.String.Input(
                    "output_folder_name",
                    display_name="Output Folder & ZIP Name",
                    default="",
                    optional=True,
                    advanced=True,
                    tooltip="Subfolder under ComfyUI/output/. Blank uses the product name.",
                ),
                io.Boolean.Input(
                    "show_price_on_image",
                    display_name="Show Price Badge on Text Ads",
                    default=True,
                    optional=True,
                    advanced=True,
                    tooltip="OFF keeps the price in the listing text only. Clean marketplace shots never show it.",
                ),
                io.Boolean.Input(
                    "use_dedicated_pe_llm",
                    display_name="Use Dedicated PE LLM (OFF = SenseNova Built-in VLM)",
                    default=True,
                    optional=True,
                    advanced=True,
                    tooltip="ON: Uses Qwen3.5-9B / Gemma4 / Qwen3-VL in Bay 3. OFF: Uses SenseNova U1.6's built-in VLM (zero extra downloads).",
                ),
                io.String.Input("creative_direction", multiline=True, default="", optional=True, advanced=True, tooltip="Your prompt when not using Geekatplay Canvas."),
                io.Combo.Input("self_correction_policy", options=["auto (production + text only)", "always off", "always on"], default="auto (production + text only)", optional=True, advanced=True),
                io.String.Input("custom_platforms_path", default="", optional=True, advanced=True),
                io.Combo.Input(
                    "image_model",
                    display_name="Image Model",
                    options=list(IMAGE_MODELS),
                    default=IMAGE_MODELS[0],
                    optional=True,
                    advanced=True,
                    tooltip="The model this workflow renders with. Sets the picture size and the labels. Ideogram 4.6 always renders in 12 steps without self-correction.",
                ),
            ],
            outputs=[
                io.String.Output(display_name="platform_plan"),
                io.String.Output(display_name="asset_tasks", is_output_list=True),
                io.Boolean.Output(display_name="use_turbo_lora"),
                io.Int.Output(display_name="steps"),
                io.Float.Output(display_name="cfg"),
                io.Boolean.Output(display_name="enable_prompt_enhancer"),
                io.Boolean.Output(display_name="use_dedicated_pe_llm"),
                io.String.Output(display_name="copy_prompt"),
                io.Boolean.Output(display_name="ai_copywriter_enabled"),
                io.Boolean.Output(display_name="has_reference_image"),
                io.String.Output(display_name="plan_summary"),
            ],
            is_output_node=True,
        )

    @classmethod
    def fingerprint_inputs(cls, custom_platforms_path: str = "", **kwargs):
        try:
            path = resolve_platforms_file(custom_platforms_path, _allowed_registry_roots())
            return os.path.getmtime(path), os.path.getmtime(DEFAULT_TEMPLATES_PATH)
        except Exception:
            return float("nan")

    @classmethod
    def execute(
        cls,
        *,
        prompt_template: str,
        product_name: str,
        item_price: str,
        tagline_or_offer: str,
        must_mention: str,
        brand_name: str,
        draft_turbo_mode: bool,
        enable_prompt_enhancer: bool,
        ai_copywriter_enabled: bool,
        base_seed: int,
        vendor_selection: str,
        ai_brief: str | None = None,
        reference_catalog: str | None = None,
        has_references: bool | None = None,
        canvas_prompt: str | None = None,
        canvas_brief: str | None = None,
        product_description: str = "",
        visual_style: str = "",
        output_folder_name: str = "",
        show_price_on_image: bool = True,
        use_dedicated_pe_llm: bool = True,
        creative_direction: str = "",
        self_correction_policy: str = "auto (production + text only)",
        custom_platforms_path: str = "",
        image_model: str = IMAGE_MODELS[0],
    ) -> io.NodeOutput:
        vendors = json.loads(vendor_selection)
        selected = [k for k in vendors["selected_platforms"] if k in PLATFORM_KEYS]

        registry_path = resolve_platforms_file(custom_platforms_path, _allowed_registry_roots())
        registry = load_platforms_registry(registry_path)

        parsed_catalog = None
        if reference_catalog:
            try:
                parsed_catalog = json.loads(reference_catalog)
            except json.JSONDecodeError:
                parsed_catalog = None

        has_ref = bool(has_references) or bool(parsed_catalog and parsed_catalog.get("count", 0) > 0)

        prompt_parts = [clean_seller_prompt(canvas_prompt) or (canvas_brief or "").strip(), (creative_direction or "").strip()]
        seller_prompt = "\n\n".join(part for part in prompt_parts if part)
        ai = json.loads(ai_brief) if ai_brief else {}
        typed = {
            "product_name": product_name,
            "item_price": item_price,
            "tagline_or_offer": tagline_or_offer,
            "must_mention": must_mention,
            "brand_name": brand_name,
            "product_description": product_description,
            "visual_style": visual_style,
        }
        if prompt_template == AUTO_TEMPLATE_NAME and not (seller_prompt or ai or has_ref or any(v.strip() for v in typed.values())):
            raise ValueError("Nothing to work from yet: write what you want in the Canvas prompt, drop a photo, or pick a Product Type / Template.")
        brief = resolve_brief(
            template_name=prompt_template,
            typed=typed,
            ai_brief=ai,
            creative_direction=seller_prompt,
            show_price=show_price_on_image,
        )

        plan, tasks = build_campaign_plan(
            registry=registry,
            selected_platforms=selected,
            **brief,
            show_price_on_image=show_price_on_image,
            output_folder_name=output_folder_name,
            draft_turbo_mode=draft_turbo_mode,
            has_reference_image=has_ref,
            reference_catalog=parsed_catalog,
            base_seed=base_seed,
            self_correction_policy=self_correction_policy,
            enable_prompt_enhancer=enable_prompt_enhancer,
            use_dedicated_pe_llm=use_dedicated_pe_llm,
            resize_mode=vendors["resize_mode"],
            images_per_pack=vendors["images_per_pack"],
            image_model=image_model,
        )
        plan["ai_copywriter_enabled"] = bool(ai_copywriter_enabled)

        plan_json = json.dumps(plan, ensure_ascii=False)
        task_jsons = [json.dumps(task, ensure_ascii=False) for task in tasks]
        steps = 8 if draft_turbo_mode else 50
        cfg = 1.0 if draft_turbo_mode else 4.0
        copy_prompt = build_vlm_copy_prompt(plan)
        summary = format_plan_summary(plan)

        return io.NodeOutput(
            plan_json,
            task_jsons,
            bool(draft_turbo_mode),
            steps,
            cfg,
            bool(enable_prompt_enhancer),
            bool(use_dedicated_pe_llm),
            copy_prompt,
            bool(ai_copywriter_enabled),
            has_ref,
            summary,
            ui={"brief": [{key: plan[key] for key in (*BRIEF_FIELDS, "output_folder_name")}]},
        )


class SenseNovaAssetPromptBuilder(io.ComfyNode):
    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="SenseNovaAssetPromptBuilder",
            display_name="Geekatplay Asset Prompt Builder (SenseNova)",
            category=CATEGORY,
            description=(
                "Adapts @image1..@image8 references and the user's creative brief for one marketplace slot. "
                "Emits Stage #1 LLM Prompt Enhancer inputs, direct fallback prompt, 32-aligned ~4MP resolution, "
                "seed, and smart Self-Correction flag."
            ),
            search_aliases=["geekatplay", "prompt builder", "prompt enhancer", "sensenova", "marketing"],
            inputs=[
                io.String.Input("asset_task", force_input=True),
            ],
            outputs=[
                io.String.Output(display_name="pe_request"),
                io.String.Output(display_name="pe_system_prompt"),
                io.String.Output(display_name="fallback_positive_prompt"),
                io.String.Output(display_name="negative_prompt"),
                io.Int.Output(display_name="gen_width"),
                io.Int.Output(display_name="gen_height"),
                io.Boolean.Output(display_name="use_self_correction"),
                io.Int.Output(display_name="asset_seed"),
                io.String.Output(display_name="asset_label"),
            ],
        )

    @classmethod
    def execute(cls, *, asset_task: str) -> io.NodeOutput:
        task = json.loads(asset_task)
        pe_request, pe_system = build_pe_prompt_and_system(task)
        fallback_pos, negative = build_asset_prompts(task)
        label = (
            f"{task['platform']}/{task['slot_name']} "
            f"(gen {task['gen_width']}x{task['gen_height']} -> export {task['export_width']}x{task['export_height']})"
        )
        return io.NodeOutput(
            pe_request,
            pe_system,
            fallback_pos,
            negative,
            int(task["gen_width"]),
            int(task["gen_height"]),
            bool(task["use_self_correction"]),
            int(task["seed"]),
            label,
        )


class SenseNovaSelectFinalImage(io.ComfyNode):
    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="SenseNovaSelectFinalImage",
            display_name="Geekatplay Select Final Pass (SenseNova)",
            category=CATEGORY,
            description="Extracts the final refined image from SenseNova Interleave Decode's self-correction image list.",
            search_aliases=["geekatplay", "final pass", "self correction", "sensenova"],
            is_input_list=True,
            inputs=[io.Image.Input("images")],
            outputs=[io.Image.Output(display_name="image")],
        )

    @classmethod
    def execute(cls, *, images: list[torch.Tensor]) -> io.NodeOutput:
        valid = [img for img in images if isinstance(img, torch.Tensor) and img.numel() > 0]
        if not valid:
            raise ValueError("SenseNova Interleave Decode produced no images to select.")
        final_img = valid[-1]
        if final_img.ndim == 3:
            final_img = final_img.unsqueeze(0)
        elif final_img.shape[0] > 1:
            final_img = final_img[-1:].clone()
        return io.NodeOutput(final_img)


class SenseNovaCopyGenerator(io.ComfyNode):
    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="SenseNovaCopyGenerator",
            display_name="Geekatplay Marketplace Copywriter (SenseNova)",
            category=CATEGORY,
            description="Formats platform-compliant SEO Titles, 5 Feature Bullets / Social Hooks, Descriptions / Captions, and Tags / Hashtags.",
            search_aliases=["geekatplay", "copywriter", "seo", "listing copy", "social captions", "sensenova"],
            inputs=[
                io.String.Input("platform_plan", force_input=True),
                io.String.Input("ai_copy_text", optional=True, force_input=True),
            ],
            outputs=[
                io.String.Output(display_name="copy_bundle_json"),
                io.String.Output(display_name="copy_preview_md"),
            ],
        )

    @classmethod
    def execute(cls, *, platform_plan: str, ai_copy_text: str | None = None) -> io.NodeOutput:
        plan = json.loads(platform_plan)
        bundle, preview_md = synthesize_copy_bundle(plan, ai_copy_text or "")
        return io.NodeOutput(
            json.dumps(bundle, indent=2, ensure_ascii=False),
            preview_md,
        )


class SenseNovaPackagerExporter(io.ComfyNode):
    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="SenseNovaPackagerExporter",
            display_name="Geekatplay Marketing Packager & ZIP Export",
            category=CATEGORY,
            description=(
                "Resizes and scales every generated image to exact vendor pixel specs and aspect ratios, saves "
                "listing_copy.md & listing_copy.json per vendor, renders a Geekatplay Studio contact sheet, and "
                "exports the complete upload-ready .zip bundle."
            ),
            search_aliases=["geekatplay", "zip export", "packager", "marketing", "contact sheet"],
            is_output_node=True,
            is_input_list=True,
            inputs=[
                io.Image.Input("images"),
                io.String.Input("platform_plan", force_input=True),
                io.String.Input("copy_bundle_json", force_input=True),
                io.Int.Input("jpeg_quality", default=92, min=70, max=100, advanced=True),
                io.Boolean.Input("create_zip", default=True),
                io.Boolean.Input("include_contact_sheet", default=True, advanced=True),
            ],
            outputs=[
                io.Image.Output(display_name="preview_grid"),
                io.String.Output(display_name="zip_path"),
                io.String.Output(display_name="export_report"),
                io.String.Output(display_name="saved_listing_text", tooltip="Complete saved plain-text copy (Title, Price, Offer, Bullets, Description & Tags) written to product_listing.txt & ALL_PLATFORMS_LISTING_COPY.txt."),
            ],
        )

    @classmethod
    def execute(
        cls,
        *,
        images: list[torch.Tensor],
        platform_plan: list[str],
        copy_bundle_json: list[str],
        jpeg_quality: list[int],
        create_zip: list[bool],
        include_contact_sheet: list[bool],
    ) -> io.NodeOutput:
        plan = json.loads(platform_plan[0])
        copy_bundle = json.loads(copy_bundle_json[0])
        quality = int(jpeg_quality[0])
        make_zip = bool(create_zip[0])
        save_sheet = bool(include_contact_sheet[0])

        flat_images: list[torch.Tensor] = []
        for item in images:
            if not isinstance(item, torch.Tensor) or item.numel() == 0:
                continue
            if item.ndim == 4 and item.shape[0] > 1:
                for b in range(item.shape[0]):
                    flat_images.append(item[b : b + 1])
            elif item.ndim == 3:
                flat_images.append(item.unsqueeze(0))
            else:
                flat_images.append(item)

        output_root = Path(folder_paths.get_output_directory())
        preview_grid, zip_path, report, all_listings_txt = export_marketing_package(
            output_root=output_root,
            plan=plan,
            copy_bundle=copy_bundle,
            images=flat_images,
            jpeg_quality=quality,
            create_zip=make_zip,
            include_contact_sheet=save_sheet,
        )
        return io.NodeOutput(
            preview_grid,
            zip_path,
            report,
            all_listings_txt,
        )
