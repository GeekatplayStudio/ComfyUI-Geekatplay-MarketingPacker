# Civitai & Comfy Registry Submission Kit

**Package:** `ComfyUI-Geekatplay-MarketingPacker` (`Geekatplay Marketing Packager (SenseNova & Ideogram)` v1.5.1)
**Creator:** **Geekatplay Studio — Vladimir Chopine** ([geekatplay.com](https://geekatplay.com) · [YouTube @geekatplay](https://www.youtube.com/@geekatplay))

---

## 1. Civitai Listing Copy (Ready to Paste)

### Title
**Geekatplay SenseNova U1.6 Multi-Platform & Social Media Marketing Packager — Multi-Photo `@image1..@image8`, LLM Prompt Enhancer, Self-Correcting Typography & ZIP Export**

### Category / Type
- **Type:** Workflows (ComfyUI)
- **Base Model:** SenseNova-U1.6-8B-MoT (`Comfy-Org/SenseNova-U1`)

### Tags
`comfyui`, `workflow`, `sensenova`, `sensenova u1.6`, `ecommerce`, `social media`, `instagram`, `facebook`, `marketing`, `product photography`, `prompt enhancer`, `typography`, `ideogram`, `shopify`, `etsy`, `gumroad`, `ebay`, `print on demand`, `geekatplay`

### Description (Markdown)
> **Created by Vladimir Chopine — [Geekatplay Studio](https://geekatplay.com) ([YouTube @geekatplay](https://www.youtube.com/@geekatplay))**
>
> Turn **1 to 8 product photos (`@image1..@image8`)** OR a **pure text concept** into a complete, upload-ready marketing & social media bundle across **9 seller packs** — **Shopify, Social Media (Instagram 4:5, Reels/Story 9:16, Square 1:1, Facebook 1200×630, Pinterest 2:3), Etsy, Gumroad, eBay, Printify, Printful, CafePress, and Book/Media Covers** — complete with **Stage #1 LLM Prompt Enhancement**, **SenseNova U1.6 native self-corrected designer typography**, multimodal SEO & social copy, a visual contact sheet, and an upload-ready `.zip` archive.
>
> ### Highlights
> - **Two workflows:** SenseNova U1.6 or Ideogram 4.6 draws the pictures. Everything else is the same: SenseNova reads your prompt and writes the listing text in both.
> - **One prompt fills in everything (Smart Brief):** Drop your photos, write what you want in plain words, and the AI works out the product name, price, slogan, must-mention note, description, style and a separate picture for every scene you asked for. Every brief field is optional; anything you type wins.
> - **Unified Multi-Image Plane (`Geekatplay Canvas`) OR Text-Only:** Drag-and-drop or `Ctrl+V` paste **1 to 8 product photos** onto ONE interactive **Geekatplay Canvas** plane (no messy 3–4 separate `LoadImage` boxes!), pin notes directly onto any photo, and describe your staging naturally: *"stage `@image1` on a sculpted jewelry pedestal with glowing crystal beads, capture `@image2` clasp macro, show `@image3` worn on a model's hands close-up, and design Instagram & Facebook promo ads with bold luxury typography"*. Leave the Canvas empty for instant **Text-to-Marketing** generation.
> - **Dedicated Vendor Selector + `images_per_pack` (`0..12`):** Front-and-center checkbox matrix for all 9 seller packs with exact export dimensions/ratios in every label, `resize_mode` (`smart_center_crop` or `contain_with_pad`), and an **`images_per_pack`** field to generate exact per-vendor demo shots with varied angles (never squished into a single-image collage).
> - **19 Detailed Commercial Prompt Templates (`prompt_templates.json`):** Built-in dropdown covering Jewelry/Beads, Fine Jewelry, 3D Printed Models, Books, Clothing, Cosmetics, Perfume, Essential Oils, Watches, Shoes, Gourmet Food, Cakes & Bakery, Drinks, Ceramics, Candles, Leather Goods, Tech Gadgets, Digital Creator Packs, and Custom — with `[Your Item]`, `[Your Brand]`, `[Your Name]`, `[Your Price]`, and `[Your Offer]` auto-filled from your campaign inputs.
> - **Designer Price Badge + Saved `.txt` Listing Files:** Set `item_price` (e.g. `$48`) + `show_price_on_image = True` to render a crisp quoted price badge onto text-bearing Social Media ads, banners, and covers while keeping clean marketplace hero shots price-free. Writes copy-paste-ready **`product_listing.txt`** per vendor + **`ALL_PLATFORMS_LISTING_COPY.txt`** (Title, Price, Offer, Bullets, Description, Tags/Hashtags), bundles everything into `.zip`, and previews the saved text live in Bay 5.
> - **Stage #1 Prompt Analyzer & LLM Enhancer (PE):** Uses ComfyUI's native `CLIPLoader` + `SenseNovaMultimodalTextGen` (**Qwen3.5-9B I2I PE**, swappable to Qwen3-VL / Gemma4, OR toggle `use_dedicated_pe_llm = False` to use SenseNova's built-in VLM with zero extra downloads) to analyze your brief + photos and craft a bespoke SenseNova-U1.6 prompt for every slot.
> - **Two-Speed Creative Loop & 5-Bay Mastering Console (24GB VRAM Safe):** Draft Turbo (`8 steps, CFG 1.0`) for rapid previews -> Production Quality (`50 steps, CFG 4.0`) with **Native Self-Correction (up to 4 passes)** automatically engaged ONLY on text-bearing social ads, banners, and covers, arranged in a clean zero-overlap 5-Bay Console layout.
>
> ### Required Custom Node Packs
> Install both via ComfyUI Manager / Comfy Registry or GitHub:
> 1. **`Geekatplay Marketing Packager (SenseNova & Ideogram)`** (Publisher `geekatplay`): `https://github.com/GeekatplayStudio/ComfyUI-Geekatplay-MarketingPacker`
> 2. **`Geekatplay Canvas`** (Unified `@image1..@image8` multi-image plane, Publisher `geekatplay`): `https://github.com/GeekatplayStudio/ComfyUI-Canvas`
>
> ### Models (`Comfy-Org/SenseNova-U1` & `Comfy-Org/Qwen-Image-2.1`)
> - **Checkpoint (`models/checkpoints/`):** `sensenova_u1.6_8b_mot_int8_convrot.safetensors`
> - **8-Step Turbo LoRA (`models/loras/`):** `sensenova_u1.6_8b_mot_8step_lora_bf16.safetensors`
> - **Stage #1 PE LLM (`models/text_encoders/`, optional):** `qwen3.5_9b_qwen_image_2.1_pe_i2i.int8_convrot.safetensors` *(or set `use_dedicated_pe_llm = False` to run with zero extra LLM download)*
> - **Ideogram 4.6 workflow also needs:** `ideogram_4.6_int8_convrot.safetensors` (`models/diffusion_models/`, accept the terms on Hugging Face first), `qwen3vl_8b_int8_convrot.safetensors` (`models/text_encoders/`), `qwen3vl_8b_ideogram_4.6_magic_prompt_lora_bf16.safetensors` (`models/loras/`), `flux2-vae.safetensors` (`models/vae/`). Ideogram 4.6 weights are under a non-commercial license (commercial use only under US$1M annual revenue).

---

## 2. Video Walkthrough Script (`@geekatplay` YouTube Demo)

1. **Multi-Photo Jewelry Showcase on One Plane (`Geekatplay Canvas`, `@image1..@image3`):**
   - Drag-and-drop 3 photos of handmade beaded bracelets straight onto **Geekatplay Canvas** in Bay 1 and pin notes on each photo.
   - In Bay 2, check `shopify` + `social_media` on **Vendor Selector** (show `images_per_pack` and `resize_mode`), press **Read My Prompt & Fill These Fields** to show the brief filling itself in, and run with `draft_turbo_mode = True` + `enable_prompt_enhancer = True`.
2. **Production Self-Correction on Social Media Typography & Price Badges:**
   - Keep `social_media` checked, flip `draft_turbo_mode = False`, and show SenseNova U1.6's native Self-Correction loop sharpening the designer typography and `$48` price badge on the Instagram 4:5 and Reels 9:16 ads while keeping Shopify hero shots clean.
3. **Inspect Live Saved Listing Copy & Exported ZIP (Bay 5):**
   - Show the live **Contact Sheet** and **Saved Listing Copy (.txt)** preview right in Bay 5, then open `ALL_PLATFORMS_LISTING_COPY.txt`, `<platform>/product_listing.txt`, `listing_copy.md`, and `<name>_full_pack.zip`.
4. **Bonus Text-Only Template Run:**
   - Clear **Geekatplay Canvas**, pick another template (e.g., **Artisan Cakes, Cupcakes & Bakery** or **3D Printed Models, Miniatures & Figurines**), fill in `product_name` + `item_price`, and generate a complete marketing pack with zero reference photos.

---

## 3. Pre-Submission Quality & Compliance Checklist

- [x] **ComfyUI V3 Extension:** 10 `io.ComfyNode` classes registered cleanly via `comfy_entrypoint()`.
- [x] **Zero Exotic Dependencies:** `dependencies = []` in `pyproject.toml`; pure stdlib + ComfyUI's `torch`, `numpy`, `Pillow`.
- [x] **No Outbound Telemetry / Internet Requests:** 100% local execution.
- [x] **Strict Path Containment Security:** Input subfolder loader, custom registry path, output folders, platform keys, slot names, and image formats strictly validated against traversal and allowlists.
- [x] **Comfy Registry Ready:** Valid `pyproject.toml` (`PublisherId = "geekatplay"`), MIT `LICENSE`, `README.md`, `requirements.txt`, `.comfyignore`, and `.github/workflows/publish_action.yml`.
- [x] **Civitai Workflow Ready:** Symmetrical 5-Bay Mastering Console with automated zero-overlap verification, embedded `MarkdownNote` with template guide & official-style model download tree, HuggingFace `properties.models` auto-download URLs, and out-of-the-box runnable default state.
- [x] **End-to-End ComfyUI Verification:** Zero Pyrefly errors, zero Ruff errors, 100% live V3 `widgets_values` sync check, and full `PromptExecutor` execution in Text-Only Turbo + PE mode AND Multi-Reference (`GeekatplayCanvas` `@image1..@image3`) Production Self-Correction + Social Media + `.txt` Listing Copy mode.
