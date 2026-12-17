// Geekatplay Studio - Vladimir Chopine - geekatplay.com
// Shows what the AI or the template filled in. A filled value stays "auto" (sent as blank, so the next prompt
// replaces it) until the user edits it.
import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";

const FIELDS = ["product_name", "item_price", "tagline_or_offer", "must_mention", "brand_name", "product_description", "visual_style", "output_folder_name"];
const AUTO = "geekatplay_auto_fields";

app.registerExtension({
  name: "Geekatplay.MarketingPacker.ProductBrief",
  nodeCreated(node) {
    if (node.comfyClass !== "SenseNovaPlatformSelector") return;
    const widget = (name) => node.widgets.find((w) => w.name === name);
    const isAuto = (w) => w.value === "" || w.value === node.properties[AUTO]?.[w.name];

    const fill = (values) => {
      const auto = { ...node.properties[AUTO] };
      for (const name of FIELDS) {
        const w = widget(name);
        if (!isAuto(w)) continue;
        w.value = auto[name] = values[name] ?? "";
      }
      node.properties[AUTO] = auto;
      app.graph.setDirtyCanvas(true, true);
    };

    for (const name of FIELDS) {
      const w = widget(name);
      w.serializeValue = () => (isAuto(w) ? "" : w.value);
    }

    const template = widget("prompt_template");
    const onTemplate = template.callback;
    template.callback = async function (value) {
      onTemplate?.apply(this, arguments);
      const response = await api.fetchApi(`/geekatplay_marketing/template_fields?name=${encodeURIComponent(value)}`);
      fill(await response.json());
    };

    const button = node.addWidget("button", "Read My Prompt & Fill These Fields", null, () => {
      const planLinks = node.outputs.find((o) => o.name === "plan_summary").links ?? [];
      const previews = planLinks.map((id) => String(node.graph.links[id].target_id));
      app.queuePrompt(0, 1, [String(node.id), ...previews]);
    });
    button.serialize = false;
    node.widgets.unshift(node.widgets.pop());

    const onExecuted = node.onExecuted;
    node.onExecuted = function (output) {
      onExecuted?.apply(this, arguments);
      if (output?.brief) fill(output.brief[0]);
    };
  },
});
