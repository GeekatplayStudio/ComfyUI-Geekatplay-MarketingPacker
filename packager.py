# Geekatplay Studio - Vladimir Chopine - geekatplay.com
import io as pyio
import json
import math
import os
import re
import zipfile
from collections.abc import Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import torch
from PIL import Image, ImageDraw, ImageFont, ImageOps

PACKAGE_ROOT = Path(__file__).resolve().parent
DEFAULT_PLATFORMS_PATH = PACKAGE_ROOT / "platforms.json"
DEFAULT_TEMPLATES_PATH = PACKAGE_ROOT / "prompt_templates.json"
BRAND_AUTHOR = "Geekatplay Studio - Vladimir Chopine"
BRAND_URL = "https://geekatplay.com"
ALLOWED_FORMATS = {"PNG", "JPG", "JPEG", "WEBP"}
SUPPORTED_INPUT_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}

EXTRA_VARIATION_DIRECTIVES = (
    "Variation angle: dramatic low three-quarter studio pedestal hero with sculptural key and rim lighting.",
    "Variation angle: intimate macro craftsmanship close-up highlighting fine textures, materials, and luminous detail.",
    "Variation angle: authentic real-life lifestyle scene with natural human hand interaction and warm directional sunlight.",
    "Variation angle: curated editorial flat-lay composition with refined complementary props and clean negative space.",
    "Variation angle: moody luxury backlit showcase emphasizing glow, reflections, and rich atmospheric depth.",
    "Variation angle: crisp elevated 45-degree storefront showcase with balanced shadows and high visual clarity.",
)

PLATFORM_KEYS = (
    "shopify",
    "social_media",
    "etsy",
    "gumroad",
    "ebay",
    "printify",
    "printful",
    "cafepress",
    "book_cover",
)

# SenseNova U1.6 native resolution sweet spot (~4MP, strictly multiple of 32).
SENSENOVA_TARGET_PIXELS = 4_194_304
SENSENOVA_MIN_SIDE = 512
SENSENOVA_MAX_SIDE = 3200
SENSENOVA_STEP = 32
IMAGE_MODELS = ("SenseNova U1.6", "Ideogram 4.6")
# Ideogram 4.6 renders around 1MP, the size of its reference latents and of the Ideogram 4 template.
IDEOGRAM_TARGET_PIXELS = 1_048_576
MAX_REFERENCE_IMAGES = 8
MAX_SEED = 0xFFFFFFFFFFFFFFFF
AUTO_TEMPLATE_NAME = "Auto (Match My Prompt)"
CUSTOM_TEMPLATE_NAME = "Custom (Use My Own Inputs Below)"
BRIEF_FIELDS = ("product_name", "item_price", "tagline_or_offer", "must_mention", "brand_name", "product_description", "visual_style")

TEMPLATE_PRICE_PHRASE = re.compile(r",?\s+and price(?: badge| callout)? \[Your Price\]")
TEMPLATE_BRAND_PHRASE = re.compile(
    r",?\s+(?:created by|designed by|by|from|author credit) \[Your (?:Brand|Name)\](?: \(\[Your Brand\]\))?(?: Bakery)?"
)
# Templates close with an ad-poster clause ("...; design ad posters with serif typography and price badge $48.").
TEMPLATE_TEXT_CLAUSE = re.compile(r";[^;]*\b(?:typography|price|title)\b[^;]*$")
# Geekatplay Canvas adds these for a single picture; a campaign decides its own framing
CANVAS_LAYOUT_TEXT = re.compile(
    r"Create one single, seamless, full-frame image of a new scene\. Take only the subjects from the pictures, not their backgrounds\."
    r"|The subject of @image ?\d+ appears once, at [^.\n]*\. Keep its identity and details\."
    r"|@image ?\d+ is a reference image\."
    r"| appears once, at [^.\n]*\. Keep its identity and details(?=\.)"
)
SINGLE_SCENE_RULE = "One continuous scene with one staging of the product, never a collage, split panels or side-by-side views. Keep the product at its true real-world size next to hands, people and props."


def sanitize_slug(value: str, fallback: str = "marketing_pack") -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9._-]+", "_", (value or "").strip()).strip("._-")
    cleaned = cleaned.replace("..", "_")
    return cleaned[:80] if cleaned else fallback


def resolve_contained_path(base_dir: str | Path, *parts: str) -> Path:
    base = os.path.realpath(str(base_dir))
    target = os.path.realpath(os.path.join(base, *parts))
    if target != base and not target.startswith(base + os.sep):
        raise ValueError(f"Path escapes allowed directory: {target}")
    return Path(target)


def resolve_platforms_file(custom_path: str = "", allowed_roots: Sequence[str | Path] | None = None) -> Path:
    custom = (custom_path or "").strip()
    if not custom:
        return DEFAULT_PLATFORMS_PATH

    candidate = Path(custom)
    if not candidate.is_absolute():
        candidate = PACKAGE_ROOT / candidate
    resolved = Path(os.path.realpath(str(candidate)))

    roots = [os.path.realpath(str(PACKAGE_ROOT))]
    for root in allowed_roots or []:
        if root:
            roots.append(os.path.realpath(str(root)))

    if not any(resolved == Path(r) or str(resolved).startswith(r + os.sep) for r in roots):
        raise ValueError(
            "custom_platforms_path must reside inside the custom node folder or ComfyUI input/user directories."
        )
    if resolved.suffix.lower() != ".json":
        raise ValueError("custom_platforms_path must point to a .json file.")
    if not resolved.is_file():
        raise FileNotFoundError(f"Platforms registry not found: {resolved}")
    return resolved


def align_generation_dimensions(width: int, height: int, target_pixels: int = SENSENOVA_TARGET_PIXELS) -> tuple[int, int]:
    """Compute a 32-aligned generation resolution near target_pixels (SenseNova U1.6's ~4MP by default) preserving aspect ratio."""
    w = max(1, int(width))
    h = max(1, int(height))
    aspect = w / h

    ideal_h = math.sqrt(target_pixels / aspect)
    ideal_w = ideal_h * aspect

    scale = 1.0
    if ideal_w > SENSENOVA_MAX_SIDE:
        scale = min(scale, SENSENOVA_MAX_SIDE / ideal_w)
    if ideal_h > SENSENOVA_MAX_SIDE:
        scale = min(scale, SENSENOVA_MAX_SIDE / ideal_h)
    ideal_w *= scale
    ideal_h *= scale

    gen_w = max(SENSENOVA_MIN_SIDE, min(SENSENOVA_MAX_SIDE, int(round(ideal_w / SENSENOVA_STEP)) * SENSENOVA_STEP))
    gen_h = max(SENSENOVA_MIN_SIDE, min(SENSENOVA_MAX_SIDE, int(round(ideal_h / SENSENOVA_STEP)) * SENSENOVA_STEP))
    return gen_w, gen_h


def load_platforms_registry(path: Path | None = None) -> dict:
    registry_path = path or DEFAULT_PLATFORMS_PATH
    data = json.loads(registry_path.read_text(encoding="utf-8"))
    platforms = data.get("platforms")
    if not isinstance(platforms, dict) or not platforms:
        raise ValueError(f"Invalid platforms registry in {registry_path}: missing 'platforms' mapping.")
    for key, spec in platforms.items():
        if not isinstance(spec.get("assets"), list) or not spec["assets"]:
            raise ValueError(f"Platform '{key}' in {registry_path} has no assets defined.")
        for asset in spec["assets"]:
            fmt = str(asset.get("format", "PNG")).upper()
            if fmt not in ALLOWED_FORMATS:
                raise ValueError(f"Unsupported image format '{fmt}' in platform '{key}' slot '{asset.get('slot_name')}'.")
    return data


def load_prompt_templates(path: Path | None = None) -> dict[str, dict[str, str]]:
    templates_path = path or DEFAULT_TEMPLATES_PATH
    data = json.loads(templates_path.read_text(encoding="utf-8"))
    templates = data.get("templates")
    if not isinstance(templates, dict) or not templates:
        raise ValueError(f"Invalid prompt templates registry in {templates_path}.")
    return templates


def get_template_names(path: Path | None = None) -> list[str]:
    return list(load_prompt_templates(path).keys())


def clean_seller_prompt(text: str) -> str:
    return re.sub(r"\n\s*\n+", "\n", CANVAS_LAYOUT_TEXT.sub("", text or "")).strip()


def build_brief_request(notes: str, ref_count: int) -> tuple[str, str]:
    """Build the LLM request that turns the seller's single prompt into the campaign brief fields."""
    categories = [name for name in get_template_names() if name != CUSTOM_TEMPLATE_NAME]
    system_prompt = (
        "You read a seller's rough notes and product photos and turn them into a campaign brief. "
        "You never invent facts, prices or brand names. Reply with one JSON object and nothing else."
    )
    request = (
        f'Seller\'s notes (may contain typos):\n"""\n{notes or "(none)"}\n"""\n\n'
        + ("The attached photos show the product: look at them to name and describe it.\n\n" if ref_count else "")
        + "Return one JSON object with these keys, in this order. Always fill category, product_name, product_description and visual_style.\n"
        f'"category": the closest match, copied exactly from this list: {json.dumps(categories, ensure_ascii=False)}\n'
        '"product_name": the product\'s name as a shopper would see it, 2 to 6 words. Use the seller\'s name for it, otherwise say what the thing is in everyday words, for example Ogre Warrior Miniature. Never make up a character, model or title name.\n'
        '"item_price": the price the seller wrote, with a currency sign ("$" if none was given), otherwise "".\n'
        '"tagline_or_offer": the slogan or the deal (such as free shipping) the seller wrote for buyers, with spelling fixed, at most 8 words. "" if they wrote none. A wish for a cover, a banner or photos is not a slogan, nor is a mood or setting.\n'
        '"must_mention": the one limit buyers must know before they pay, such as download only or made to order, at most 8 words, in clear correct wording for shoppers. "" if there is none. Never the slogan, the offer or a list of pictures.\n'
        '"brand_name": the brand, shop or author name the seller wrote, otherwise "".\n'
        '"product_description": 2 or 3 plain sentences about what the buyer gets, using only the notes and photos. Nothing about pictures or design work.\n'
        '"selling_points": up to 5 short phrases with the reasons to buy that the seller gave, with spelling fixed. Nothing about pictures or design work.\n'
        '"visual_style": one sentence on mood, light and color that suits the product and the notes.'
    )
    return request, system_prompt


