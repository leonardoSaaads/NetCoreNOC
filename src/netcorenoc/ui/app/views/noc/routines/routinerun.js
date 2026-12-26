/* A routine as a tool (ADR #533): what it takes and what it answers, and a run asked for here.
 *
 * `Contract` shows the routine's inputs — each with its type, whether it is required and its
 * default — and every result its ends may report. `RunNow` runs it with those inputs and no case
 * (or on one, by number) and shows its answer: the result, the summary, what to do next, the values
 * it read and each step's answer — a device's words, shown as text. Nothing is applied.
 */

import { html, Component } from "../../../core/dom.js";
import { post, failureText } from "../../../core/api.js";
import { Icon } from "../../../widgets/icons.js";

export function Contract({ contract }) {
  const inputs = Object.entries(contract.inputs || {});
  return html`<div class="rt-contract">
    <h4>How to call it</h4>
    ${inputs.length ? html`<div class="table-scroll"><table class="data compact-table"><thead><tr>
        <th scope="col">Input</th><th scope="col">Type</th><th scope="col">Required</th><th scope="col">Default</th>
        <th scope="col" class="wide-only">What it is</th></tr></thead>
      <tbody>${inputs.map(([name, spec]) => html`<tr key=${name}><td><code>${name}</code></td><td>${spec.type}</td>
        <td>${spec.required ? "yes" : "no"}</td><td>${"default" in spec ? html`<code>${String(spec.default)}</code>` : "—"}</td>
        <td class="wide-only">${spec.description || ""}</td></tr>`)}</tbody></table></div>`
      : html`<p class="muted">It takes no input: it runs on a case's element (<code>{ip}</code>).</p>`}
    <p class="rt-results"><b>It answers</b> ${(contract.results || []).map((r, i) => html`<span key=${i} class="badge"
      title=${(r.summaries || []).join("\n")}>${r.result}</span>`)}</p>
  </div>`;
}

export class RunNow extends Component {
  constructor(props) {
    super(props);
    const inputs = props.contract.inputs || {};
    this.state = { values: Object.fromEntries(Object.keys(inputs).map((k) => [k, ""])), sid: "", busy: false,
      error: null, answer: null };
  }

  async run(event) {
    event.preventDefault();
    const { values, sid } = this.state;
    const inputs = Object.fromEntries(Object.entries(values).filter(([, v]) => v.trim() !== "")
      .map(([k, v]) => [k, v.trim()]));
    const body = { inputs, ...(sid.trim() ? { situation_id: Number(sid) } : {}) };
    this.setState({ busy: true, error: null, answer: null });
    try {
      this.setState({ answer: await post(`/api/noc/playbooks/${this.props.id}/run`, body), busy: false });
    } catch (error) {
      this.setState({ error: failureText(error), busy: false });
    }
  }

  render({ contract, acts }, { values, sid, busy, error, answer }) {
    const inputs = contract.inputs || {};
    return html`<form class="rt-run" onSubmit=${(e) => this.run(e)} autocomplete="off">
      <h4>Run it now</h4>
      <div class="rt-grid">
        ${Object.entries(inputs).map(([name, spec]) => html`<label key=${name} class="pe-field">
          <span>${name}${spec.required ? " *" : ""}</span>
          <input class="mono" value=${values[name]} required=${spec.required}
            placeholder=${"default" in spec ? String(spec.default) : spec.type}
            onInput=${(e) => this.setState({ values: { ...values, [name]: e.currentTarget.value } })} /></label>`)}
        <label class="pe-field"><span>On case (optional)</span><input inputmode="numeric" pattern="[0-9]*" value=${sid}
          placeholder="none — with its inputs alone" onInput=${(e) => this.setState({ sid: e.currentTarget.value })} /></label>
      </div>
      <p class="hint">${acts ? "Its checks run now and its plugins act for real," : "Read-only: its checks run now,"}
        ${" "}each audited under you; its conclusion is shown, never applied.</p>
      <button type="submit" class="primary" disabled=${busy}><${Icon} name="playbook" /> ${busy ? "Running…" : "Run"}</button>
      ${error ? html`<p class="err" role="alert">${error}</p>` : null}
      ${answer ? html`<div class="rt-answer" role="status">
        <p><span class="badge">${answer.result}</span> ${answer.summary}</p>
        ${answer.recommend ? html`<p><b>Next</b> ${answer.recommend}</p>` : null}
        ${Object.keys(answer.values || {}).length ? html`<p class="muted">${Object.entries(answer.values)
          .map(([k, v]) => `${k} = ${v}`).join(" · ")}</p>` : null}
        <details><summary>Each step's answer (${answer.steps.length})</summary>
          ${answer.steps.map((s, i) => html`<div key=${i} class="rt-step-answer"><b>${s.step}</b> ${s.ok ? "✓" : "✗"}
            <span class="muted">${s.detail}</span>${s.output.text ? html`<pre class="pb-json">${s.output.text}</pre>` : null}</div>`)}
        </details></div>` : null}
    </form>`;
  }
}
