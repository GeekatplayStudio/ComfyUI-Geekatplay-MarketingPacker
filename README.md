# Geekatplay Marketing Packager for ComfyUI

**Drop a product photo, write one prompt, get a finished marketing pack: ad images, listing text and a ZIP for up to nine shops and channels.**

By [Geekatplay Studio](https://geekatplay.com) (Vladimir Chopine) · [YouTube @geekatplay](https://www.youtube.com/@geekatplay)

![One photo and one prompt on the left, finished ads on the right](docs/images/hero.jpg)

Everything runs on your own computer with **SenseNova-U1.6-8B-MoT**, or with **Ideogram 4.6** drawing the pictures. No cloud, no subscription, no extra Python packages.

---

## Contents

- [What you get](#what-you-get)
- [Three steps](#three-steps)
- [The prompt does the work](#the-prompt-does-the-work)
- [Shops and channels](#shops-and-channels)
- [Install](#install)
- [Ideogram 4.6 workflow](#ideogram-46-workflow)
- [Models](#models)
- [The Product Brief, field by field](#the-product-brief-field-by-field)
- [Templates](#templates)
- [Speed and quality](#speed-and-quality)
- [What lands in the output folder](#what-lands-in-the-output-folder)
- [Nodes](#nodes)
- [Good to know](#good-to-know)
- [Troubleshooting](#troubleshooting)
- [Tests](#tests) · [License](#license)

## What you get

- **One prompt fills in everything.** Smart Brief reads your prompt and photos and works out the product name, price, slogan, must-mention note, brand, description, style and the list of pictures you asked for.
- **One picture per scene.** Ask for a front view, a workbench scene and a family at the table, and each becomes its own image, never a collage.
- **Real ad typography.** Headline, price badge, slogan and note are designed into the picture. Shots that marketplaces want clean stay free of text.
- **Exact sizes.** Every image is exported at the pixel size, format and DPI of its slot.
- **Listing text included.** Title, bullets, description and tags for each shop, within that shop's limits.
- **Ready to upload.** Folders per shop, a contact sheet and one ZIP.

![The whole workflow after a run](docs/images/workflow.jpg)

## Three steps

**1. Drop your photos and write what you want.** Use the Canvas in Bay 1: drag in 0 to 8 photos, then describe the product, the pictures, the slogan and the price in the prompt box. Typos are fine.

![Bay 1: photo on the canvas and the prompt below it](docs/images/step1-start.jpg)

**2. Tick where you sell.** Each switch is one ready-made pack of sizes.

**3. Press Run.** That's all. To check what the AI understood before rendering, press **Read My Prompt & Fill These Fields** first. It fills in the brief and the Campaign Plan without making any image.

<img src="docs/images/step2-brief.jpg" width="560" alt="Bay 2: shops, Smart Brief and the Product Brief filled in from the prompt">

## The prompt does the work

This is the exact prompt behind the pictures on this page, typos included:

> @image1 are 3d model, create multiple angles, colored and gray as unpainted model, place some on the crafting table with 3d printer in the background. and some painting tools. create some older man with kid sitting by crafting table and painting this model, other shoot shoot be same older man and kids and whole family playing board game o ntable with that figure and many other simular figures. we should have slogan about make oyur own game, play together, need mention it is only STL model, you need to print your self it is not physical model, download only, it is multi stage interactive stuff, you print fun oytu painting together and you playing, better workidn, price 9.95

What Smart Brief made of it, with every field left blank:

| Field | Filled in by Smart Brief |
| --- | --- |
| **Template** | 3D Printed Miniatures, Props & Desk Organizers |
| **Product Name** | Ogre Warrior Miniature |
| **Price** | $9.95 |
| **Slogan** | Make your own game, play together |
| **Must Mention** | Only STL model, need to print yourself |
| **Brand** | *(blank, none was written)* |
| **Pictures** | Front, side and back views · gray unpainted version · older man and boy painting at the workbench · older man and three kids painting · the family playing a board game |

![Contact sheet of the finished campaign](docs/images/contact-sheet.jpg)

A short prompt works too: `blue speckled coffee mug, handmade by Clay & Co, 25 dollars, free shipping over $50, cozy kitchen morning light`. So does a photo with no prompt at all.

Both workflows include an **EXAMPLE PROMPTS** column on the far right, with full prompts for a dress, a 3D printed miniature and a necklace. Each one names the product and gives the price, slogan, must-mention line, brand and style, plus a list of shots with the product on a stand and in use. Copy one, drop two photos of your product, and change the details to yours.

<img src="docs/images/example-prompts.jpg" width="560" alt="The EXAMPLE PROMPTS column: dress, 3D printed miniature and jewelry">

**Who wins when sources disagree:** what you type in a field, then your prompt, then the template. A price or brand you never wrote is dropped, not guessed.

## Shops and channels

| Pack | Images and export sizes (**T** = with ad text) | Listing text |
| --- | --- | --- |
| **Shopify** | Hero 2048×2048 · Lifestyle 2048×1152 · Collection banner 1600×1000 **T** | Title up to 70 characters, 15 tags |
| **Social Media** | Instagram 1080×1350 **T** · Reels/Story 1080×1920 **T** · Square 1080×1080 **T** · Facebook 1200×630 **T** · Pinterest 1000×1500 **T** | Hook, caption, 15 hashtags |
| **Etsy** | Listing 2400×2000 · Detail 2000×2000 · Shop banner 1600×400 **T** · Shop icon 500×500 | Title up to 140 characters, 13 tags |
| **Gumroad** | Cover 1280×720 **T** · Thumbnail 1200×1200 · Feature card 1280×720 **T** | Title up to 80 characters, 10 tags |
| **eBay** | Gallery 1600×1600 · Angle 1600×1600 · Billboard 1280×290 **T** · Promo 640×640 | Title up to 80 characters, 12 tags |
| **Printify** | Mockup 2048×2048 · Lifestyle 2048×2048 · Print art 3200×4000 at 300 DPI | Title up to 90 characters, 15 tags |
| **Printful** | Mockup 2048×2048 · Promo 1440×2560 **T** · Print art 3000×3000 at 300 DPI | Title up to 90 characters, 15 tags |
| **CafePress** | Apparel 2000×2000 · Poster 2400×3600 **T** · Sticker/card 1400×2200, all at 300 DPI | Title up to 85 characters, 15 tags |
| **Book & Media** | eBook cover 1600×2560 **T** at 300 DPI · Banner 1920×1080 **T** | Title up to 100 characters, 7 keywords |

**How many images?** With *Demo Images Per Pack* at `0`, each pack makes its own set, and extra images are added when you asked for more scenes than there are slots. Set `1` to `12` for an exact number per pack.

Marketplace hero shots on a plain background (Shopify hero, eBay gallery) and print-on-demand artwork keep their own staging, so your scenes go to the other images.

## Install

You need ComfyUI 0.49 or newer.

```bash
cd ComfyUI/custom_nodes
git clone https://github.com/GeekatplayStudio/ComfyUI-Geekatplay-MarketingPacker.git
git clone https://github.com/GeekatplayStudio/ComfyUI-Canvas.git ComfyUI-Geekatplay-Canvas
```

Restart ComfyUI, then drag one of the two workflows into the window. They work the same way and differ only in the model that draws the pictures:

| Workflow | Pictures drawn by |
| --- | --- |
| [`geekatplay_sensenova_marketing_packager.json`](workflows/geekatplay_sensenova_marketing_packager.json) | SenseNova U1.6 |
| [`geekatplay_ideogram_marketing_packager.json`](workflows/geekatplay_ideogram_marketing_packager.json) | Ideogram 4.6 |

In both, SenseNova reads your prompt, plans the scenes and writes the listing text. [Geekatplay Canvas](https://github.com/GeekatplayStudio/ComfyUI-Canvas) is the photo and prompt area in Bay 1.

## Ideogram 4.6 workflow

Bays 1, 2 and 5 work just as in the SenseNova workflow. Bay 3 holds SenseNova, which reads your prompt and writes the listing text. Bay 4 draws the pictures with Ideogram 4.6.

![The Ideogram 4.6 workflow after a run](docs/images/ideogram-workflow.jpg)

In Bay 4, Magic Prompt looks at your photos and rewrites each scene as an Ideogram caption. Ideogram 4.6 then draws the picture in 12 steps, with your photos attached as references. There is nothing to set here.

![Bay 4: Ideogram 4.6 models, Magic Prompt, your photos and the render](docs/images/ideogram-render.jpg)

The same ogre prompt and photo, drawn by Ideogram 4.6 for Social Media and Gumroad:

![Contact sheet of the Ideogram 4.6 campaign](docs/images/ideogram-contact-sheet.jpg)

## Models

| File | Folder in `ComfyUI/models/` | Needed |
| --- | --- | --- |
| [sensenova_u1.6_8b_mot_int8_convrot.safetensors](https://huggingface.co/Comfy-Org/SenseNova-U1/resolve/main/checkpoints/sensenova_u1.6_8b_mot_int8_convrot.safetensors) | `checkpoints/` | Yes: images, Smart Brief and copywriter |
| [sensenova_u1.6_8b_mot_8step_lora_bf16.safetensors](https://huggingface.co/Comfy-Org/SenseNova-U1/resolve/main/loras/sensenova_u1.6_8b_mot_8step_lora_bf16.safetensors) | `loras/` | For Draft Turbo Mode |
| [qwen3.5_9b_qwen_image_2.1_pe_i2i.int8_convrot.safetensors](https://huggingface.co/Comfy-Org/Qwen-Image-2.1/resolve/main/text_encoders/qwen3.5_9b_qwen_image_2.1_pe_i2i.int8_convrot.safetensors) | `text_encoders/` | For the Prompt Enhancer |

The Ideogram workflow also needs these:

| File | Folder in `ComfyUI/models/` |
| --- | --- |
| [ideogram_4.6_int8_convrot.safetensors](https://huggingface.co/ideogram-ai/Ideogram-4.6-dev-Comfy/resolve/main/diffusion_models/ideogram_4.6_int8_convrot.safetensors) (accept the terms on Hugging Face first) | `diffusion_models/` |
| [qwen3vl_8b_int8_convrot.safetensors](https://huggingface.co/Comfy-Org/Qwen3-VL/resolve/main/text_encoders/qwen3vl_8b_int8_convrot.safetensors) | `text_encoders/` |
| [qwen3vl_8b_ideogram_4.6_magic_prompt_lora_bf16.safetensors](https://huggingface.co/ideogram-ai/Ideogram-4.6-dev-Comfy/resolve/main/loras/qwen3vl_8b_ideogram_4.6_magic_prompt_lora_bf16.safetensors) | `loras/` |
| [flux2-vae.safetensors](https://huggingface.co/Comfy-Org/flux2-dev/resolve/main/split_files/vae/flux2-vae.safetensors) | `vae/` |

It doesn't need the SenseNova Turbo LoRA.

Built and tested on an RTX 3090 with 24 GB.

## The Product Brief, field by field

Every field is optional. A filled-in value that came from the AI stays automatic and is replaced by your next prompt. Once you edit it, it's yours and stays. Clear it to go back to automatic, or type `-` for none.

| Field | Where it shows up |
| --- | --- |
| **Product Type / Template** | Look of the campaign. *Auto* picks one from your prompt |
| **Product Name** | Headline on ads, listing titles |
| **Price** | Price badge on ads, listing text |
| **Slogan / Offer** | Second line on ads |
| **Must Mention** | Small line on ads, and always in the listing text, such as "STL download only" |
| **Brand** | Brand credit on social, Etsy, Gumroad and book images |
| **Draft Turbo Mode** | On for quick previews, off for final quality. SenseNova only |
| **Stage #1 Prompt Enhancer** | Writes a detailed image prompt for each picture |
| **AI Copywriter** | Listing text by AI, or simple built-in text when off |

*Show advanced inputs* adds the description, visual style, output folder, price badge switch, the self-correction setting and **Image Model**. Each workflow sets Image Model to match its model, so leave it as it is.

Prefer to do it by hand? Turn off **Read My Prompt** on Smart Brief. Only your typed fields and the template are used, and no AI reads the prompt.

## Templates

Eighteen product types plus *Custom*: beaded jewelry, fine jewelry, 3D prints, books, clothing, cosmetics, perfume, essential oils, watches, shoes, food, cakes, drinks, ceramics, candles, leather, tech and digital products.

- **With a prompt**, a template you pick sets the visual style. Your prompt decides everything else.
- **Without a prompt**, it also supplies the product text and staging. Template text describes a typical product ("18k gold", "dishwasher-safe"), so check it against yours.

Edit [`prompt_templates.json`](prompt_templates.json) to add your own, and [`platforms.json`](platforms.json) to change sizes.

## Speed and quality

| Mode | Settings | Use it for |
| --- | --- | --- |
| **Draft Turbo on** | 8 steps with the Turbo LoRA | Trying ideas |
| **Draft Turbo off** | 50 steps, plus up to 4 self-correction passes on images with text | Final images |

The pack on this page (8 draft images, prompt enhancer and copywriter on) took 21 minutes on an RTX 3090 that was sharing its memory with another program. Final quality takes several times longer.

**Ideogram 4.6** has no draft mode. It draws each picture in 12 steps at about 1 megapixel, and the export step resizes it to each shop's size. The same 8-image pack took 18 minutes with it.

## What lands in the output folder

```text
ComfyUI/output/<product name>/
├── gumroad/                          one folder per shop
│   ├── cover_hero.png ...            images at exact size
│   ├── product_listing.txt           copy and paste
│   └── listing_copy.md / .json
├── ALL_PLATFORMS_LISTING_COPY.txt
├── contact_sheet.png
├── README_MANIFEST.md
└── <product name>_full_pack.zip
```

<img src="docs/images/results.jpg" width="720" alt="Bay 5: export node, contact sheet and listing text">

## Nodes

All under **Geekatplay Studio/Marketing Packager**.

| Node | What it does |
| --- | --- |
| **Target Vendors & Media Pack Selector** | Shop switches, images per pack, crop or pad |
| **Multi-Reference Product Pack** | Collects up to 8 photos from sockets or an input subfolder |
| **Smart Brief (Reads Your Prompt)** | Turns the prompt and photos into brief fields and scenes |
| **Product Brief & Prompt Template Console** | Merges typed fields, prompt and template into the campaign plan |
| **Asset Prompt Builder** | Prompt, size and seed for one image |
| **Multimodal LLM Enhancer / Copywriter** | Runs the prompt enhancer and the copywriter |
| **Attach Multi-References** | Adds the photos to the SenseNova conditioning |
| **Select Final Pass** | Takes the last self-correction result |
| **Marketplace Copywriter** | Fits the AI text to each shop's limits |
| **Marketing Packager & ZIP Export** | Resizes, saves, builds the contact sheet and ZIP |

## Good to know

- **Check images and text before you publish.** Drafts sometimes repeat a word in a headline or put stray letters in a clean shot, and the copywriter can add a claim of its own.
- **New angles need photos.** From a single photo, side and back views mostly keep the photographed pose or come out distorted. Add a side and a back photo if you need those views.
- **Check the Campaign Plan.** It lists every picture before rendering. The AI sometimes adds a detail or merges two scenes. Rephrase the prompt or change the Smart Brief seed.
- **Ideogram 4.6 license.** Its model card says commercial use is allowed only under US$1M annual revenue. Read the Ideogram 4.6 Non-Commercial license on Hugging Face before you sell with it.
- **People** are kept similar from picture to picture, but not identical.
- **The built-in enhancer** (*Use Dedicated PE LLM* off) often returns nothing. The plain structured prompt is used then.

## Troubleshooting

| Problem | Fix |
| --- | --- |
| "Nothing to work from yet" | Write a prompt, drop a photo or pick a template |
| The wrong price, name or slogan | Type the right one in the Product Brief. It overrides the AI |
| Smart Brief misread the prompt | Change its seed under *Show advanced inputs*, or say it more directly |
| An old value keeps coming back | You typed it, so it stays. Clear the field |
| Every image takes minutes | Close other programs that use the GPU, or turn off the Prompt Enhancer |
| Canvas is missing in Bay 1 | Install [Geekatplay Canvas](https://github.com/GeekatplayStudio/ComfyUI-Canvas) |

## Tests

From the pack folder, with the Python that runs ComfyUI:

```bash
python tests/test_marketing_packager.py
```

Geekatplay Canvas must be installed next to this pack.

## License

[MIT](LICENSE) © Geekatplay Studio - Vladimir Chopine. The models have their own licenses.