def build_scenes_request(notes: str, product_name: str) -> tuple[str, str]:
    """Ask for the pictures on their own: mixed into the brief request, the model drops or merges some of them."""
    system_prompt = "You plan photo shoots. You turn a client's rough notes into a list of separate pictures. Reply with one JSON array and nothing else."
    request = (
        "Example notes: show the mug from a few sides, red one and plain white one, also on a breakfast table. then grandma drinking from it in "
        "the garden and later grandma with her friends at a picnic, price 12, write that it is dishwasher safe\n"
        "Example answer: ["
        '{"people": "", "scene": "The red mug on its own, seen from the front."}, '
        '{"people": "", "scene": "The red mug on its own, seen from the side and slightly above."}, '
        '{"people": "", "scene": "The mug in plain white, with no red on it, on its own."}, '
        '{"people": "", "scene": "The red mug on a breakfast table with bread, jam and morning light."}, '
        '{"people": "a grandmother with short silver hair and a green cardigan", "scene": "A grandmother with short silver hair and a green cardigan drinks from the red mug in a garden."}, '
        '{"people": "a grandmother with short silver hair and a green cardigan, three elderly friends in summer dresses", "scene": "The grandmother with short silver hair and a green cardigan sits with her friends at a picnic, the red mug in front of her."}]\n\n'
        f'Product: {product_name}\nClient\'s notes (may contain typos):\n"""\n{notes}\n"""\n\n'
        "List every separate picture these notes ask for, in order, at most 12. Each scene is one or two sentences that fully describe that picture on its own: "
        "the product, the place, the objects and the people. One scene shows one version from one angle: for \"several angles\" write a front, a side and a back view of the main version, then one scene for each other version, such as unpainted. "
        "List nothing twice and add no pictures of your own. "
        "Never write \"multiple angles\", \"both versions\" or \"the same\". Give every person simple looks (hair, beard, clothes) and repeat those words in each scene they return in: "
        "whoever draws one picture has not seen the others. "
        "\"people\" holds only who is in that picture and their looks, \"\" when nobody is. "
        "Leave out prices, slogans and written text. If the notes ask for no particular picture, answer []."
    )
    return request, system_prompt


def parse_ai_brief(raw_text: str, notes: str) -> dict:
    """Read the brief key by key, so a reply cut off by max_length keeps its finished keys."""
    text = raw_text or ""
    brief: dict[str, Any] = {}
    for key in ("category", *BRIEF_FIELDS, "selling_points"):
        match = re.search(rf'"{key}"\s*:\s*', text)
        value = decode_json_at(text, match.end()) if match else None
        if value and isinstance(value, list if key == "selling_points" else str):
            brief[key] = value.strip() if isinstance(value, str) else value

    if brief.get("category") not in get_template_names():
        brief.pop("category", None)
    # A price, brand or slogan the seller never wrote is made up
    if not all(number in notes for number in re.findall(r"\d+(?:[.,]\d+)*", brief.get("item_price", "").removesuffix(".00"))):
        brief.pop("item_price", None)
    if brief.get("brand_name", "").lower() not in notes.lower():
        brief.pop("brand_name", None)
    slogan = re.findall(r"[a-z]{4,}", brief.get("tagline_or_offer", "").lower())
    if sum(word in notes.lower() for word in slogan) * 2 < len(slogan):
        brief.pop("tagline_or_offer", None)
    return brief


def parse_ai_scenes(raw_text: str) -> list[dict]:
    text = raw_text or ""
    found = [decode_json_at(text, match.start()) for match in re.finditer(r"\{", text)]
    return [s for s in found if s and isinstance(s.get("scene"), str) and s["scene"].strip()][:12]


def decode_json_at(text: str, position: int) -> Any:
    try:
        return json.JSONDecoder(strict=False).raw_decode(text, position)[0]
    except json.JSONDecodeError:
        return None


def resolve_brief(*, template_name: str, typed: dict[str, str], ai_brief: dict, creative_direction: str = "", show_price: bool = True) -> dict:
    """Fill every brief field from the first source that has it: what the user typed, then their prompt, then the template.

    A typed "-" means none. A price, offer, note or brand nobody gave stays blank and its template phrase is dropped.
    """
    auto = template_name == AUTO_TEMPLATE_NAME
    if auto:
        template_name = ai_brief.get("category", CUSTOM_TEMPLATE_NAME)
    tpl = load_prompt_templates().get(template_name, {})

    brief: dict[str, Any] = {}
    for key in BRIEF_FIELDS:
        value = (typed.get(key) or "").strip()
        brief[key] = "" if value == "-" else value or ai_brief.get(key, "")
    if not auto and tpl.get("visual_style") and not (typed.get("visual_style") or "").strip():
        brief["visual_style"] = tpl["visual_style"]
    for key in ("product_name", "product_description", "visual_style"):
        brief[key] = brief[key] or tpl.get(key, "")

    replacements = {
        "[Your Item]": brief["product_name"],
        "[Your Brand]": brief["brand_name"],
        "[Your Name]": brief["brand_name"],
        "[Your Price]": brief["item_price"],
        "[Your Offer]": brief["tagline_or_offer"],
    }

    def _fill(raw: str) -> str:
        out = raw
        if not brief["item_price"] or not show_price:
            out = TEMPLATE_PRICE_PHRASE.sub("", out)
        if not brief["brand_name"]:
            out = TEMPLATE_BRAND_PHRASE.sub("", out)
        for token, val in replacements.items():
            out = out.replace(token, val)
        return out.strip()

    brief["product_description"] = _fill(brief["product_description"])
    brief["visual_style"] = _fill(brief["visual_style"])
    tpl_direction = _fill(tpl.get("creative_direction", ""))
    direction = (creative_direction or "").strip()
    if ai_brief and tpl_direction:
        direction = tpl_direction  # the prompt is already split into fields and scenes
    elif direction and tpl_direction:
        direction = f"{direction}\n\nTemplate art direction:\n{tpl_direction}"
    brief["creative_direction"] = direction or tpl_direction
    brief["template_name"] = template_name
    brief["scenes"] = ai_brief.get("scenes", [])
    brief["selling_points"] = [str(p).strip() for p in ai_brief.get("selling_points", []) if str(p).strip()][:5]
    return brief


def adaptive_reference_max_side(ref_count: int) -> int:
    """Keep total visual context tokens safe on 24GB VRAM as reference count grows."""
    if ref_count <= 1:
        return 1536
    if ref_count <= 3:
        return 1024
    return 768


def prepare_reference_image_tensor(image: torch.Tensor, max_side: int = 1536) -> torch.Tensor:
    """Normalize a reference product IMAGE to 3-channel RGB, 32-aligned, <= max_side for 24GB VRAM safety."""
    sample = image[0] if image.ndim == 4 else image
    arr = sample.detach().cpu().float().clamp(0.0, 1.0).numpy()
    if arr.ndim == 2:
        arr = np.repeat(arr[:, :, None], 3, axis=2)
    elif arr.shape[2] == 4:
        alpha = arr[:, :, 3:4]
        arr = arr[:, :, :3] * alpha + (1.0 - alpha)
    elif arr.shape[2] > 3:
        arr = arr[:, :, :3]
    elif arr.shape[2] < 3:
        arr = np.repeat(arr, 3, axis=2)[:, :, :3]

    pil_img = Image.fromarray((arr * 255.0).round().astype(np.uint8), mode="RGB")
    w, h = pil_img.size
    scale = min(1.0, max_side / float(max(w, h)))
    new_w = max(SENSENOVA_STEP, int(round((w * scale) / SENSENOVA_STEP)) * SENSENOVA_STEP)
    new_h = max(SENSENOVA_STEP, int(round((h * scale) / SENSENOVA_STEP)) * SENSENOVA_STEP)
    if (new_w, new_h) != (w, h):
        pil_img = pil_img.resize((new_w, new_h), Image.Resampling.LANCZOS)

    out = np.asarray(pil_img, dtype=np.float32) / 255.0
    return torch.from_numpy(out).unsqueeze(0)


def _natural_sort_key(path: Path) -> list:
    return [int(tok) if tok.isdigit() else tok.lower() for tok in re.split(r"(\d+)", path.name)]


def load_reference_images_from_subfolder(
    input_root: str | Path,
    subfolder: str,
    max_images: int = MAX_REFERENCE_IMAGES,
) -> list[tuple[torch.Tensor, str]]:
    """Safely load up to max_images product reference photos from a subfolder inside ComfyUI/input/."""
    clean_sub = (subfolder or "").strip()
    if not clean_sub:
        return []
    target_dir = resolve_contained_path(input_root, clean_sub)
    if not target_dir.is_dir():
        raise FileNotFoundError(
            f"Reference subfolder '{clean_sub}' not found inside ComfyUI input directory ({input_root})."
        )

    files = sorted(
        (p for p in target_dir.iterdir() if p.is_file() and p.suffix.lower() in SUPPORTED_INPUT_EXTS),
        key=_natural_sort_key,
    )[:max_images]

    loaded: list[tuple[torch.Tensor, str]] = []
    for path in files:
        with Image.open(path) as raw:
            oriented = ImageOps.exif_transpose(raw).convert("RGBA")
            flat = Image.new("RGB", oriented.size, (255, 255, 255))
            flat.paste(oriented, mask=oriented.getchannel("A"))
            arr = np.asarray(flat, dtype=np.float32) / 255.0
            loaded.append((torch.from_numpy(arr).unsqueeze(0), path.name))
    return loaded


def parse_reference_notes(reference_notes: str) -> dict[int, str]:
    """Parse optional '@image1: description' lines into an index -> role mapping."""
    roles: dict[int, str] = {}
    for line in (reference_notes or "").splitlines():
        m = re.match(r"^\s*@?image\s*(\d+)\s*[:\-–—]?\s*(.+?)\s*$", line, flags=re.IGNORECASE)
        if m:
            idx = int(m.group(1))
            desc = m.group(2).strip()
            if 1 <= idx <= MAX_REFERENCE_IMAGES and desc:
                roles[idx] = desc
    return roles


