# Geekatplay Studio - Vladimir Chopine - geekatplay.com
import asyncio
import importlib.util
import json
import sys
import tempfile
import tomllib
import unittest
import zipfile
from pathlib import Path
from typing import Any
from unittest import mock

import torch
from PIL import Image

PKG_ROOT = Path(__file__).resolve().parent.parent
COMFY_ROOT = PKG_ROOT.parents[1]
CANVAS_ROOT = PKG_ROOT.parent / "ComfyUI-Geekatplay-Canvas"
WORKFLOW_PATH = PKG_ROOT / "workflows" / "geekatplay_sensenova_marketing_packager.json"
IDEOGRAM_WORKFLOW_PATH = PKG_ROOT / "workflows" / "geekatplay_ideogram_marketing_packager.json"

if str(COMFY_ROOT) not in sys.path:
    sys.path.insert(0, str(COMFY_ROOT))
if str(PKG_ROOT) not in sys.path:
    sys.path.append(str(PKG_ROOT))

import packager  # noqa: E402


def _load_comfy_nodes_module() -> Any:
    return importlib.import_module("nodes")


def _ensure_prompt_server() -> None:
    from server import PromptServer

    if not hasattr(PromptServer, "instance"):
        class _DummyRoutes:
            def get(self, *a, **k):
                return lambda fn: fn

            def post(self, *a, **k):
                return lambda fn: fn

        class _InitServer:
            routes = _DummyRoutes()

        setattr(PromptServer, "instance", _InitServer())


def _load_package_module() -> Any:
    mod_name = "ComfyUI_Geekatplay_MarketingPacker"
    if mod_name in sys.modules:
        return sys.modules[mod_name]
    _ensure_prompt_server()
    spec = importlib.util.spec_from_file_location(mod_name, str(PKG_ROOT / "__init__.py"))
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = mod
    spec.loader.exec_module(mod)
    return mod


def _load_canvas_node() -> list[Any]:
    _ensure_prompt_server()
    mod_name = "ComfyUI_Geekatplay_Canvas"
    if mod_name in sys.modules:
        mod = sys.modules[mod_name]
    else:
        spec = importlib.util.spec_from_file_location(mod_name, str(CANVAS_ROOT / "__init__.py"))
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        sys.modules[mod_name] = mod
        spec.loader.exec_module(mod)
    ext = asyncio.run(mod.comfy_entrypoint())
    return asyncio.run(ext.get_node_list())


def _workflow_to_api_prompt(workflow: dict, *, unmute_ids: set[int] | None = None, overrides: dict[int, dict] | None = None) -> dict:
    unmute_ids = unmute_ids or set()
    overrides = overrides or {}
    links = {l[0]: l for l in workflow["links"]}
    muted_ids = {n["id"] for n in workflow["nodes"] if n.get("mode") == 2 and n["id"] not in unmute_ids}
    ui_only = {"MarkdownNote"}
    prompt = {}
    for n in workflow["nodes"]:
        nid = n["id"]
        ntype = n["type"]
        if nid in muted_ids or ntype in ui_only:
            continue
        inputs = {}
        if n.get("widgets_values_named"):
            for k, v in n["widgets_values_named"].items():
                if k != "control_after_generate":
                    inputs[k] = v
        if nid in overrides:
            inputs.update(overrides[nid])
        for inp in n.get("inputs", []):
            lid = inp.get("link")
            if lid is not None:
                _, src_id, src_slot, _, _, _ = links[lid]
                if src_id in muted_ids:
                    continue
                inputs[inp["name"]] = [str(src_id), src_slot]
        prompt[str(nid)] = {"class_type": ntype, "inputs": inputs}
    return prompt


