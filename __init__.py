# Geekatplay Studio - Vladimir Chopine - geekatplay.com
from aiohttp import web
from typing_extensions import override

from comfy_api.latest import ComfyExtension, io
from server import PromptServer

from .nodes import (
    SenseNovaAssetPromptBuilder,
    SenseNovaAttachReferences,
    SenseNovaCopyGenerator,
    SenseNovaMultimodalTextGen,
    SenseNovaPackagerExporter,
    SenseNovaPlatformSelector,
    SenseNovaPromptBrief,
    SenseNovaReferencePack,
    SenseNovaSelectFinalImage,
    SenseNovaVendorSelector,
)
from .packager import BRIEF_FIELDS, resolve_brief

WEB_DIRECTORY = "./web"


@PromptServer.instance.routes.get("/geekatplay_marketing/template_fields")
async def template_fields(request):
    brief = resolve_brief(template_name=request.query.get("name", ""), typed={}, ai_brief={})
    return web.json_response({key: brief[key] for key in BRIEF_FIELDS})


class GeekatplayMarketingPackagerExtension(ComfyExtension):
    @override
    async def get_node_list(self) -> list[type[io.ComfyNode]]:
        return [
            SenseNovaVendorSelector,
            SenseNovaReferencePack,
            SenseNovaAttachReferences,
            SenseNovaMultimodalTextGen,
            SenseNovaPromptBrief,
            SenseNovaPlatformSelector,
            SenseNovaAssetPromptBuilder,
            SenseNovaSelectFinalImage,
            SenseNovaCopyGenerator,
            SenseNovaPackagerExporter,
        ]


async def comfy_entrypoint() -> GeekatplayMarketingPackagerExtension:
    return GeekatplayMarketingPackagerExtension()