def translate_at_image_tags(text: str, ref_count: int) -> str:
    """Translate Geekatplay '@image1', '@image 2', etc. into SenseNova U1.6's native 'image 1', 'image 2' format.

    With fewer photos than tags several tags share a target, so "image 1, image 1, and image 1" is collapsed.
    """
    if not text:
        return ""

    def _replace(match: re.Match) -> str:
        idx = int(match.group(1))
        if ref_count <= 0:
            return "the product"
        clamped = min(max(1, idx), ref_count)
        return f"image {clamped}"

    translated = re.sub(r"@image\s*(\d+)\b", _replace, text, flags=re.IGNORECASE)
    return re.sub(r"\b(the product|image \d+)(?:(?:,\s*(?:and\s+)?|\s+and\s+)\1\b)+", r"\1", translated)


def build_reference_sheet(images: list[torch.Tensor], labels: list[str]) -> Image.Image:
    """Render a labeled @image1..@imageN contact preview strip for the Multi-Reference node."""
    if not images:
        blank = Image.new("RGB", (640, 180), (20, 26, 34))
        draw = ImageDraw.Draw(blank)
        font = ImageFont.load_default()
        draw.text((24, 58), "GEEKATPLAY MULTI-REFERENCE PACK  |  TEXT-TO-MARKETING MODE", fill=(104, 222, 214), font=font)
        draw.text((24, 92), "No reference photos loaded. Drop photos onto Geekatplay Canvas or set input_subfolder for Image-Edit.", fill=(210, 220, 232), font=font)
        return blank

    cols = min(4, len(images))
    rows = math.ceil(len(images) / cols)
    cell_w, cell_h, cap_h, pad = 280, 240, 44, 16
    header_h = 48
    w = pad + cols * (cell_w + pad)
    h = header_h + pad + rows * (cell_h + cap_h + pad)
    sheet = Image.new("RGB", (w, h), (18, 22, 28))
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.load_default()

    draw.rectangle([0, 0, w, header_h], fill=(24, 34, 46))
    draw.rectangle([0, header_h - 2, w, header_h], fill=(56, 178, 172))
    draw.text((pad, 16), f"GEEKATPLAY REFERENCE PACK  |  {len(images)} PRODUCT PHOTO(S)  (@image1 .. @image{len(images)})", fill=(104, 222, 214), font=font)

    for idx, (tensor, label) in enumerate(zip(images, labels)):
        r, c = idx // cols, idx % cols
        x0 = pad + c * (cell_w + pad)
        y0 = header_h + pad + r * (cell_h + cap_h + pad)
        draw.rectangle([x0 - 1, y0 - 1, x0 + cell_w + 1, y0 + cell_h + cap_h + 1], fill=(26, 32, 42), outline=(56, 74, 92))
        pil = tensor_to_pil(tensor)
        thumb = ImageOps.contain(pil, (cell_w - 12, cell_h - 12), method=Image.Resampling.LANCZOS)
        sheet.paste(thumb, (x0 + (cell_w - thumb.width) // 2, y0 + (cell_h - thumb.height) // 2))
        cy = y0 + cell_h
        draw.rectangle([x0, cy, x0 + cell_w, cy + cap_h], fill=(21, 27, 36))
        draw.text((x0 + 10, cy + 8), f"@image{idx + 1}  ({pil.width}x{pil.height})", fill=(104, 222, 214), font=font)
        draw.text((x0 + 10, cy + 25), (label or "")[:36], fill=(225, 232, 240), font=font)

    return sheet


def build_reference_pack(
    connected_images: list[tuple[torch.Tensor, str]],
    folder_images: list[tuple[torch.Tensor, str]],
    reference_notes: str = "",
) -> dict:
    """Merge connected and folder product photos into an ordered, 24GB-VRAM-safe multi-reference pack."""
    combined = [*connected_images, *folder_images][:MAX_REFERENCE_IMAGES]
    max_side = adaptive_reference_max_side(len(combined))
    roles = parse_reference_notes(reference_notes)

    prepped_tensors: list[torch.Tensor] = []
    entries: list[dict] = []
    labels: list[str] = []

    for idx, (raw_tensor, source_label) in enumerate(combined, start=1):
        norm = prepare_reference_image_tensor(raw_tensor, max_side=max_side)
        role = roles.get(idx, f"product photo {idx}")
        prepped_tensors.append(norm)
        labels.append(role)
        entries.append(
            {
                "index": idx,
                "tag": f"@image{idx}",
                "sensenova_ref": f"image {idx}",
                "role": role,
                "source": source_label,
                "width": int(norm.shape[2]),
                "height": int(norm.shape[1]),
            }
        )

    catalog = {
        "count": len(entries),
        "entries": entries,
    }
    sheet = build_reference_sheet(prepped_tensors, labels)
    return {
        "tensors": prepped_tensors,
        "catalog": catalog,
        "catalog_json": json.dumps(catalog, ensure_ascii=False),
        "count": len(prepped_tensors),
        "has_references": len(prepped_tensors) > 0,
        "sheet_tensor": pil_to_tensor(sheet),
    }


def build_campaign_plan(
    *,
    registry: dict,
    selected_platforms: list[str],
    product_name: str,
    tagline_or_offer: str,
    product_description: str,
    item_price: str = "",
    show_price_on_image: bool = True,
    creative_direction: str = "",
    visual_style: str = "",
    output_folder_name: str = "marketing_pack",
    draft_turbo_mode: bool = True,
    has_reference_image: bool = False,
    reference_catalog: dict | None = None,
    base_seed: int = 42,
    brand_name: str = "Geekatplay Studio",
    self_correction_policy: str = "auto (production + text only)",
    enable_prompt_enhancer: bool = True,
    use_dedicated_pe_llm: bool = True,
    resize_mode: str = "smart_center_crop (fill exact frame)",
    images_per_pack: int = 0,
    template_name: str = CUSTOM_TEMPLATE_NAME,
    must_mention: str = "",
    selling_points: Sequence[str] = (),
    scenes: Sequence[dict] = (),
    image_model: str = IMAGE_MODELS[0],
) -> tuple[dict, list[dict]]:
    if not selected_platforms:
        raise ValueError(
            "No marketplaces selected. Enable at least one platform toggle in Geekatplay Platform Selector."
        )

    platforms_db = registry["platforms"]
    clean_name = (product_name or "Featured Product").strip()
    clean_price = (item_price or "").strip()
    clean_tagline = (tagline_or_offer or "").strip()
    clean_desc = (product_description or clean_name).strip()
    clean_direction = (creative_direction or "").strip()
    clean_style = (visual_style or "High-end editorial studio photography, crisp natural lighting").strip()
    clean_brand = (brand_name or "").strip()
    folder_slug = sanitize_slug(output_folder_name, fallback=sanitize_slug(clean_name, "marketing_pack"))
    per_pack_limit = max(0, min(12, int(images_per_pack)))

    ref_cat: dict[str, Any] = reference_catalog if isinstance(reference_catalog, dict) else {"count": 1 if has_reference_image else 0, "entries": []}
    raw_ref_count = ref_cat.get("count", 1 if has_reference_image else 0)
    ref_count = int(raw_ref_count) if isinstance(raw_ref_count, (int, float, str)) else (1 if has_reference_image else 0)
    has_refs = bool(has_reference_image or ref_count > 0)

    for pkey in selected_platforms:
        if pkey not in platforms_db:
            raise ValueError(f"Platform '{pkey}' not found in platforms.json.")
    target_counts = {pkey: per_pack_limit or len(platforms_db[pkey]["assets"]) for pkey in selected_platforms}
    if not per_pack_limit:
        # Every picture the seller asked for gets made, even when the vendors have fewer slots
        open_slots = sum(not asset.get("fixed_scene") for pkey in selected_platforms for asset in platforms_db[pkey]["assets"])
        for extra in range(len(scenes) - open_slots):
            target_counts[selected_platforms[extra % len(selected_platforms)]] += 1
    scene_uses = [0] * len(scenes)

    tasks: list[dict] = []
    selected_meta: dict[str, dict] = {}
    slot_index = 0

    for pkey in selected_platforms:
        pspec = platforms_db[pkey]
        base_assets = pspec["assets"]
        target_count = target_counts[pkey]

        selected_meta[pkey] = {
            "display_name": pspec.get("display_name", pkey.title()),
            "copy_rules": pspec.get("copy_rules", {"max_title_chars": 80, "tag_count": 12, "tone": "Professional"}),
            "asset_count": target_count,
        }
        for local_idx in range(target_count):
            asset = base_assets[local_idx % len(base_assets)]
            cycle = local_idx // len(base_assets)
            base_slot = sanitize_slug(asset["slot_name"], f"asset_{slot_index}")
            slot_name = base_slot if cycle == 0 else f"{base_slot}_v{cycle + 1}"
            variation_note = (
                EXTRA_VARIATION_DIRECTIVES[(local_idx - len(base_assets)) % len(EXTRA_VARIATION_DIRECTIVES)]
                if cycle > 0
                else ""
            )

            export_w = int(asset["export_width"])
            export_h = int(asset["export_height"])
            raw_gen_w = int(asset.get("gen_width") or 0)
            raw_gen_h = int(asset.get("gen_height") or 0)
            if image_model == "Ideogram 4.6":
                gen_w, gen_h = align_generation_dimensions(export_w, export_h, IDEOGRAM_TARGET_PIXELS)
            elif (
                raw_gen_w >= SENSENOVA_MIN_SIDE
                and raw_gen_h >= SENSENOVA_MIN_SIDE
                and raw_gen_w % SENSENOVA_STEP == 0
                and raw_gen_h % SENSENOVA_STEP == 0
            ):
                gen_w, gen_h = raw_gen_w, raw_gen_h
            else:
                gen_w, gen_h = align_generation_dimensions(export_w, export_h)

            allow_text = bool(asset.get("allow_text", False))
            if image_model == "Ideogram 4.6":
                use_sc = False
            elif self_correction_policy == "always on":
                use_sc = True
            elif self_correction_policy == "always off":
                use_sc = False
            else:
                use_sc = (not draft_turbo_mode) and allow_text

            fixed_scene = bool(asset.get("fixed_scene")) and cycle == 0
            scene = ""
            if scenes and not fixed_scene:
                # Ads lead with the pictures that have people in them, clean slots with the product on its own
                pick = min(range(len(scenes)), key=lambda i: (scene_uses[i], bool(scenes[i].get("people")) != allow_text, i))
                scene_uses[pick] += 1
                scene = scenes[pick]["scene"].strip()
                if scenes[pick].get("people"):
                    scene = f"{scene.rstrip('. ')}. People: {scenes[pick]['people']}"
                if scene_uses[pick] == 1:
                    variation_note = ""

            slot_direction = "" if scene or fixed_scene else clean_direction
            if not allow_text and template_name != CUSTOM_TEMPLATE_NAME:
                slot_direction = TEMPLATE_TEXT_CLAUSE.sub(".", clean_direction)

            base_directive = str(asset.get("style_directive", "")).strip()
            full_directive = f"{base_directive} {variation_note}".strip() if variation_note else base_directive

            task = {
                "slot_index": slot_index,
                "platform": pkey,
                "platform_display_name": pspec.get("display_name", pkey.title()),
                "slot_name": slot_name,
                "gen_width": gen_w,
                "gen_height": gen_h,
                "export_width": export_w,
                "export_height": export_h,
                "format": str(asset.get("format", "PNG")).upper(),
                "dpi": int(asset.get("dpi", 72)),
                "max_file_mb": float(asset.get("max_file_mb", 20)),
                "allow_text": allow_text,
                "use_self_correction": use_sc,
                "style_directive": full_directive,
                "safe_zone_note": str(asset.get("safe_zone_note", "")).strip(),
                "product_name": clean_name,
                "item_price": clean_price,
                "show_price_on_image": bool(show_price_on_image and clean_price),
                "tagline_or_offer": clean_tagline,
                "product_description": clean_desc,
                "must_mention": must_mention.strip(),
                "scene": scene,
                "creative_direction": slot_direction,
                "visual_style": clean_style,
                "brand_name": clean_brand,
                "has_reference_image": has_refs,
                "reference_count": ref_count,
                "reference_entries": ref_cat.get("entries", []),
                "draft_turbo_mode": bool(draft_turbo_mode),
                "enable_prompt_enhancer": bool(enable_prompt_enhancer),
                "image_model": image_model,
                "seed": (int(base_seed) + slot_index) & MAX_SEED,
            }
            tasks.append(task)
            slot_index += 1

    plan = {
        "schema_version": registry.get("schema_version", "1.0.0"),
        "studio": BRAND_AUTHOR,
        "studio_url": BRAND_URL,
        "template_name": template_name,
        "product_name": clean_name,
        "item_price": clean_price,
        "show_price_on_image": bool(show_price_on_image and clean_price),
        "tagline_or_offer": clean_tagline,
        "must_mention": must_mention.strip(),
        "selling_points": list(selling_points),
        "product_description": clean_desc,
        "creative_direction": "" if scenes else clean_direction,
        "visual_style": clean_style,
        "brand_name": clean_brand,
        "output_folder_name": folder_slug,
        "image_model": image_model,
        "draft_turbo_mode": bool(draft_turbo_mode),
        "enable_prompt_enhancer": bool(enable_prompt_enhancer),
        "use_dedicated_pe_llm": bool(use_dedicated_pe_llm),
        "has_reference_image": has_refs,
        "reference_count": ref_count,
        "reference_catalog": ref_cat,
        "self_correction_policy": self_correction_policy,
        "resize_mode": resize_mode,
        "images_per_pack": per_pack_limit,
        "base_seed": int(base_seed),
        "selected_platforms": selected_meta,
        "tasks": tasks,
    }
    return plan, tasks


def format_vendor_specs_table(
    registry: dict,
    selected_platforms: list[str],
    resize_mode: str = "smart_center_crop (fill exact frame)",
    images_per_pack: int = 0,
) -> str:
    """Format a crisp human-readable table of all checked vendors, pixel sizes, aspect ratios, and DPI."""
    if not selected_platforms:
        return "No vendors selected — enable at least one marketplace checkbox above."
    platforms_db = registry["platforms"]
    per_pack_limit = max(0, min(12, int(images_per_pack)))
    count_label = "Platform Default" if per_pack_limit == 0 else f"{per_pack_limit} demo image(s) per pack"
    total_assets = 0
    lines = [
        f"Selected Vendors ({len(selected_platforms)}) · Images/Pack: {count_label} · Resize: {resize_mode}",
        "",
    ]
    for pkey in selected_platforms:
        pspec = platforms_db.get(pkey)
        if not pspec:
            continue
        base_assets = pspec["assets"]
        target_count = len(base_assets) if per_pack_limit == 0 else per_pack_limit
        total_assets += target_count
        lines.append(f"[{pspec['display_name']}] ({target_count} asset(s))")
        for idx in range(target_count):
            a = base_assets[idx % len(base_assets)]
            cycle = idx // len(base_assets)
            sname = a["slot_name"] if cycle == 0 else f"{a['slot_name']}_v{cycle + 1}"
            ew, eh = int(a["export_width"]), int(a["export_height"])
            g = math.gcd(ew, eh)
            ratio = f"{ew // g}:{eh // g}" if (ew // g <= 25 and eh // g <= 25) else f"{ew / eh:.2f}:1"
            txt = "Designer Text + Price" if a.get("allow_text") else "Clean No-Text"
            lines.append(f"  • {sname}: {ew}x{eh} ({ratio}) · {a['format']} · {a.get('dpi', 72)} DPI · {txt}")
    lines.insert(1, f"Total Export Assets: {total_assets}")
    return "\n".join(lines)


def _format_reference_roster(task: dict) -> str:
    entries = task.get("reference_entries") or []
    if not entries:
        return ""
    lines = [f"- {e['sensenova_ref']} ({e['tag']}): {e['role']}" for e in entries]
    return "Supplied product reference images (in input order):\n" + "\n".join(lines)


def build_asset_prompts(task: dict) -> tuple[str, str]:
    """Build SenseNova U1.6 optimized fallback positive & negative prompts honoring @image1..N and quoted text rules."""
    product_name = task["product_name"]
    tagline = task.get("tagline_or_offer", "").strip()
    description = task.get("product_description", "").strip()
    creative_dir = task.get("creative_direction", "").strip()
    visual_style = task.get("visual_style", "").strip()
    brand_name = task.get("brand_name", "").strip()
    allow_text = bool(task.get("allow_text", False))
    has_ref = bool(task.get("has_reference_image", False))
    ref_count = int(task.get("reference_count", 1 if has_ref else 0))
    platform_name = task.get("platform_display_name", task["platform"])
    slot_name = task["slot_name"]
    directive = task.get("style_directive", "").strip()
    safe_zone = task.get("safe_zone_note", "").strip()

    translated_desc = translate_at_image_tags(description, ref_count)
    translated_dir = translate_at_image_tags(creative_dir, ref_count)
    scene = translate_at_image_tags(task.get("scene", ""), ref_count)

    parts: list[str] = []
    if has_ref:
        ref_phrase = (
            f"Using the {ref_count} supplied reference product images (image 1 through image {ref_count})"
            if ref_count > 1
            else "Using the supplied reference product image (image 1)"
        )
        parts.append(
            f"{ref_phrase}, preserve the exact product identity, silhouette, materials, colors, bead/surface textures, "
            f"and physical details of {product_name}{', except where the picture below asks for another version' if scene else ''}."
        )
        entries = task.get("reference_entries") or []
        if entries:
            roster = "; ".join(f"{e['sensenova_ref']} shows {e['role']}" for e in entries)
            parts.append(f"Reference roles: {roster}.")
        parts.append(f"Stage and photograph this exact product for a {platform_name} '{slot_name}' marketing visual.")
    else:
        parts.append(
            f"Create a flagship commercial {platform_name} '{slot_name}' marketing visual showcasing {product_name}: {translated_desc.rstrip('. ')}."
        )

    if scene:
        parts.append(f"The picture: {scene.rstrip('. ')}.")
        parts.append(SINGLE_SCENE_RULE)
        directive = f"Format and finish only, the picture above decides what is shown: {directive}"
    elif translated_dir:
        parts.append(f"Campaign staging direction, use only the part that suits this slot: {translated_dir.rstrip('. ')}.")
        parts.append(SINGLE_SCENE_RULE)
    if directive:
        parts.append(directive)
    if visual_style:
        parts.append(f"Visual direction: {visual_style.rstrip('. ')}.")
    if safe_zone:
        parts.append(f"Composition & safe zone: {safe_zone}")

    if allow_text:
        item_price = str(task.get("item_price") or "").strip()
        show_price = bool(task.get("show_price_on_image", True)) and bool(item_price)
        quoted_items = [f'primary display headline "{product_name}"']
        if show_price:
            quoted_items.append(f'prominent high-contrast designer price tag badge "{item_price}"')
        if tagline:
            quoted_items.append(f'secondary offer/CTA badge "{tagline}"')
        if task.get("must_mention"):
            quoted_items.append(f'small plain notice line "{task["must_mention"]}"')
        if brand_name and task["platform"] in ("social_media", "book_cover", "etsy", "gumroad"):
            quoted_items.append(f'refined subtle brand credit "{brand_name}"')
        parts.append(
            "Designer editorial typography layout: integrate high-craft, magazine-quality graphic design directly into "
            "the composition with "
            + ", ".join(quoted_items)
            + ". Use clean typographic hierarchy, balanced letter-spacing, a subtle soft contrast gradient behind text "
            "for effortless mobile legibility, and harmonized accent colors pulled from the product. Render every quoted "
            "word and price digit verbatim with zero typos and no extra random words."
        )
        negative = (
            "misspelled text, garbled letters, random extra words, ugly clipart, watermark, low resolution, blurry, "
            "distorted product proportions, cluttered background behind text, cropped headline"
        )
    else:
        parts.append(
            "Strict visual cleanliness: no text, no words, no letters, no watermarks, no promotional badges, "
            "no price stickers, no artificial borders; pure uncluttered studio/lifestyle product photography."
        )
        negative = (
            "text, typography, letters, words, logo overlay, watermark, badge, banner, border, frame, "
            "blurry, distorted product, artifacts, low quality"
        )

    positive = " ".join(p.strip() for p in parts if p and p.strip())
    return positive, negative


def build_pe_prompt_and_system(task: dict) -> tuple[str, str]:
    """Build Stage #1 Prompt Analyzer & Enhancer (PE) request + system prompt for the selected image model."""
    model = task.get("image_model", IMAGE_MODELS[0])
    has_ref = bool(task.get("has_reference_image", False))
    ref_count = int(task.get("reference_count", 1 if has_ref else 0))
    allow_text = bool(task.get("allow_text", False))
    product_name = task["product_name"]
    tagline = task.get("tagline_or_offer", "").strip()
    brand_name = task.get("brand_name", "").strip()

    if has_ref:
        system_prompt = (
            f"# {model} Multi-Reference & Image-Editing Prompt Enhancer (Geekatplay Studio)\n\n"
            "You are a senior commercial creative director rewriting a user's product marketing request into ONE "
            f"directly executable, ultra-detailed image generation prompt for {model}.\n\n"
            "## Rules\n"
            "1. Inspect every supplied reference image in input order (`image 1`, `image 2`, ...). Use image numbers "
            "ONLY for images actually supplied. Preserve the exact product geometry, materials, colors, patterns, and "
            "craftsmanship from the references, unless the picture asks for another version (unpainted, another color): then change "
            "exactly that and describe the product only in its new look, never in the colors of the reference. Do this while applying the requested staging, pedestal, lighting, glow, model "
            "interaction, or real-life scene.\n"
            "2. Select the staging angle from the user's creative brief that best matches the target marketplace slot "
            "(e.g., clean studio pedestal for hero/gallery slots, macro detail for detail slots, model hands / real-life "
            "scene for lifestyle slots, dramatic editorial ad poster for social media & promo banners).\n"
            "3. Describe concrete visual details: camera lens, framing, materials, reflections, rim/key lighting, glow "
            "effects, surface textures, color palette, and exact safe-zone placement.\n"
            "4. Typography rule: ONLY if ON-IMAGE TEXT is ALLOWED for this slot, design a refined magazine/agency-grade "
            "typographic layout and enclose EVERY exact on-image word in \"double quotation marks\". Specify font feel, "
            "hierarchy, contrast scrim, and clean negative space. Write each given text once and add no other words, labels or badges. If ON-IMAGE TEXT is FORBIDDEN, explicitly specify "
            "zero text, no words, no watermarks, and no badges.\n"
            "5. Output ONLY the final enhanced image prompt as clean prose — no bulleted explanations, no preamble, "
            "no markdown headings."
        )
    else:
        system_prompt = (
            f"# {model} Commercial Text-to-Image Prompt Enhancer (Geekatplay Studio)\n\n"
            "You are a senior commercial photographer and graphic art director expanding a user's product concept into "
            f"ONE directly executable, magazine-grade prompt for {model}.\n\n"
            "## Rules\n"
            "1. Begin with the image type, central product subject, viewpoint, and mood, then develop materials, "
            "lighting, staging props, depth of field, and atmospheric detail naturally.\n"
            "2. Adapt the user's creative staging direction specifically to the target marketplace slot and aspect ratio.\n"
            "3. Typography rule: ONLY if ON-IMAGE TEXT is ALLOWED for this slot, design crisp, luxury editorial "
            "typography directly on the image and wrap EVERY exact word to be rendered in \"double quotation marks\". "
            "Write each given text once and add no other words, labels or badges. Include clear hierarchy, dedicated negative space, and subtle contrast backing. If ON-IMAGE TEXT is "
            "FORBIDDEN, explicitly enforce zero text, no words, no badges, and no watermarks.\n"
            "4. Output ONLY the final enhanced image prompt as clean prose — no preamble, no markdown headings, no meta commentary."
        )

    translated_desc = translate_at_image_tags(task.get("product_description", ""), ref_count)
    translated_dir = translate_at_image_tags(task.get("creative_direction", ""), ref_count)
    scene = translate_at_image_tags(task.get("scene", ""), ref_count)
    roster_block = _format_reference_roster(task)

    if allow_text:
        item_price = str(task.get("item_price") or "").strip()
        show_price = bool(task.get("show_price_on_image", True)) and bool(item_price)
        text_spec = (
            f'ON-IMAGE TEXT: ALLOWED (Designer Typography Required).\n'
            f'- Exact quoted headline: "{product_name}"\n'
            + (f'- Exact quoted price callout badge: "{item_price}" (display clearly and legibly as a designer price tag/pill)\n' if show_price else "")
            + (f'- Exact quoted offer/subhead badge: "{tagline}"\n' if tagline else "")
            + (f'- Exact quoted small notice line, easy to read: "{task["must_mention"]}"\n' if task.get("must_mention") else "")
            + (
                f'- Optional subtle brand credit: "{brand_name}"\n'
                if brand_name and task["platform"] in ("social_media", "book_cover", "etsy", "gumroad")
                else ""
            )
            + "- Design high-contrast, agency-grade editorial typography seamlessly integrated with the photography. Every quoted word and price digit must be rendered verbatim."
        )
    else:
        text_spec = (
            "ON-IMAGE TEXT: FORBIDDEN.\n"
            "- Strict marketplace compliance: zero text, no words, no letters, no price stickers, no badges, no borders, no watermarks."
        )

    pe_request = (
        f"Target Marketplace: {task['platform_display_name']} — Slot: {task['slot_name']}\n"
        f"Aspect / Export Size: {task['export_width']}x{task['export_height']} (generate at {task['gen_width']}x{task['gen_height']})\n"
        f"Product Name: {product_name}\n"
        f"Product Description: {translated_desc}\n"
        + (f"{roster_block}\n" if roster_block else "")
        + f"Visual Style: {task.get('visual_style', '')}\n"
        + (f"The picture (decides what is shown, who is in it and where): {scene}\n" if scene else "")
        + f"Slot Art Direction{' (format and finish only, the picture above wins)' if scene else ''}: {task.get('style_directive', '')}\n"
        + (f"Campaign ideas shared by all slots (borrow only the one that fits this slot, ignore the rest): {translated_dir}\n" if translated_dir else "")
        + f"Composition: {SINGLE_SCENE_RULE}\n"
        + f"Safe-Zone Requirement: {task.get('safe_zone_note', '')}\n"
        + f"{text_spec}\n\n"
        f"Rewrite and enhance this into one cohesive, vivid, directly executable {model} prompt. Plain prose, no JSON."
    )
    return pe_request, system_prompt


def build_vlm_copy_prompt(plan: dict) -> str:
    """Create a structured prompt for SenseNova U1.6's native TextGenerateV2 VLM to write tailored marketplace copy."""
    platform_blocks = []
    for pkey, meta in plan["selected_platforms"].items():
        rules = meta["copy_rules"]
        platform_blocks.append(
            f'- "{pkey}" ({meta["display_name"]}): max_title_chars={rules.get("max_title_chars", 80)}, '
            f'exact_tag_count={rules.get("tag_count", 12)}, max_tag_chars={rules.get("max_tag_chars", 30)}, '
            f'tone="{rules.get("tone", "Professional")}"'
        )
    platforms_text = "\n".join(platform_blocks)
    ref_count = int(plan.get("reference_count", 0))
    image_hint = (
        f"Carefully inspect all {ref_count} attached product photograph(s) and reference real visible materials, colors, craftsmanship, and design details."
        if plan.get("has_reference_image")
        else "Use the product brief below to write vivid, accurate e-commerce & social marketing copy."
    )
    return (
        f"{image_hint}\n\n"
        f"Product Name: {plan['product_name']}\n"
        + (f"Item Price: {plan['item_price']}\n" if plan.get("item_price") else "")
        + (f"Tagline / Offer: {plan['tagline_or_offer']}\n" if plan.get("tagline_or_offer") else "")
        + (f"Brand: {plan['brand_name']}\n" if plan.get("brand_name") else "")
        + (f"Must be said clearly in every description: {plan['must_mention']}\n" if plan.get("must_mention") else "")
        + (f"Reasons to buy, from the seller: {'; '.join(plan['selling_points'])}\n" if plan.get("selling_points") else "")
        + f"Description: {translate_at_image_tags(plan['product_description'], ref_count)}\n"
        + (f"Creative Direction: {translate_at_image_tags(plan['creative_direction'], ref_count)}\n" if plan.get("creative_direction") else "")
        + f"Visual Style: {plan['visual_style']}\n\n"
        f"Target Platforms & Strict Rules:\n{platforms_text}\n\n"
        "Return ONLY valid JSON mapping each platform key above to an object with keys:\n"
        '  "title": string (strictly within max_title_chars),\n'
        '  "bullets": list of exactly 5 concise, high-converting feature bullets (or social hooks for social_media),\n'
        '  "description": rich 2-paragraph marketplace description (or a ready-to-post Instagram/Facebook caption of 2-4 sentences with a CTA for social_media, without any hashtags),\n'
        '  "tags": list of exactly exact_tag_count SEO search tags, plain words without # (each <= max_tag_chars).\n'
        "Never claim a material, feature, shipping or stock detail that is not written above or visible in the photos. "
        "Do not wrap with commentary outside the JSON object."
    )


def render_mode_label(plan: dict) -> str:
    if plan.get("image_model") == "Ideogram 4.6":
        return "Ideogram 4.6 (12 steps, Magic Prompt captions)"
    if plan["draft_turbo_mode"]:
        return "Draft Turbo (8 steps, CFG 1.0, 8-step LoRA)"
    return "Production Quality (50 steps, CFG 4.0, Self-Correction on text ads)"


def format_plan_summary(plan: dict) -> str:
    mode_label = render_mode_label(plan)
    ref_count = int(plan.get("reference_count", 0))
    input_label = (
        f"Multi-Reference Image-Edit ({ref_count} photo(s): @image1..@image{ref_count})"
        if plan["has_reference_image"]
        else "Text-to-Marketing (Concept Synthesis — No Ref Images)"
    )
    pe_label = (
        "ON (" + ("Dedicated PE LLM" if plan.get("use_dedicated_pe_llm") else "SenseNova Built-in VLM") + ")"
        if plan.get("enable_prompt_enhancer")
        else "OFF (Direct Structured Prompts)"
    )
    price_str = plan.get("item_price") or "(not set)"
    price_on_img = "ON (on text/social ads)" if plan.get("show_price_on_image") else "OFF"
    per_pack = plan.get("images_per_pack", 0)
    per_pack_label = "Platform Default" if not per_pack else f"{per_pack} image(s) per pack"
    lines = [
        f"Geekatplay Studio — {plan.get('image_model', IMAGE_MODELS[0])} Marketing Packager",
        f"Template: {plan.get('template_name', 'Custom')}",
        f"Product: {plan['product_name']}  |  Price: {price_str} (On Image: {price_on_img})",
        f"Slogan: {plan.get('tagline_or_offer') or '(none)'}  |  Must Mention: {plan.get('must_mention') or '(none)'}  |  Brand: {plan.get('brand_name') or '(none)'}",
        f"Output Folder: output/{plan['output_folder_name']}/",
        f"Input Path: {input_label}",
        f"Stage #1 Prompt Enhancer (PE): {pe_label}",
        f"Stage #2 Render Mode: {mode_label}",
        f"Images Per Pack: {per_pack_label}  |  Total Assets Queued: {len(plan['tasks'])} across {len(plan['selected_platforms'])} vendor(s)",
        "",
        "Asset Queue:",
    ]
    for task in plan["tasks"]:
        sc_flag = "Self-Correction ON" if task["use_self_correction"] else "Single-Pass"
        txt_flag = "Designer Text + Price" if (task["allow_text"] and task.get("show_price_on_image")) else ("Designer Text" if task["allow_text"] else "Clean No-Text")
        lines.append(
            f"  [{task['slot_index'] + 1}] {task['platform']}/{task['slot_name']} -> "
            f"gen {task['gen_width']}x{task['gen_height']} -> export {task['export_width']}x{task['export_height']} "
            f"{task['format']} ({txt_flag}, {sc_flag})"
        )
        if task["scene"]:
            lines.append(f"      {task['scene']}")
    return "\n".join(lines)


def _trim_text(text: str, max_chars: int) -> str:
    clean = re.sub(r"\s+", " ", (text or "").strip())
    if len(clean) <= max_chars:
        return clean
    clipped = clean[: max(1, max_chars - 1)].rsplit(" ", 1)[0].strip(" ,-–—|:/&")
    return clipped if clipped else clean[:max_chars]


def _extract_platform_entries(raw_text: str, platform_keys: Sequence[str]) -> dict[str, dict]:
    """Read each platform's JSON object separately, so a reply cut off by max_length keeps its finished platforms."""
    text = raw_text or ""
    decoder = json.JSONDecoder(strict=False)
    entries: dict[str, dict] = {}
    for key in platform_keys:
        for match in re.finditer(rf'"{re.escape(key)}"\s*:\s*(?=\{{)', text):
            try:
                entries[key] = decoder.raw_decode(text, match.end())[0]
                break
            except json.JSONDecodeError:
                continue
    return entries


def _extract_keywords(plan: dict) -> list[str]:
    source = (
        f"{plan['product_name']} {plan.get('tagline_or_offer', '')} "
        f"{plan['product_description']} {plan.get('creative_direction', '')} {plan['visual_style']}"
    )
    stop = {
        "with", "from", "that", "this", "your", "into", "over", "under", "very", "more", "most",
        "made", "high", "free", "clean", "best", "style", "grade", "photography", "lighting", "image",
        "and", "the", "for", "are", "its", "our", "you", "all", "any", "not", "new", "per", "out", "has", "have",
        "every", "each", "than", "then", "them", "they", "what", "when", "where", "while", "which", "will",
    }
    words = re.findall(r"[a-zA-Z0-9]+", source.lower())
    seen: list[str] = []
    for w in words:
        if len(w) >= 3 and w not in stop and w not in seen and not w.startswith("image"):
            seen.append(w)
    return seen


def _build_fallback_platform_copy(pkey: str, meta: dict, plan: dict) -> dict:
    rules = meta["copy_rules"]
    max_title = int(rules.get("max_title_chars", 80))
    tag_count = int(rules.get("tag_count", 12))
    max_tag = int(rules.get("max_tag_chars", 30))
    name = plan["product_name"]
    tagline = plan.get("tagline_or_offer", "").strip()
    desc = plan["product_description"]
    brand = plan.get("brand_name", "").strip() or "our studio"

    title_candidates = {
        "shopify": f"{name} — {tagline}" if tagline else f"{name} | Signature Edition",
        "social_media": f"Meet {name} — {tagline}" if tagline else f"Just Dropped: {name}",
        "etsy": f"{name} | {tagline} | Artisan Gift Ready" if tagline else f"{name} | Handcrafted Quality Design",
        "gumroad": f"{name}: {tagline}" if tagline else f"{name} — Instant Digital Access",
        "ebay": f"{name} {tagline}".strip(),
        "printify": f"{name} — Premium Custom Print Edition",
        "printful": f"{name} — Studio Quality Custom Edition",
        "cafepress": f"{name} — Custom Graphic Gift Edition",
        "book_cover": f"{name}: {tagline}" if tagline else f"{name} — Official Edition",
    }
    title = _trim_text(title_candidates.get(pkey, name), max_title)

    if pkey == "social_media":
        bullets = [
            f"Hook: Stop scrolling — {name} was made to catch every eye in the room.",
            f"Offer Highlight: {tagline}" if tagline else "Limited studio batch available now — tap the link in bio.",
            f"Details: {_trim_text(desc, 120).rstrip('.')}.",
            "Carousel / Reels Idea: Open on the hero shot, cut to a close-up detail, finish on the product in use.",
            f"CTA: Save this post, share with someone who loves handcrafted design, and shop {brand} today.",
        ]
        description = (
            f"Introducing {name} — crafted for effortless everyday beauty and unmistakable presence. {desc}\n\n"
            f"{tagline + '! ' if tagline else ''}Tap the link in bio or comment SHOP below to claim yours directly from {brand}."
        )
    else:
        bullets = [
            f"Signature Design: {name} crafted with attention to detail, form, and everyday durability.",
            f"Standout Value: {tagline}" if tagline else "Engineered for reliable performance and lasting visual appeal.",
            f"Refined Aesthetic: {plan['visual_style'].split(',')[0].strip().capitalize()} presentation built to elevate any space or collection.",
            "Ready to Enjoy or Gift: A thoughtful pick for yourself or someone you care about.",
            f"Curated by {brand}: Designed for discerning buyers on {meta['display_name']}.",
        ]
        if pkey == "shopify":
            description = (
                f"<p><strong>{name}</strong> — {desc}</p>\n"
                f"<p>Designed for modern storefronts and discerning customers, {name} blends timeless aesthetic appeal with dependable quality. "
                f"{tagline + '.' if tagline else 'Order yours today.'}</p>"
            )
        elif pkey == "etsy":
            description = (
                f"Meet {name} — thoughtfully crafted to bring warmth, character, and tactile beauty into your everyday routine. {desc}\n\n"
                f"Whether you are treating yourself or choosing a meaningful gift, every detail has been considered for lasting charm. "
                f"{tagline + '.' if tagline else 'A gift to remember.'}"
            )
        elif pkey == "gumroad":
            description = (
                f"Stop settling for ordinary. {name} gives you everything you need right out of the box: {desc}\n\n"
                f"{tagline + ' — ' if tagline else ''}Built by {brand} so you can get standout results immediately with zero friction."
            )
        elif pkey == "ebay":
            description = (
                f"Item Overview: {name}. {desc}\n\n"
                f"{tagline + '.' if tagline else 'Buy with confidence.'}"
            )
        elif pkey == "book_cover":
            description = (
                f"{name} invites readers into an unforgettable journey. {desc}\n\n"
                f"{tagline + ' — ' if tagline else ''}Presented by {brand}, crafted for readers looking for fresh perspective and lasting impact."
            )
        else:
            description = (
                f"Showcase your style with {name}. {desc}\n\n"
                f"Produced on demand with crisp, vivid color reproduction and durable finishing. "
                f"{tagline + '.' if tagline else 'Makes an effortless gift for any occasion.'}"
            )

    kws = _extract_keywords(plan)
    platform_seed_tags = {
        "shopify": ["featured", "bestseller", "gift idea", "modern design", "premium quality", "studio edition"],
        "social_media": ["shopsmall", "handcrafted", "productlaunch", "giftideas", "aesthetic", "reelstrending", "smallbusiness"],
        "etsy": ["handmade gift", "artisan style", "unique gift", "small shop", "craft design", "aesthetic"],
        "gumroad": ["creator pack", "instant download", "digital asset", "pro toolkit", "indie creator"],
        "ebay": ["gift idea", "gift ready", "top rated", "collectible", "quality"],
        "printify": ["custom print", "pod gift", "graphic art", "print on demand", "statement piece"],
        "printful": ["custom merch", "apparel art", "studio print", "modern gift", "creator merch"],
        "cafepress": ["graphic gift", "custom art", "wall poster", "sticker art", "unique merch"],
        "book_cover": ["new release", "must read", "ebook edition", "featured book", "bestseller", "creative"],
    }.get(pkey, ["featured", "quality", "gift"])

    raw_tags: list[str] = []
    if len(kws) >= 2:
        raw_tags.append(f"{kws[0]}{kws[1]}" if pkey == "social_media" else f"{kws[0]} {kws[1]}")
    for kw in kws:
        raw_tags.append(kw)
    for kw in kws[:6]:
        raw_tags.append(f"{kw}gift" if pkey == "social_media" else f"{kw} gift")
    raw_tags.extend(platform_seed_tags)
    raw_tags.extend([f"{pkey}_{kw}" if pkey == "social_media" else f"{pkey} {kw}" for kw in kws[:6]])

    tags: list[str] = []
    seen_lower: set[str] = set()
    for t in raw_tags:
        if pkey == "social_media":
            clean_ht = "#" + re.sub(r"[^a-zA-Z0-9]+", "", t.lower())
            trimmed = clean_ht[:max_tag] if len(clean_ht) > 1 else ""
        else:
            trimmed = _trim_text(t.lower(), max_tag)
        if trimmed and trimmed not in seen_lower:
            seen_lower.add(trimmed)
            tags.append(trimmed)
        if len(tags) >= tag_count:
            break
    idx = 1
    while len(tags) < tag_count:
        pad = f"#featured{idx}" if pkey == "social_media" else _trim_text(f"{sanitize_slug(pkey, 'shop')} pick {idx}", max_tag)
        if pad not in seen_lower:
            seen_lower.add(pad)
            tags.append(pad)
        idx += 1

    return {
        "platform": pkey,
        "display_name": meta["display_name"],
        "source": "structured_template",
        "price": plan.get("item_price", ""),
        "tagline_or_offer": plan.get("tagline_or_offer", ""),
        "title": title,
        "bullets": bullets,
        "description": description,
        "tags": tags[:tag_count],
        "copy_rules": rules,
    }


def synthesize_copy_bundle(plan: dict, ai_copy_text: str = "") -> tuple[dict, str]:
    """Combine optional SenseNova VLM JSON output with strict per-platform validation & deterministic fallback."""
    parsed = _extract_platform_entries(ai_copy_text, list(plan["selected_platforms"]))
    platforms_copy: dict[str, dict] = {}
    price_line = f" | Price: **{plan['item_price']}**" if plan.get("item_price") else ""
    image_model = plan.get("image_model", IMAGE_MODELS[0])
    md_sections: list[str] = [
        f"# {plan['product_name']}{price_line} — Multi-Platform Listing & Social Copy\n"
        f"_Generated by {BRAND_AUTHOR} ({BRAND_URL}) — {image_model} Marketing Packager_\n"
    ]

    for pkey, meta in plan["selected_platforms"].items():
        fallback = _build_fallback_platform_copy(pkey, meta, plan)
        rules = meta["copy_rules"]
        max_title = int(rules.get("max_title_chars", 80))
        tag_count = int(rules.get("tag_count", 12))
        max_tag = int(rules.get("max_tag_chars", 30))

        ai_entry = parsed.get(pkey)
        if ai_entry:
            title = _trim_text(str(ai_entry.get("title") or fallback["title"]), max_title)
            raw_bullets = ai_entry.get("bullets")
            if isinstance(raw_bullets, list) and len(raw_bullets) >= 3:
                bullets = [str(b).strip() for b in raw_bullets if str(b).strip()][:5]
                while len(bullets) < 5:
                    bullets.append(fallback["bullets"][len(bullets)])
            else:
                bullets = fallback["bullets"]
            desc = str(ai_entry.get("description") or "").strip() or fallback["description"]
            raw_tags = ai_entry.get("tags")
            tags: list[str] = []
            seen: set[str] = set()
            if isinstance(raw_tags, list):
                for t in raw_tags:
                    raw_s = str(t).strip()
                    if pkey == "social_media":
                        words = re.findall(r"[a-z0-9]+", raw_s.lower())
                        while len("".join(words)) >= max_tag:
                            words.pop()
                        cleaned = "#" + "".join(words) if words else ""
                    else:
                        cleaned = _trim_text(raw_s.lstrip("#"), max_tag)
                    if cleaned and cleaned.lower() not in seen:
                        seen.add(cleaned.lower())
                        tags.append(cleaned)
                    if len(tags) >= tag_count:
                        break
            for ft in fallback["tags"]:
                if len(tags) >= tag_count:
                    break
                if ft.lower() not in seen:
                    seen.add(ft.lower())
                    tags.append(ft)
            entry = {
                "platform": pkey,
                "display_name": meta["display_name"],
                "source": "sensenova_vlm",
                "price": plan.get("item_price", ""),
                "tagline_or_offer": plan.get("tagline_or_offer", ""),
                "title": title,
                "bullets": bullets,
                "description": desc,
                "tags": tags[:tag_count],
                "copy_rules": rules,
            }
        else:
            entry = fallback

        if plan.get("must_mention") and plan["must_mention"].lower() not in entry["description"].lower():
            entry["description"] += f"\n\nPlease note: {plan['must_mention']}"
        platforms_copy[pkey] = entry
        md_sections.append(render_platform_copy_markdown(entry))

    bundle = {
        "generator": f"{BRAND_AUTHOR} — {image_model} Marketing Packager",
        "studio_url": BRAND_URL,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "product_name": plan["product_name"],
        "item_price": plan.get("item_price", ""),
        "tagline_or_offer": plan.get("tagline_or_offer", ""),
        "platforms": platforms_copy,
    }
    return bundle, "\n---\n\n".join(md_sections)


def render_platform_copy_markdown(entry: dict) -> str:
    bullets_md = "\n".join(f"- {b}" for b in entry["bullets"])
    tags_md = " ".join(entry["tags"]) if entry["platform"] == "social_media" else ", ".join(f"`{t}`" for t in entry["tags"])
    tag_heading = "Social Hashtags" if entry["platform"] == "social_media" else "Search Tags"
    price_md = f"**Price:** {entry['price']}\n\n" if entry.get("price") else ""
    return (
        f"## {entry['display_name']} (`{entry['platform']}`)\n\n"
        f"**Title / Headline** ({len(entry['title'])} chars):\n"
        f"> {entry['title']}\n\n"
        f"{price_md}"
        f"**Key Highlights / Bullets:**\n{bullets_md}\n\n"
        f"**Description / Caption:**\n\n{entry['description']}\n\n"
        f"**{tag_heading} ({len(entry['tags'])}):**\n{tags_md}\n"
    )


def render_platform_copy_txt(entry: dict) -> str:
    """Clean plain-text listing file ready to copy-paste directly into Shopify, Etsy, eBay, Gumroad, Instagram or Facebook."""
    clean_desc = re.sub(r"<[^>]+>", "", str(entry.get("description", ""))).strip()
    bullets_txt = "\n".join(f"  - {b}" for b in entry.get("bullets", []))
    tags_sep = " " if entry.get("platform") == "social_media" else ", "
    tags_txt = tags_sep.join(entry.get("tags", []))
    tag_label = "SOCIAL HASHTAGS" if entry.get("platform") == "social_media" else "SEO SEARCH TAGS"
    lines = [
        "=" * 72,
        f"PLATFORM: {entry['display_name']} ({entry['platform']})",
        "=" * 72,
        f"PRODUCT TITLE ({len(entry['title'])} chars):",
        entry["title"],
        "",
    ]
    if entry.get("price"):
        lines.extend(["ITEM PRICE:", str(entry["price"]), ""])
    if entry.get("tagline_or_offer"):
        lines.extend(["OFFER / TAGLINE:", str(entry["tagline_or_offer"]), ""])
    lines.extend(
        [
            "KEY FEATURE BULLETS:",
            bullets_txt,
            "",
            "PRODUCT DESCRIPTION:",
            clean_desc,
            "",
            f"{tag_label} ({len(entry.get('tags', []))}):",
            tags_txt,
            "",
        ]
    )
    return "\n".join(lines)


def tensor_to_pil(image: torch.Tensor) -> Image.Image:
    sample = image[0] if image.ndim == 4 else image
    arr = sample.detach().cpu().float().clamp(0.0, 1.0).numpy()
    if arr.ndim == 2:
        arr = np.repeat(arr[:, :, None], 3, axis=2)
    elif arr.shape[2] == 4:
        alpha = arr[:, :, 3:4]
        arr = arr[:, :, :3] * alpha + (1.0 - alpha)
    elif arr.shape[2] > 3:
        arr = arr[:, :, :3]
    return Image.fromarray((arr * 255.0).round().astype(np.uint8), mode="RGB")


def resize_and_safe_crop(img: Image.Image, target_w: int, target_h: int, resize_mode: str = "smart_center_crop (fill exact frame)") -> Image.Image:
    """Resize to exact platform pixel dimensions via safe-zone center-crop or aspect-preserving pad."""
    target = (int(target_w), int(target_h))
    if img.size == target:
        return img
    if "pad" in (resize_mode or "").lower() or "contain" in (resize_mode or "").lower():
        return ImageOps.pad(
            img.convert("RGB"),
            target,
            method=Image.Resampling.LANCZOS,
            color=(248, 248, 248),
            centering=(0.5, 0.5),
        )
    return ImageOps.fit(
        img,
        target,
        method=Image.Resampling.LANCZOS,
        centering=(0.5, 0.5),
    )


def save_platform_image(
    img: Image.Image,
    dest_path: Path,
    fmt: str,
    dpi: int = 72,
    jpeg_quality: int = 92,
    max_file_mb: float = 20.0,
) -> int:
    fmt_upper = fmt.upper()
    if fmt_upper not in ALLOWED_FORMATS:
        raise ValueError(f"Unsupported image format: {fmt}")

    dpi_tuple = (dpi, dpi)
    max_bytes = int(max(0.5, float(max_file_mb)) * 1024 * 1024)

    if fmt_upper in ("JPG", "JPEG"):
        rgb = img.convert("RGB")
        q = max(70, min(100, int(jpeg_quality)))
        while True:
            buf = pyio.BytesIO()
            rgb.save(buf, format="JPEG", quality=q, optimize=True, subsampling=0 if q >= 90 else 2, dpi=dpi_tuple)
            data = buf.getvalue()
            if len(data) <= max_bytes or q == 70:
                break
            q = max(70, q - 4)
        dest_path.write_bytes(data)
        return len(data)

    if fmt_upper == "WEBP":
        buf = pyio.BytesIO()
        img.convert("RGB").save(buf, format="WEBP", quality=max(70, min(100, int(jpeg_quality))), method=6)
        data = buf.getvalue()
        dest_path.write_bytes(data)
        return len(data)

    buf = pyio.BytesIO()
    img.convert("RGB").save(buf, format="PNG", optimize=True, compress_level=6, dpi=dpi_tuple)
    data = buf.getvalue()
    dest_path.write_bytes(data)
    return len(data)


def build_contact_sheet(
    items: list[tuple[Image.Image, dict]],
    product_name: str,
    image_model: str = IMAGE_MODELS[0],
) -> Image.Image:
    """Render a clean branded Geekatplay Studio visual contact sheet for ComfyUI preview and pack manifest."""
    if not items:
        return Image.new("RGB", (640, 360), (18, 22, 28))

    cols = min(3, max(1, math.ceil(math.sqrt(len(items)))))
    rows = math.ceil(len(items) / cols)
    cell_w, cell_h = 460, 360
    caption_h = 54
    pad = 22
    header_h = 74

    sheet_w = pad + cols * (cell_w + pad)
    sheet_h = header_h + pad + rows * (cell_h + caption_h + pad)
    sheet = Image.new("RGB", (sheet_w, sheet_h), (16, 20, 26))
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.load_default()

    draw.rectangle([0, 0, sheet_w, header_h], fill=(24, 34, 46))
    draw.rectangle([0, header_h - 3, sheet_w, header_h], fill=(56, 178, 172))
    draw.text((pad, 16), f"GEEKATPLAY STUDIO  |  {image_model.upper()} MARKETING PACK", fill=(104, 222, 214), font=font)
    draw.text(
        (pad, 40),
        f"Product: {product_name.replace('—', '-')}  ({len(items)} Platform-Compliant Assets)  |  Vladimir Chopine · geekatplay.com",
        fill=(230, 236, 244),
        font=font,
    )

    for idx, (pil_img, task) in enumerate(items):
        r = idx // cols
        c = idx % cols
        x0 = pad + c * (cell_w + pad)
        y0 = header_h + pad + r * (cell_h + caption_h + pad)

        draw.rectangle([x0 - 1, y0 - 1, x0 + cell_w + 1, y0 + cell_h + caption_h + 1], fill=(26, 32, 42), outline=(52, 66, 84))

        thumb = ImageOps.contain(pil_img.convert("RGB"), (cell_w - 16, cell_h - 16), method=Image.Resampling.LANCZOS)
        tx = x0 + (cell_w - thumb.width) // 2
        ty = y0 + (cell_h - thumb.height) // 2
        sheet.paste(thumb, (tx, ty))

        cy = y0 + cell_h
        draw.rectangle([x0, cy, x0 + cell_w, cy + caption_h], fill=(21, 27, 36))
        label_top = f"{task['platform'].upper()} / {task['slot_name']}"
        sc_tag = "SC" if task.get("use_self_correction") else "1-Pass"
        txt_tag = "TXT" if task.get("allow_text") else "CLEAN"
        label_bot = f"{task['export_width']}x{task['export_height']} {task['format']} · {task.get('dpi', 72)} DPI · {txt_tag} · {sc_tag}"
        draw.text((x0 + 12, cy + 10), label_top, fill=(240, 245, 252), font=font)
        draw.text((x0 + 12, cy + 30), label_bot, fill=(142, 198, 206), font=font)

    return sheet


def pil_to_tensor(img: Image.Image) -> torch.Tensor:
    arr = np.asarray(img.convert("RGB"), dtype=np.float32) / 255.0
    return torch.from_numpy(arr).unsqueeze(0)


def export_marketing_package(
    *,
    output_root: str | Path,
    plan: dict,
    copy_bundle: dict,
    images: list[torch.Tensor],
    jpeg_quality: int = 92,
    create_zip: bool = True,
    include_contact_sheet: bool = True,
) -> tuple[torch.Tensor, str, str, str]:
    """Resize, format, save all platform assets + copy files, render contact sheet, and zip the deliverable."""
    tasks = plan["tasks"]
    if not images:
        raise ValueError("No generated images were received by Geekatplay Marketing Packager.")

    folder_slug = sanitize_slug(str(plan.get("output_folder_name") or ""), "marketing_pack")
    pack_dir = resolve_contained_path(output_root, folder_slug)
    pack_dir.mkdir(parents=True, exist_ok=True)

    exported_records: list[dict] = []
    sheet_items: list[tuple[Image.Image, dict]] = []
    files_for_zip: list[tuple[Path, str]] = []

    pair_count = min(len(images), len(tasks))
    for idx in range(pair_count):
        task = tasks[idx]
        pkey = sanitize_slug(task["platform"], "platform")
        slot = sanitize_slug(task["slot_name"], f"asset_{idx}")
        fmt = str(task.get("format", "PNG")).upper()
        if fmt not in ALLOWED_FORMATS:
            raise ValueError(f"Unsupported export format '{fmt}' for {pkey}/{slot}.")
        ext = "jpg" if fmt in ("JPG", "JPEG") else fmt.lower()

        plat_dir = resolve_contained_path(pack_dir, pkey)
        plat_dir.mkdir(parents=True, exist_ok=True)
        dest_file = resolve_contained_path(plat_dir, f"{slot}.{ext}")

        pil_raw = tensor_to_pil(images[idx])
        pil_final = resize_and_safe_crop(
            pil_raw,
            int(task["export_width"]),
            int(task["export_height"]),
            resize_mode=str(plan.get("resize_mode", "smart_center_crop (fill exact frame)")),
        )
        nbytes = save_platform_image(
            pil_final,
            dest_file,
            fmt=fmt,
            dpi=int(task.get("dpi", 72)),
            jpeg_quality=jpeg_quality,
            max_file_mb=float(task.get("max_file_mb", 20.0)),
        )
        rel_path = f"{pkey}/{slot}.{ext}"
        files_for_zip.append((dest_file, rel_path))
        sheet_items.append((pil_final, task))
        exported_records.append(
            {
                "platform": pkey,
                "slot_name": slot,
                "relative_path": rel_path,
                "width": pil_final.width,
                "height": pil_final.height,
                "format": fmt,
                "dpi": int(task.get("dpi", 72)),
                "bytes": nbytes,
                "use_self_correction": bool(task.get("use_self_correction", False)),
            }
        )

    platforms_copy = copy_bundle.get("platforms", {})
    all_txt_sections: list[str] = [
        "GEEKATPLAY STUDIO — MULTI-PLATFORM PRODUCT LISTING COPY",
        f"Created by {BRAND_AUTHOR} ({BRAND_URL})",
        f"Product: {plan['product_name']}" + (f"  |  Price: {plan['item_price']}" if plan.get("item_price") else ""),
        "",
    ]
    for pkey, entry in platforms_copy.items():
        safe_pkey = sanitize_slug(pkey, "platform")
        plat_dir = resolve_contained_path(pack_dir, safe_pkey)
        plat_dir.mkdir(parents=True, exist_ok=True)

        txt_path = resolve_contained_path(plat_dir, "product_listing.txt")
        md_path = resolve_contained_path(plat_dir, "listing_copy.md")
        json_path = resolve_contained_path(plat_dir, "listing_copy.json")

        txt_content = render_platform_copy_txt(entry)
        txt_path.write_text(txt_content, encoding="utf-8")
        md_path.write_text(render_platform_copy_markdown(entry), encoding="utf-8")
        json_path.write_text(json.dumps(entry, indent=2, ensure_ascii=False), encoding="utf-8")

        all_txt_sections.append(txt_content)
        files_for_zip.append((txt_path, f"{safe_pkey}/product_listing.txt"))
        files_for_zip.append((md_path, f"{safe_pkey}/listing_copy.md"))
        files_for_zip.append((json_path, f"{safe_pkey}/listing_copy.json"))

    all_listings_txt = "\n".join(all_txt_sections)
    master_txt_path = resolve_contained_path(pack_dir, "ALL_PLATFORMS_LISTING_COPY.txt")
    master_txt_path.write_text(all_listings_txt, encoding="utf-8")
    files_for_zip.append((master_txt_path, "ALL_PLATFORMS_LISTING_COPY.txt"))

    contact_sheet = build_contact_sheet(sheet_items, plan["product_name"], plan.get("image_model", IMAGE_MODELS[0]))
    if include_contact_sheet:
        sheet_path = resolve_contained_path(pack_dir, "contact_sheet.png")
        contact_sheet.save(sheet_path, format="PNG", optimize=True)
        files_for_zip.append((sheet_path, "contact_sheet.png"))

    ref_count = int(plan.get("reference_count", 0))
    manifest_lines = [
        f"# {plan['product_name']} — Marketing & Social Asset Package",
        "",
        f"- **Created with:** {plan.get('image_model', IMAGE_MODELS[0])} Marketing Packager by **{BRAND_AUTHOR}** ({BRAND_URL})",
        f"- **Generated (UTC):** {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}",
        f"- **Mode:** {render_mode_label(plan)}",
        f"- **Prompt Enhancer (PE):** {'Enabled' if plan.get('enable_prompt_enhancer') else 'Direct Structured Prompts'}",
        f"- **Input Type:** {f'Multi-Reference Image-Edit ({ref_count} photo(s))' if plan.get('has_reference_image') else 'Text-to-Marketing (Zero Ref Images)'}",
        f"- **Exported Assets:** {len(exported_records)}",
        "",
        "## Exported Files",
        "",
        "| Platform | Asset Slot | Dimensions | Format | DPI | Size |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for rec in exported_records:
        kb = rec["bytes"] / 1024.0
        size_str = f"{kb:.1f} KB" if kb < 1024 else f"{kb / 1024.0:.2f} MB"
        manifest_lines.append(
            f"| `{rec['platform']}` | `{rec['slot_name']}` | {rec['width']}x{rec['height']} | {rec['format']} | {rec['dpi']} | {size_str} |"
        )
    manifest_lines.append("")
    manifest_path = resolve_contained_path(pack_dir, "README_MANIFEST.md")
    manifest_path.write_text("\n".join(manifest_lines), encoding="utf-8")
    files_for_zip.append((manifest_path, "README_MANIFEST.md"))

    zip_path_str = ""
    if create_zip:
        zip_path = resolve_contained_path(pack_dir, f"{folder_slug}_full_pack.zip")
        with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
            for src_file, arc_name in files_for_zip:
                zf.write(src_file, arcname=f"{folder_slug}/{arc_name}")
        zip_path_str = str(zip_path)

    mismatch_note = ""
    if len(images) != len(tasks):
        mismatch_note = f"\nNote: received {len(images)} image(s) for {len(tasks)} planned task(s); packaged {pair_count}."

    report_lines = [
        "Geekatplay Studio — Marketing Pack Export Complete",
        f"Output Folder: {pack_dir}",
        f"Master Listing Text File: {master_txt_path}",
        f"ZIP Archive: {zip_path_str or '(ZIP disabled)'}",
        f"Packaged Assets: {len(exported_records)} across {len(platforms_copy)} platform(s){mismatch_note}",
        "Listing Copy: " + ", ".join(f"{k} = {'AI' if e['source'] == 'sensenova_vlm' else 'template'}" for k, e in platforms_copy.items()),
        "",
    ]
    for rec in exported_records:
        kb = rec["bytes"] / 1024.0
        report_lines.append(
            f"  - {rec['relative_path']} ({rec['width']}x{rec['height']} {rec['format']}, {kb:.1f} KB)"
        )
    return pil_to_tensor(contact_sheet), zip_path_str, "\n".join(report_lines), all_listings_txt