class TestGeekatplayMarketingPackager(unittest.TestCase):
    nodes_mod: Any
    pkg_mod: Any
    custom_nodes: list[Any]

    @classmethod
    def setUpClass(cls):
        comfy_nodes = _load_comfy_nodes_module()
        cls.nodes_mod = comfy_nodes
        asyncio.run(comfy_nodes.init_extra_nodes(init_custom_nodes=False))
        cls.pkg_mod = _load_package_module()
        ext = asyncio.run(cls.pkg_mod.comfy_entrypoint())
        cls.custom_nodes = asyncio.run(ext.get_node_list())
        for node_cls in cls.custom_nodes:
            comfy_nodes.NODE_CLASS_MAPPINGS[node_cls.GET_SCHEMA().node_id] = node_cls
        for canvas_cls in _load_canvas_node():
            comfy_nodes.NODE_CLASS_MAPPINGS[canvas_cls.GET_SCHEMA().node_id] = canvas_cls

    def test_platforms_json_schema_including_social_media(self):
        registry = packager.load_platforms_registry()
        platforms = registry["platforms"]
        self.assertIn("social_media", platforms)
        for key in packager.PLATFORM_KEYS:
            self.assertIn(key, platforms)
            pspec = platforms[key]
            self.assertTrue(pspec["display_name"])
            self.assertTrue(pspec["assets"])
            for asset in pspec["assets"]:
                self.assertEqual(asset["gen_width"] % packager.SENSENOVA_STEP, 0)
                self.assertEqual(asset["gen_height"] % packager.SENSENOVA_STEP, 0)
                self.assertLessEqual(asset["gen_width"] * asset["gen_height"], 4_500_000)
                self.assertGreater(asset["export_width"], 0)
                self.assertGreater(asset["export_height"], 0)
                self.assertIn(asset["format"].upper(), packager.ALLOWED_FORMATS)
                self.assertTrue(asset["style_directive"])
                self.assertTrue(asset["safe_zone_note"])

        social_assets = platforms["social_media"]["assets"]
        self.assertEqual(len(social_assets), 5)
        self.assertTrue(all(a["allow_text"] is True for a in social_assets))

        # Test both smart_center_crop and contain_with_pad resize modes
        src = Image.new("RGB", (800, 600), (40, 80, 120))
        cropped = packager.resize_and_safe_crop(src, 400, 500, "smart_center_crop (fill exact frame)")
        padded = packager.resize_and_safe_crop(src, 400, 500, "contain_with_pad (preserve full image, zero crop)")
        self.assertEqual(cropped.size, (400, 500))
        self.assertEqual(padded.size, (400, 500))
        self.assertEqual(padded.getpixel((5, 5)), (248, 248, 248))

    def test_comfy_registry_pyproject_and_branding(self):
        pyproject = tomllib.loads((PKG_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        self.assertEqual(pyproject["project"]["name"], "geekatplay-marketing-packager")
        self.assertEqual(pyproject["project"]["dependencies"], [])
        self.assertIn("Vladimir Chopine", pyproject["project"]["authors"][0]["name"])
        self.assertIn("Geekatplay Studio", pyproject["project"]["authors"][0]["name"])
        self.assertEqual(pyproject["tool"]["comfy"]["PublisherId"], "geekatplay")
        self.assertTrue(pyproject["tool"]["comfy"]["DisplayName"])
        self.assertTrue((PKG_ROOT / "LICENSE").is_file())
        self.assertTrue((PKG_ROOT / "README.md").is_file())
        self.assertTrue((PKG_ROOT / "requirements.txt").is_file())
        self.assertTrue((PKG_ROOT / ".github" / "workflows" / "publish_action.yml").is_file())
        self.assertTrue((PKG_ROOT / "prompt_templates.json").is_file())
        self.assertTrue((PKG_ROOT / "docs" / "CIVITAI_SUBMISSION.md").is_file())

    def test_prompt_templates_images_per_pack_and_price_badge(self):
        templates = packager.load_prompt_templates()
        names = packager.get_template_names()
        self.assertGreaterEqual(len(names), 19)
        self.assertEqual(names[0], "Custom (Use My Own Inputs Below)")
        for name in names:
            self.assertIn(name, templates)
            if name != "Custom (Use My Own Inputs Below)":
                tpl = templates[name]
                self.assertTrue(tpl["product_name"])
                self.assertIn("[Your Item]", tpl["product_description"])
                self.assertIn("[Your Price]", tpl["creative_direction"])
                self.assertTrue(tpl["visual_style"])

        # Placeholder replacement for [Your Item], [Your Brand], [Your Name], [Your Price], [Your Offer]
        brief = packager.resolve_brief(
            template_name="Handmade Beaded Jewelry & Bracelets",
            typed={"product_name": "Lumina Amethyst Bracelet", "brand_name": "Geekatplay Studio", "item_price": "$48", "tagline_or_offer": "Free Gift Box"},
            ai_brief={},
        )
        desc, cdir, vstyle = brief["product_description"], brief["creative_direction"], brief["visual_style"]
        self.assertEqual(brief["product_name"], "Lumina Amethyst Bracelet")
        self.assertEqual(brief["item_price"], "$48")
        self.assertEqual(brief["tagline_or_offer"], "Free Gift Box")
        self.assertIn("Lumina Amethyst Bracelet", desc)
        self.assertIn("Geekatplay Studio", desc)
        self.assertIn("$48", cdir)
        self.assertNotIn("[Your Item]", desc)
        self.assertNotIn("[Your Brand]", desc)
        self.assertNotIn("[Your Price]", cdir)
        self.assertTrue(vstyle)

        # images_per_pack: trim (< default) and expand (> default with _v2.. variation directives)
        registry = packager.load_platforms_registry()
        _, trimmed_tasks = packager.build_campaign_plan(
            registry=registry,
            selected_platforms=["shopify", "social_media"],
            product_name="Lumina Amethyst Bracelet",
            tagline_or_offer="Free Gift Box",
            product_description=desc,
            creative_direction=cdir,
            visual_style=vstyle,
            output_folder_name="trim_test",
            draft_turbo_mode=True,
            has_reference_image=False,
            item_price="$48",
            show_price_on_image=True,
            images_per_pack=2,
        )
        self.assertEqual(len(trimmed_tasks), 4)

        plan_exp, expanded_tasks = packager.build_campaign_plan(
            registry=registry,
            selected_platforms=["shopify"],
            product_name="Lumina Amethyst Bracelet",
            tagline_or_offer="Free Gift Box",
            product_description=desc,
            creative_direction=cdir,
            visual_style=vstyle,
            output_folder_name="expand_test",
            draft_turbo_mode=False,
            has_reference_image=False,
            item_price="$48",
            show_price_on_image=True,
            images_per_pack=5,
        )
        self.assertEqual(len(expanded_tasks), 5)
        slot_names = [t["slot_name"] for t in expanded_tasks]
        self.assertEqual(len(set(slot_names)), 5)
        self.assertTrue(any("_v2" in s for s in slot_names))
        self.assertTrue(any("Variation angle:" in t["style_directive"] for t in expanded_tasks))

        # Price badge must appear ONLY on allow_text=True slots, never on clean hero shots
        for t in expanded_tasks:
            pe_req, _ = packager.build_pe_prompt_and_system(t)
            pos, _ = packager.build_asset_prompts(t)
            if t["allow_text"]:
                self.assertIn('"$48"', pe_req)
                self.assertIn('"$48"', pos)
            else:
                self.assertNotIn('"$48"', pos)
                self.assertIn("FORBIDDEN", pe_req)

        # Verify plain-text listing renderer includes price, title, bullets, description, and tags
        bundle, _ = packager.synthesize_copy_bundle(plan_exp, "")
        txt = packager.render_platform_copy_txt(bundle["platforms"]["shopify"])
        self.assertIn("ITEM PRICE:\n$48", txt)
        self.assertIn("PRODUCT TITLE (", txt)
        self.assertIn("KEY FEATURE BULLETS:", txt)
        self.assertIn("PRODUCT DESCRIPTION:", txt)
        self.assertIn("SEO SEARCH TAGS (", txt)

    def _run_brief(self, vendors=("shopify", "social_media"), **overrides) -> tuple[dict, list[dict]]:
        brief = next(c for c in self.custom_nodes if c.GET_SCHEMA().node_id == "SenseNovaPlatformSelector")
        inputs = {
            "vendor_selection": json.dumps({"selected_platforms": vendors, "images_per_pack": 0, "resize_mode": "smart_center_crop (fill exact frame)"}),
            "prompt_template": "Handmade Beaded Jewelry & Bracelets",
            "product_name": "Red Mug for the Home",
            "item_price": "$48",
            "show_price_on_image": True,
            "tagline_or_offer": "Free Gift Box",
            "must_mention": "",
            "brand_name": "Clay & Co",
            "product_description": "",
            "visual_style": "",
            "output_folder_name": "t",
            "draft_turbo_mode": True,
            "enable_prompt_enhancer": True,
            "use_dedicated_pe_llm": True,
            "ai_copywriter_enabled": True,
            "base_seed": 42,
        }
        out = brief.execute(**{**inputs, **overrides}).args
        return json.loads(out[0]), [json.loads(t) for t in out[1]]

    def test_blank_fields_are_never_invented(self):
        for name in packager.get_template_names()[1:]:
            plan, tasks = self._run_brief(prompt_template=name, item_price="", tagline_or_offer="", brand_name="")
            bundle, _ = packager.synthesize_copy_bundle(plan, "")
            prompts = [p for t in tasks for p in (*packager.build_asset_prompts(t), *packager.build_pe_prompt_and_system(t)[:1])]
            listing = "".join(packager.render_platform_copy_txt(e) for e in bundle["platforms"].values())
            for text in [*prompts, listing, packager.build_vlm_copy_prompt(plan)]:
                for invented in ("$48", "Limited Artisan Release", "Free Shipping", "Geekatplay", "[Your"):
                    self.assertNotIn(invented, text, name)
            self.assertNotIn("ITEM PRICE", listing)
            self.assertNotIn("OFFER / TAGLINE", listing)

    def test_typed_beats_prompt_beats_template(self):
        prints = "3D Printed Miniatures, Props & Desk Organizers"
        ai = {"category": prints, "product_name": "Ogre STL", "item_price": "$9.95", "tagline_or_offer": "Play Together", "product_description": "A printable ogre."}
        plan, _ = self._run_brief(prompt_template="Auto (Match My Prompt)", product_name="", item_price="$12", tagline_or_offer="-", brand_name="", output_folder_name="", ai_brief=json.dumps(ai))
        self.assertEqual(plan["template_name"], prints)
        self.assertEqual((plan["product_name"], plan["item_price"], plan["tagline_or_offer"]), ("Ogre STL", "$12", ""))
        self.assertEqual(plan["product_description"], "A printable ogre.")
        self.assertEqual(plan["output_folder_name"], "Ogre_STL")

        for name in packager.get_template_names()[1:]:
            plan, _ = self._run_brief(prompt_template=name, product_name="", item_price="", tagline_or_offer="", brand_name="")
            tpl = packager.load_prompt_templates()[name]
            self.assertEqual(plan["product_name"], tpl["product_name"])
            self.assertEqual(plan["visual_style"], tpl["visual_style"])
            self.assertNotIn("[Your", json.dumps(plan))
        with self.assertRaisesRegex(ValueError, "Nothing to work from"):
            self._run_brief(prompt_template="Auto (Match My Prompt)", product_name="", item_price="", tagline_or_offer="", brand_name="")

    def test_every_requested_scene_gets_a_picture(self):
        scenes = [{"people": "a tall man" if i > 2 else "", "scene": f"scene {i}"} for i in range(5)]
        expected = {"scene 0", "scene 1", "scene 2", "scene 3. People: a tall man", "scene 4. People: a tall man"}
        for vendors in (["gumroad"], ["ebay"], ["shopify", "social_media"], ["cafepress"], list(packager.PLATFORM_KEYS)):
            plan, tasks = packager.build_campaign_plan(
                registry=packager.load_platforms_registry(), selected_platforms=vendors, product_name="Ogre", tagline_or_offer="",
                product_description="Ogre", must_mention="STL download only", scenes=scenes,
            )
            self.assertEqual({t["scene"] for t in tasks} - {""}, expected, vendors)
            for t in tasks:
                if t["platform"] == "ebay" and t["slot_name"] == "gallery_main":
                    self.assertEqual(t["scene"], "")
                for text in (packager.build_asset_prompts(t)[0], packager.build_pe_prompt_and_system(t)[0]):
                    self.assertEqual(t["scene"] in text, True)
                    self.assertEqual('"STL download only"' in text, t["allow_text"])
            bundle, _ = packager.synthesize_copy_bundle(plan, "")
            self.assertTrue(all("STL download only" in e["description"] for e in bundle["platforms"].values()))

    def test_ai_brief_parsing_drops_made_up_facts(self):
        notes = "ogre model, price 9.95, slogan play together"
        raw = '{"category": "Nope", "product_name": "Ogre", "item_price": "$9.95", "brand_name": "Acme", "selling_points": ["fun"], "product_description": "cut o'
        self.assertEqual(packager.parse_ai_brief(raw, notes), {"product_name": "Ogre", "item_price": "$9.95", "selling_points": ["fun"]})
        self.assertNotIn("item_price", packager.parse_ai_brief('{"item_price": "$48"}', notes))
        self.assertEqual(packager.parse_ai_brief("sorry", notes), {})
        self.assertEqual(packager.parse_ai_scenes('[{"people": "a man", "scene": "a"}, {"people": "", "scene": "b"}, {"peo'), [{"people": "a man", "scene": "a"}, {"people": "", "scene": "b"}])

    def test_canvas_layout_lines_are_not_part_of_the_prompt(self):
        canvas = (
            "Create one single, seamless, full-frame image of a new scene. Take only the subjects from the pictures, not their backgrounds.\n"
            "The subject of @image1 appears once, at the center of the frame. Keep its identity and details.\n"
        )
        self.assertEqual(packager.clean_seller_prompt(canvas), "")
        self.assertEqual(packager.clean_seller_prompt(canvas + "sell this ogre, 9.95"), "sell this ogre, 9.95")

    def test_price_only_reaches_slots_that_show_it(self):
        for name in packager.get_template_names()[1:]:
            _, tasks = self._run_brief(prompt_template=name)
            for t in tasks:
                for prompt in (packager.build_asset_prompts(t)[0], packager.build_pe_prompt_and_system(t)[0]):
                    self.assertEqual("$48" in prompt, t["allow_text"], f"{name}: {t['slot_name']}")
            _, tasks = self._run_brief(prompt_template=name, show_price_on_image=False)
            for t in tasks:
                self.assertNotIn("$48", packager.build_asset_prompts(t)[0] + packager.build_pe_prompt_and_system(t)[0])

    def test_canvas_brief_does_not_repeat_the_compiled_prompt(self):
        plan, _ = self._run_brief(canvas_prompt="Stage @image1 on slate.", canvas_brief="Attached image 1 is a screenshot of the user's canvas")
        self.assertIn("Stage @image1 on slate.", plan["creative_direction"])
        self.assertNotIn("screenshot", plan["creative_direction"])

    def test_repeated_reference_tags_collapse(self):
        text = "Campaign from @image1, @image2, and @image3: stage @image1"
        self.assertEqual(packager.translate_at_image_tags(text, 0), "Campaign from the product: stage the product")
        self.assertEqual(packager.translate_at_image_tags(text, 1), "Campaign from image 1: stage image 1")
        self.assertEqual(packager.translate_at_image_tags(text, 3), "Campaign from image 1, image 2, and image 3: stage image 1")

    def test_truncated_ai_copy_keeps_finished_platforms(self):
        plan, _ = self._run_brief(vendors=("shopify", "social_media", "etsy"))
        entry = {"title": "AI title", "bullets": ["a", "b", "c", "d", "e"], "description": "AI text", "tags": ["x"]}
        reply = "```json\n" + json.dumps({k: entry for k in ("shopify", "social_media", "etsy")})
        bundle, _ = packager.synthesize_copy_bundle(plan, reply[: reply.index('"etsy"') + 40])
        sources = {k: v["source"] for k, v in bundle["platforms"].items()}
        self.assertEqual(sources, {"shopify": "sensenova_vlm", "social_media": "sensenova_vlm", "etsy": "structured_template"})
        for e in bundle["platforms"].values():
            self.assertFalse({"for", "the", "and", "#for", "#the", "#and"} & set(e["tags"]))

    def test_copy_preview_and_trimmed_titles_are_clean(self):
        plan, _ = self._run_brief()
        _, preview = packager.synthesize_copy_bundle(plan, "")
        self.assertEqual(preview.count("\n---\n"), len(plan["selected_platforms"]))
        self.assertEqual(packager._trim_text("Amethyst Bracelet | Free Gift Box & Shipping", 38), "Amethyst Bracelet | Free Gift Box")

    def test_long_hashtags_drop_whole_words(self):
        plan, _ = self._run_brief()
        entry = {"title": "T", "tags": ["faceted amethyst gemstone bracelet", "#Women's Gift", "x" * 40]}
        bundle, _ = packager.synthesize_copy_bundle(plan, json.dumps({"social_media": entry}))
        self.assertEqual(bundle["platforms"]["social_media"]["tags"][:2], ["#facetedamethystgemstone", "#womensgift"])
        self.assertFalse([t for t in bundle["platforms"]["social_media"]["tags"] if "xxx" in t])

    def test_unfinished_reasoning_falls_back(self):
        textgen = next(c for c in self.custom_nodes if c.GET_SCHEMA().node_id == "SenseNovaMultimodalTextGen")
        pkg_nodes = sys.modules["ComfyUI_Geekatplay_MarketingPacker.nodes"]
        for raw, expected in (("<think>still thinking", "FB"), ("<think>a</think> answer", "answer"), ("answer", "answer"), ("answer\n\nWait — the rule says", "answer")):
            with mock.patch.object(pkg_nodes, "_generate_text", return_value=raw):
                out = textgen.execute(enabled=True, prompt="p", fallback_text="FB", clip=mock.MagicMock())
            self.assertEqual(out.args[0], expected)
        for prompt_end, expected in (("<think>\n", "FB"), ("assistant\n", "direct answer")):
            clip = mock.MagicMock()
            clip.tokenize.return_value = {"llm": [[(1, 1.0), (2, 1.0)]]}
            clip.decode.return_value = prompt_end
            with mock.patch.object(pkg_nodes, "_generate_text", return_value="direct answer"):
                out = textgen.execute(enabled=True, prompt="p", fallback_text="FB", clip=clip, thinking=True)
            self.assertEqual(out.args[0], expected)
        with mock.patch.object(pkg_nodes, "_generate_text", return_value='{"prompt": "A cover with \\"Ogre\\" on it.", "type": "edit"}'):
            self.assertEqual(textgen.execute(enabled=True, prompt="p", clip=clip).args[0], 'A cover with "Ogre" on it.')

    def test_v3_extension_registration(self):
        node_ids = [cls.GET_SCHEMA().node_id for cls in self.custom_nodes]
        self.assertEqual(
            node_ids,
            [
                "SenseNovaVendorSelector",
                "SenseNovaReferencePack",
                "SenseNovaAttachReferences",
                "SenseNovaMultimodalTextGen",
                "SenseNovaPromptBrief",
                "SenseNovaPlatformSelector",
                "SenseNovaAssetPromptBuilder",
                "SenseNovaSelectFinalImage",
                "SenseNovaCopyGenerator",
                "SenseNovaPackagerExporter",
            ],
        )
        for cls in self.custom_nodes:
            self.assertEqual(cls.GET_SCHEMA().category, "Geekatplay Studio/Marketing Packager")

    def test_multi_reference_pack_pe_translation_and_security(self):
        translated = packager.translate_at_image_tags("Put @image1 on pedestal, show @image 2 clasp, wear @image3 on wrist", 3)
        self.assertIn("image 1", translated)
        self.assertIn("image 2", translated)
        self.assertIn("image 3", translated)

        with tempfile.TemporaryDirectory() as tmp:
            input_root = Path(tmp)
            bracelets_dir = input_root / "bracelets"
            bracelets_dir.mkdir()
            for i in range(1, 4):
                Image.new("RGBA", (2200, 1600), (80 * i, 40, 180, 200)).save(bracelets_dir / f"bead_{i}.png")

            folder_imgs = packager.load_reference_images_from_subfolder(input_root, "bracelets")
            self.assertEqual(len(folder_imgs), 3)

            pack = packager.build_reference_pack(
                connected_images=[],
                folder_images=folder_imgs,
                reference_notes="@image1: main amethyst bracelet\n@image2: gold clasp\n@image3: worn on wrist",
            )
            self.assertEqual(pack["count"], 3)
            self.assertTrue(pack["has_references"])
            for t in pack["tensors"]:
                self.assertEqual(t.shape[3], 3)
                self.assertLessEqual(max(t.shape[1], t.shape[2]), 1024)
                self.assertEqual(t.shape[1] % 32, 0)
                self.assertEqual(t.shape[2] % 32, 0)

            with self.assertRaises(ValueError):
                packager.load_reference_images_from_subfolder(input_root, "../../Windows")
            with self.assertRaises(ValueError):
                packager.resolve_contained_path(input_root, "..", "outside.txt")

        with self.assertRaises(ValueError):
            packager.resolve_platforms_file(r"C:\Windows\System32\drivers\etc\hosts")

        registry = packager.load_platforms_registry()
        plan, tasks = packager.build_campaign_plan(
            registry=registry,
            selected_platforms=list(packager.PLATFORM_KEYS),
            product_name="Lumina Amethyst Bead Bracelet",
            tagline_or_offer="Handmade Jewelry — Free Gift Box",
            product_description="Hand-strung glowing amethyst and 18k gold spacer bead bracelet.",
            creative_direction="Stage @image1 on a travertine jewelry pedestal with glowing beads; show @image3 on model wrist.",
            visual_style="Luxury commercial jewelry photography",
            output_folder_name="../unsafe/lumina_pack",
            draft_turbo_mode=False,
            has_reference_image=True,
            reference_catalog=pack["catalog"],
        )
        self.assertEqual(len(tasks), 30)
        self.assertNotIn("..", plan["output_folder_name"])

        for t in tasks:
            pe_req, pe_sys = packager.build_pe_prompt_and_system(t)
            pos, _neg = packager.build_asset_prompts(t)
            self.assertIn("image 1", pe_req)
            self.assertIn("Multi-Reference", pe_sys)
            if t["allow_text"]:
                self.assertIn('"Lumina Amethyst Bead Bracelet"', pe_req)
                self.assertIn('"Lumina Amethyst Bead Bracelet"', pos)
                self.assertTrue(t["use_self_correction"])
            else:
                self.assertIn("FORBIDDEN", pe_req)
                self.assertIn("no text", pos.lower())
                self.assertFalse(t["use_self_correction"])

        bundle, md = packager.synthesize_copy_bundle(plan, "")
        self.assertEqual(len(bundle["platforms"]["etsy"]["tags"]), 13)
        self.assertTrue(all(len(tag) <= 20 for tag in bundle["platforms"]["etsy"]["tags"]))
        self.assertEqual(len(bundle["platforms"]["social_media"]["tags"]), 15)
        self.assertTrue(all(tag.startswith("#") for tag in bundle["platforms"]["social_media"]["tags"]))
        self.assertLessEqual(len(bundle["platforms"]["ebay"]["title"]), 80)
        self.assertIn("Geekatplay Studio - Vladimir Chopine", md)

    def test_ideogram_plan_renders_near_1mp_without_self_correction(self):
        plan, tasks = packager.build_campaign_plan(
            registry=packager.load_platforms_registry(), selected_platforms=["shopify", "social_media"], product_name="Ogre",
            tagline_or_offer="Play together", product_description="Ogre", draft_turbo_mode=False, image_model="Ideogram 4.6",
        )
        for t in tasks:
            self.assertEqual((t["gen_width"] % 32, t["gen_height"] % 32), (0, 0))
            self.assertLess(abs(t["gen_width"] * t["gen_height"] / packager.IDEOGRAM_TARGET_PIXELS - 1), 0.1)
            self.assertFalse(t["use_self_correction"])
        self.assertIn("Ideogram 4.6 (12 steps", packager.format_plan_summary(plan))
        bundle, preview = packager.synthesize_copy_bundle(plan, "")
        self.assertIn("Ideogram 4.6 Marketing Packager", bundle["generator"])
        self.assertIn("Ideogram 4.6 Marketing Packager", preview)
        pe_request, pe_system = packager.build_pe_prompt_and_system(tasks[0])
        self.assertIn("Ideogram 4.6", pe_system)
        self.assertNotIn("SenseNova", pe_system + pe_request)

    def test_workflow_layout_widget_sync_and_comfyui_validation(self):
        models = {
            WORKFLOW_PATH: ["sensenova_u1.6_8b_mot_int8_convrot", "sensenova_u1.6_8b_mot_8step_lora_bf16", "qwen3.5_9b_qwen_image_2.1_pe_i2i.int8_convrot"],
            IDEOGRAM_WORKFLOW_PATH: [
                "sensenova_u1.6_8b_mot_int8_convrot", "qwen3.5_9b_qwen_image_2.1_pe_i2i.int8_convrot", "ideogram_4.6_int8_convrot",
                "qwen3vl_8b_int8_convrot", "qwen3vl_8b_ideogram_4.6_magic_prompt_lora_bf16", "flux2-vae",
            ],
        }
        for path, names in models.items():
            with self.subTest(workflow=path.name):
                self._check_workflow(json.loads(path.read_text(encoding="utf-8")), names)

    def _check_workflow(self, wf, model_names):
        from execution import validate_prompt

        self.assertEqual(wf["extra"]["geekatplay_brand"]["author"], "Vladimir Chopine")

        # 1. Verify the embedded HuggingFace models
        urls = [m["url"] for n in wf["nodes"] for m in n["properties"].get("models", [])]
        self.assertEqual(sorted(u.rsplit("/", 1)[1] for u in urls), sorted(f"{name}.safetensors" for name in model_names))

        # 2. Verify ZERO node overlaps INCLUDING 34px title bar + 20px vertical buffer!
        all_nodes = wf["nodes"]
        for i, a in enumerate(all_nodes):
            ax0, ay0 = a["pos"][0], a["pos"][1] - 34
            ax1, ay1 = a["pos"][0] + a["size"][0], a["pos"][1] + a["size"][1] + 20
            for b in all_nodes[i + 1 :]:
                bx0, by0 = b["pos"][0], b["pos"][1] - 34
                bx1, by1 = b["pos"][0] + b["size"][0], b["pos"][1] + b["size"][1] + 20
                overlap = ax0 < bx1 and ax1 > bx0 and ay0 < by1 and ay1 > by0
                self.assertFalse(overlap, f"Visual overlap between N{a['id']} ({a['type']}) and N{b['id']} ({b['type']})")

        # 3. Verify EVERY custom V3 node's widgets_values matches the live schema, in the frontend's order:
        #    required inputs first, then optional. Frontends without widgets_values_named restore by position.
        widget_types = {"STRING", "INT", "FLOAT", "BOOLEAN", "COMBO", "GAP_CANVAS"}
        custom_ids = {cls.GET_SCHEMA().node_id for cls in self.custom_nodes}
        for n in all_nodes:
            nt = n["type"]
            if nt not in custom_ids:
                continue
            schema = self.nodes_mod.NODE_CLASS_MAPPINGS[nt].GET_SCHEMA()
            expected = []
            for inp in sorted(schema.inputs, key=lambda i: bool(i.optional)):
                if getattr(inp, "force_input", False):
                    continue
                if inp.io_type in widget_types:
                    expected.append(inp.id)
                    if getattr(inp, "control_after_generate", False):
                        expected.append("control_after_generate")
            actual = n.get("widgets_values") or []
            self.assertEqual(len(actual), len(expected), f"Widget count mismatch on N{n['id']} ({nt}): expected {expected}, got {actual}")
            named = n.get("widgets_values_named") or {}
            self.assertEqual(actual, [named[k] for k in expected], f"Widget order mismatch on N{n['id']} ({nt})")

        # 4. Verify all links reference valid nodes & slot indices
        node_map = {n["id"]: n for n in all_nodes}
        for lid, src_id, src_slot, dst_id, dst_slot, _ in wf["links"]:
            self.assertIn(src_id, node_map)
            self.assertIn(dst_id, node_map)
            self.assertIn(lid, node_map[src_id]["outputs"][src_slot]["links"])
            self.assertEqual(node_map[dst_id]["inputs"][dst_slot]["link"], lid)

        # 5. Validate full workflow through ComfyUI validate_prompt + nested loop validator
        prompt = _workflow_to_api_prompt(wf)
        valid, err, good_outputs, node_errors = asyncio.run(validate_prompt("wf-valid-v12", prompt, None))
        self.assertTrue(valid, f"Validation failed: err={err}, node_errors={node_errors}")
        self.assertFalse(node_errors)
        self.assertIn("45", good_outputs)

    def test_end_to_end_prompt_executor_with_real_canvas_and_vendor_selector(self):
        import folder_paths
        from comfy_api.latest import io
        from execution import CacheType, PromptExecutor, validate_prompt
        from server import PromptServer

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            canvas_in_dir = tmp_path / "input" / "geekatplay_canvas"
            canvas_in_dir.mkdir(parents=True, exist_ok=True)
            (tmp_path / "output").mkdir(parents=True, exist_ok=True)
            (tmp_path / "temp").mkdir(parents=True, exist_ok=True)
            for idx, color in enumerate([(130, 60, 210), (210, 175, 70), (190, 120, 220)], start=1):
                Image.new("RGB", (1200, 1200), color).save(canvas_in_dir / f"bracelet_{idx}.png")

            class DummyServer:
                client_id = None
                last_node_id = None
                last_prompt_id = None
                sockets_metadata: dict[str, Any] = {}

                def send_sync(self, *args, **kwargs):
                    pass

                def send_progress_text(self, *args, **kwargs):
                    pass

            trace = {
                "lora_loaded": 0,
                "dedicated_pe_loaded": 0,
                "pe_calls": [],
                "copy_calls": [],
                "base_samples": [],
                "sc_samples": [],
                "ref_counts_in_sampler": [],
            }

            class MockClip:
                def __init__(self, kind):
                    self.kind = kind

                def tokenize(self, prompt, images=None, system_prompt="", **kwargs):
                    return {"kind": self.kind, "prompt": prompt, "images": list(images or []), "system_prompt": system_prompt}

                def decode(self, ids):
                    return ""

            def mock_generate_text(clip, tokens, node_id, **kwargs):
                kind = clip.kind
                n_imgs = len(tokens["images"])
                if "Prompt Enhancer" in (tokens.get("system_prompt") or ""):
                    trace["pe_calls"].append((kind, n_imgs))
                    return f"ENHANCED ({kind}, refs={n_imgs}): {tokens['prompt'][:160]}"
                if "campaign brief" in tokens["system_prompt"]:
                    return json.dumps({"category": "Handmade Beaded Jewelry & Bracelets", "product_name": "Lumina Bracelet", "item_price": "$48", "product_description": "A bracelet."})
                if "photo shoots" in tokens["system_prompt"]:
                    return json.dumps([{"people": "", "scene": "The bracelet on slate."}, {"people": "a woman in a white blouse", "scene": "A woman wears the bracelet."}])
                trace["copy_calls"].append((kind, n_imgs))
                sample_json = {
                    "shopify": {
                        "title": "Lumina Amethyst & Gold Bead Bracelet",
                        "bullets": ["Glowing crystal beads", "18k gold clasp", "Handcrafted studio piece", "Gift box included", "Free shipping"],
                        "description": "<p>Handcrafted amethyst and gold bead bracelet.</p>",
                        "tags": [f"bracelet_{i}" for i in range(15)],
                    },
                    "social_media": {
                        "title": "Meet Lumina — Handcrafted Crystal Glow",
                        "bullets": ["Hook 1", "Hook 2", "Hook 3", "Hook 4", "Tap link in bio"],
                        "description": "Hand-strung amethyst & gold glow. Shop now!",
                        "tags": [f"jewelry{i}" for i in range(15)],
                    },
                    "etsy": {
                        "title": "Lumina Handmade Amethyst Gold Bracelet Artisan Gift",
                        "bullets": ["Handmade", "Amethyst", "Gold", "Gift box", "Fast ship"],
                        "description": "Warm handcrafted bracelet.",
                        "tags": [f"etsytag{i}" for i in range(13)],
                    },
                }
                return json.dumps(sample_json)

            class MockCheckpoint:
                @classmethod
                def INPUT_TYPES(cls):
                    return {"required": {"ckpt_name": ("STRING",)}}

                RETURN_TYPES = ("MODEL", "CLIP", "VAE")
                FUNCTION = "run"

                def run(self, ckpt_name):
                    return ({"kind": "base"}, MockClip("sensenova_clip"), {"kind": "vae"})

            class MockLora:
                @classmethod
                def INPUT_TYPES(cls):
                    return {"required": {"model": ("MODEL",), "lora_name": ("STRING",), "strength_model": ("FLOAT",)}}

                RETURN_TYPES = ("MODEL",)
                FUNCTION = "run"

                def run(self, model, lora_name, strength_model):
                    trace["lora_loaded"] += 1
                    return ({"kind": "turbo_lora"},)

            class MockCLIPLoader:
                @classmethod
                def INPUT_TYPES(cls):
                    return {"required": {"clip_name": ("STRING",), "type": ("STRING",), "device": ("STRING",)}}

                RETURN_TYPES = ("CLIP",)
                FUNCTION = "run"

                def run(self, clip_name, type="stable_diffusion", device="default"):
                    trace["dedicated_pe_loaded"] += 1
                    return (MockClip("dedicated_qwen35_pe"),)

            class MockClipEncode:
                @classmethod
                def INPUT_TYPES(cls):
                    return {"required": {"clip": ("CLIP",), "text": ("STRING",)}}

                RETURN_TYPES = ("CONDITIONING",)
                FUNCTION = "run"

                def run(self, clip, text):
                    return ([[torch.zeros((1, 1)), {"prompt": text, "passes": 0}]],)

            class MockEmptyLatent(io.ComfyNode):
                @classmethod
                def define_schema(cls):
                    return io.Schema(
                        node_id="EmptyHiDreamO1LatentImage",
                        inputs=[io.Int.Input("width"), io.Int.Input("height"), io.Int.Input("batch_size", default=1)],
                        outputs=[io.Latent.Output()],
                    )

                @classmethod
                def execute(cls, width, height, batch_size=1):
                    return io.NodeOutput({"samples": torch.full((1, 3, 64, 64), 0.25), "w": width, "h": height})

            class MockSenseNovaCond(io.ComfyNode):
                @classmethod
                def define_schema(cls):
                    return io.Schema(
                        node_id="SenseNovaConditioning",
                        inputs=[
                            io.Clip.Input("clip", optional=True),
                            io.Conditioning.Input("conditioning"),
                            io.Conditioning.Input("negative", optional=True),
                            io.DynamicCombo.Input(
                                "task",
                                options=[
                                    io.DynamicCombo.Option("image", []),
                                    io.DynamicCombo.Option("self-correction", [io.Latent.Input("samples", optional=True)]),
                                ],
                            ),
                            io.Int.Input("max_tokens", default=1024),
                        ],
                        outputs=[
                            io.Conditioning.Output(),
                            io.String.Output(),
                            io.Conditioning.Output(),
                            io.Boolean.Output(),
                        ],
                    )

                @classmethod
                def execute(cls, conditioning, task, max_tokens, clip=None, negative=None):
                    tname = task["task"]
                    meta = dict(conditioning[0][1])
                    if tname == "image":
                        return io.NodeOutput([[conditioning[0][0], meta]], "", negative or [], True)
                    history = list(meta.get("sc_images", []))
                    if task.get("samples") is not None:
                        history.append(task["samples"]["samples"].movedim(1, -1))
                    meta["sc_images"] = history
                    passes_done = len(history)
                    meta["passes"] = passes_done
                    image_requested = passes_done < 2
                    return io.NodeOutput([[conditioning[0][0], meta]], f"pass={passes_done}", negative or [], image_requested)

            class MockKSampler:
                @classmethod
                def INPUT_TYPES(cls):
                    return {
                        "required": {
                            "model": ("MODEL",),
                            "seed": ("INT",),
                            "steps": ("INT",),
                            "cfg": ("FLOAT",),
                            "sampler_name": ("STRING",),
                            "scheduler": ("STRING",),
                            "positive": ("CONDITIONING",),
                            "negative": ("CONDITIONING",),
                            "latent_image": ("LATENT",),
                            "denoise": ("FLOAT",),
                        }
                    }

                RETURN_TYPES = ("LATENT",)
                FUNCTION = "run"

                def run(self, model, seed, steps, cfg, sampler_name, scheduler, positive, negative, latent_image, denoise):
                    meta = positive[0][1]
                    refs = meta.get("reference_latents") or []
                    trace["ref_counts_in_sampler"].append(len(refs))
                    if "sc_images" in meta:
                        trace["sc_samples"].append((model["kind"], steps, cfg, seed))
                        val = 0.4 + 0.5 * min(1, meta["passes"])
                    else:
                        trace["base_samples"].append((model["kind"], steps, cfg, seed))
                        val = 0.6
                    return ({"samples": torch.full((1, 3, 64, 64), val)},)

            class MockVAEDecode:
                @classmethod
                def INPUT_TYPES(cls):
                    return {"required": {"samples": ("LATENT",), "vae": ("VAE",)}}

                RETURN_TYPES = ("IMAGE",)
                FUNCTION = "run"

                def run(self, samples, vae):
                    return (samples["samples"].movedim(1, -1).clamp(0.0, 1.0),)

            class MockInterleaveDecode(io.ComfyNode):
                @classmethod
                def define_schema(cls):
                    return io.Schema(
                        node_id="SenseNovaInterleaveDecode",
                        inputs=[io.Clip.Input("clip"), io.Conditioning.Input("conditioning"), io.Latent.Input("samples", optional=True)],
                        outputs=[io.String.Output(), io.Image.Output(is_output_list=True), io.String.Output()],
                    )

                @classmethod
                def execute(cls, clip, conditioning, samples=None):
                    imgs = list(conditioning[0][1].get("sc_images", []))
                    if samples is not None:
                        imgs.append(samples["samples"].movedim(1, -1))
                    return io.NodeOutput("sc_done", imgs, "")

            overrides = {
                "CheckpointLoaderSimple": MockCheckpoint,
                "LoraLoaderModelOnly": MockLora,
                "CLIPLoader": MockCLIPLoader,
                "CLIPTextEncode": MockClipEncode,
                "EmptyHiDreamO1LatentImage": MockEmptyLatent,
                "SenseNovaConditioning": MockSenseNovaCond,
                "KSampler": MockKSampler,
                "VAEDecode": MockVAEDecode,
                "SenseNovaInterleaveDecode": MockInterleaveDecode,
            }

            pkg_nodes = sys.modules["ComfyUI_Geekatplay_MarketingPacker.nodes"]
            dummy_server: Any = DummyServer()

            with mock.patch.object(PromptServer, "instance", dummy_server, create=True), \
                 mock.patch.object(folder_paths, "get_input_directory", return_value=str(tmp_path / "input")), \
                 mock.patch.object(folder_paths, "get_output_directory", return_value=str(tmp_path / "output")), \
                 mock.patch.object(folder_paths, "get_temp_directory", return_value=str(tmp_path / "temp")), \
                 mock.patch.object(pkg_nodes, "_generate_text", side_effect=mock_generate_text), \
                 mock.patch.dict(self.nodes_mod.NODE_CLASS_MAPPINGS, overrides):

                wf = json.loads(WORKFLOW_PATH.read_text(encoding="utf-8"))

                # RUN 1: One prompt, no photos, blank brief + Vendor Selector (Shopify + Social Media = 8 slots) + Turbo + Dedicated PE LLM
                prompt_turbo = _workflow_to_api_prompt(wf, overrides={2: {"prompt": "amethyst bracelet, 48 dollars, show it on slate and worn by a woman"}})
                valid, err, outputs, node_errors = asyncio.run(validate_prompt("run-turbo-v12", prompt_turbo, None))
                self.assertTrue(valid and not node_errors, (err, node_errors))
                executor = PromptExecutor(dummy_server, cache_type=CacheType.CLASSIC, cache_args={"ram": 4.0, "ram_inactive": 4.0})
                run_turbo = executor.execute(prompt_turbo, "run-turbo-v12", {}, outputs)
                self.assertTrue(run_turbo.success, f"Turbo run failed: {run_turbo.status_messages}")

                self.assertEqual(trace["lora_loaded"], 1)
                self.assertEqual(trace["dedicated_pe_loaded"], 1)
                self.assertEqual(len(trace["pe_calls"]), 8)
                self.assertTrue(all(kind == "dedicated_qwen35_pe" and n == 0 for kind, n in trace["pe_calls"]))
                self.assertEqual(len(trace["base_samples"]), 8)
                self.assertEqual(len(trace["sc_samples"]), 0)
                self.assertTrue(all(r == 0 for r in trace["ref_counts_in_sampler"]))

                pack_dir = tmp_path / "output" / "Lumina_Bracelet"
                self.assertTrue((pack_dir / "Lumina_Bracelet_full_pack.zip").is_file())
                self.assertTrue((pack_dir / "ALL_PLATFORMS_LISTING_COPY.txt").is_file())
                self.assertTrue((pack_dir / "shopify" / "product_listing.txt").is_file())
                self.assertTrue((pack_dir / "social_media" / "product_listing.txt").is_file())
                all_txt = (pack_dir / "ALL_PLATFORMS_LISTING_COPY.txt").read_text(encoding="utf-8")
                self.assertIn("ITEM PRICE:\n$48", all_txt)
                self.assertIn("PRODUCT TITLE (", all_txt)
                self.assertIn("SOCIAL HASHTAGS (15):", all_txt)
                expected_dims = {
                    "shopify/hero_square.jpg": (2048, 2048),
                    "shopify/lifestyle_wide.jpg": (2048, 1152),
                    "shopify/collection_banner.png": (1600, 1000),
                    "social_media/instagram_portrait_4x5.png": (1080, 1350),
                    "social_media/instagram_reels_story_9x16.png": (1080, 1920),
                    "social_media/instagram_facebook_square_1x1.png": (1080, 1080),
                    "social_media/facebook_feed_ad_landscape.png": (1200, 630),
                    "social_media/pinterest_pin_2x3.png": (1000, 1500),
                }
                for rel, size in expected_dims.items():
                    with Image.open(pack_dir / rel) as im:
                        self.assertEqual(im.size, size, f"Wrong size for {rel}")

                # RUN 2: Production + 3-Photo REAL GeekatplayCanvas + Vendor Selector toggling Etsy ON + Built-in VLM PE + Auto Self-Correction
                trace.update({
                    "lora_loaded": 0,
                    "dedicated_pe_loaded": 0,
                    "pe_calls": [],
                    "copy_calls": [],
                    "base_samples": [],
                    "sc_samples": [],
                    "ref_counts_in_sampler": [],
                })
                populated_scene = json.dumps(
                    {
                        "v": 1,
                        "model": "generic",
                        "layout": "off",
                        "frame": {"ratio": "16:9", "mp": 1, "w": 1360, "h": 768},
                        "items": [
                            {"id": "img1", "type": "image", "n": 1, "name": "amethyst bracelet", "refOnly": True, "cx": 200, "cy": 200, "w": 300, "h": 300, "rot": 0, "file": {"name": "bracelet_1.png", "subfolder": "geekatplay_canvas"}},
                            {"id": "img2", "type": "image", "n": 2, "name": "gold clasp macro", "refOnly": True, "cx": 600, "cy": 200, "w": 300, "h": 300, "rot": 0, "file": {"name": "bracelet_2.png", "subfolder": "geekatplay_canvas"}},
                            {"id": "img3", "type": "image", "n": 3, "name": "bracelet on wrist", "refOnly": True, "cx": 1000, "cy": 200, "w": 300, "h": 300, "rot": 0, "file": {"name": "bracelet_3.png", "subfolder": "geekatplay_canvas"}},
                            {"id": "note1", "type": "note", "n": 1, "x": 200, "y": 200, "text": "Place @image1 on travertine jewelry pedestal and make the crystal beads glow"},
                        ],
                        "renders": {},
                    }
                )
                prompt_prod = _workflow_to_api_prompt(
                    wf,
                    overrides={
                        2: {"scene": populated_scene},
                        4: {"shopify": True, "social_media": True, "etsy": True},
                        5: {
                            "draft_turbo_mode": False,
                            "use_dedicated_pe_llm": False,
                            "output_folder_name": "lumina_prod_multiref",
                        },
                    },
                )
                valid2, err2, outputs2, node_errors2 = asyncio.run(validate_prompt("run-prod-v12", prompt_prod, None))
                self.assertTrue(valid2 and not node_errors2, (err2, node_errors2))
                executor2 = PromptExecutor(dummy_server, cache_type=CacheType.CLASSIC, cache_args={"ram": 4.0, "ram_inactive": 4.0})
                run_prod = executor2.execute(prompt_prod, "run-prod-v12", {}, outputs2)
                self.assertTrue(run_prod.success, f"Prod run failed: {run_prod.status_messages}")

                # Shopify (3: 2 clean + 1 text) + Social Media (5: 5 text) + Etsy (4: 3 clean + 1 text) = 12 total slots (5 clean, 7 text)
                self.assertEqual(trace["lora_loaded"], 0)
                self.assertEqual(trace["dedicated_pe_loaded"], 0)
                self.assertEqual(len(trace["pe_calls"]), 12)
                self.assertTrue(all(kind == "sensenova_clip" and n == 3 for kind, n in trace["pe_calls"]))
                self.assertEqual(trace["copy_calls"], [("sensenova_clip", 3)])
                self.assertTrue(all(r == 3 for r in trace["ref_counts_in_sampler"]))
                self.assertEqual(len(trace["base_samples"]), 5)
                self.assertEqual(len(trace["sc_samples"]), 14)  # 7 text slots x 2 passes

                prod_dir = tmp_path / "output" / "lumina_prod_multiref"
                with Image.open(prod_dir / "etsy" / "listing_main.jpg") as im:
                    self.assertEqual(im.size, (2400, 2000))
                with Image.open(prod_dir / "etsy" / "shop_banner.png") as im:
                    self.assertEqual(im.size, (1600, 400))
                    px = im.getpixel((10, 10))
                    assert isinstance(px, tuple)
                    self.assertGreater(px[0], 200)
                with Image.open(prod_dir / "social_media" / "instagram_portrait_4x5.png") as im:
                    self.assertEqual(im.size, (1080, 1350))
                    px2 = im.getpixel((10, 10))
                    assert isinstance(px2, tuple)
                    self.assertGreater(px2[0], 200)
                with zipfile.ZipFile(prod_dir / "lumina_prod_multiref_full_pack.zip") as zf:
                    names = set(zf.namelist())
                    self.assertIn("lumina_prod_multiref/ALL_PLATFORMS_LISTING_COPY.txt", names)
                    self.assertIn("lumina_prod_multiref/etsy/product_listing.txt", names)
                    self.assertIn("lumina_prod_multiref/etsy/listing_copy.md", names)
                    self.assertIn("lumina_prod_multiref/social_media/product_listing.txt", names)
                    self.assertIn("lumina_prod_multiref/social_media/instagram_reels_story_9x16.png", names)
                    self.assertIn("lumina_prod_multiref/shopify/hero_square.jpg", names)


if __name__ == "__main__":
    unittest.main()
