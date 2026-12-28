/* A broker's Learning: its labels, its judge, its decider and its site model (ADR #495).
 *
 * Each broker learns from its own network: the groupings its operators judged are its labels, its
 * judge ranks the league on those labels alone, and the model that decides its links is its own —
 * model A in one broker, model B in another. Its tabs, in the order an operator works:
 *
 *   * **To judge** — what waits for a verdict in this network (the store follows this broker);
 *   * **Corpus** — what capture holds, which the models learn from (admins);
 *   * **Models** — who decides here, and an admin's pin of one member for this broker only;
 *   * **Judge** — every member measured, and the paired comparisons on this broker's labels;
 *   * **Site training** — adapting the shipped model to this broker's labels;
 *   * **Autonomy** — what the deciding model may do on its own here (ADR #514).
 *
 * The tab is in the address (`?view=`), beside each tab's own `?tab=`.
 */

import { html, cx } from "../../../core/dom.js";
import { Icon } from "../../../widgets/icons.js";
import { can } from "../../../core/session.js";
import { Learning } from "../learning/learning.js";
import { Promotion } from "../learning/promotion.js";
import { Correlation } from "../learning/decider.js";
import { SearchPanel } from "../learning/searchpanel.js";
import { Autonomy } from "../../admin/settings/autonomy.js";

const VIEWS = [
  ["judge", "To judge", "labelling", ["situations.read"]],
  ["corpus", "Corpus", "corpus", ["config.read"]],
  ["models", "Models", "scorer", ["scorer.read"]],
  ["league", "Judge", "promotion", ["promotion.read", "model.read"]],
  ["training", "Site training", "cpu", ["model.read"]],
  ["autonomy", "Autonomy", "auto", ["scorer.read"]],  // ADR #514: each broker's own
];

export function BrokerLearning({ brokerId, base, query, navigate }) {
  const allowed = VIEWS.filter(([, , , caps]) => caps.every((c) => can(c)));
  // `?tab=corpus` is the address the corpus had while it was a tab inside *To judge*.
  const asked = query && (query.get("tab") === "corpus" ? "corpus" : query.get("view"));
  const current = allowed.find(([key]) => key === asked) || allowed[0];
  if (!current) return null;
  const key = current[0];
  const go = (view) => navigate(`${base}?view=${view}`);
  const judgeHref = `${base}?view=league`;
  const here = `${base}?view=${key}`;
  return html`<div class="brk-learning">
    <div class="access-tabs" role="tablist" aria-label="Learning in this broker">
      ${allowed.map(([view, label, icon]) => html`<button type="button" key=${view} role="tab"
        aria-selected=${view === key} class=${cx("access-tab", view === key && "on")}
        onClick=${() => go(view)}><${Icon} name=${icon} /> ${label}</button>`)}
    </div>
    ${key === "judge" || key === "corpus" ? html`<${Learning} key="judge" brokerId=${brokerId} base=${base}
        judgeHref=${judgeHref} corpus=${key === "corpus"} navigate=${navigate} />`
      : key === "models" ? html`<${Correlation} key="models" brokerId=${brokerId} judgeHref=${judgeHref} />`
        : key === "league" ? html`<${Promotion} key="league" brokerId=${brokerId} base=${here}
            query=${query} navigate=${navigate} params=${[]} />`
          : key === "autonomy" ? html`<${Autonomy} key="autonomy" brokerId=${brokerId} />`
            : html`<${SearchPanel} key="training" brokerId=${brokerId} />`}
  </div>`;
}
