/* A picture in a plugin's settings: chosen, made small enough, shown (ADR #579).
 *
 * The file itself is never sent. It is drawn on a canvas and written again, which drops what a phone
 * writes beside a photo — where it was taken — and brings it under the server's 300 KB. The preview
 * is a canvas too: this page loads no `data:` picture.
 */

import { html, Component } from "../../../core/dom.js";
import { taken } from "../../../core/files.js";
import { Icon } from "../../../widgets/icons.js";

const ACCEPT = "image/png,image/jpeg,image/webp,image/gif";
const MOST_READ = 20 * 1024 * 1024;
/** What the server takes, in the characters a `data:` address needs for it. */
const MOST_SENT = Math.floor((300 * 1024 * 4) / 3) - 64;
const SIDES = [1600, 1280, 960, 640];

function draw(canvas, bitmap, side) {
  const scale = Math.min(1, side / Math.max(bitmap.width, bitmap.height));
  canvas.width = Math.max(1, Math.round(bitmap.width * scale));
  canvas.height = Math.max(1, Math.round(bitmap.height * scale));
  canvas.getContext("2d").drawImage(bitmap, 0, 0, canvas.width, canvas.height);
}

/** The picture as the server keeps it: PNG while that fits, or JPEG. Throws a sentence. */
async function encoded(file) {
  if (!ACCEPT.split(",").includes(file.type)) throw new Error("Choose a PNG, JPEG, GIF or WebP picture.");
  if (file.size > MOST_READ) throw new Error("That file is larger than 20 MB.");
  const bitmap = await globalThis.createImageBitmap(file);
  const canvas = globalThis.document.createElement("canvas");
  try {
    for (const side of SIDES) {
      draw(canvas, bitmap, side);
      const png = canvas.toDataURL("image/png");
      if (png.length <= MOST_SENT) return png;
      if (file.type !== "image/png") {
        for (const quality of [0.88, 0.75, 0.6]) {
          const jpeg = canvas.toDataURL("image/jpeg", quality);
          if (jpeg.length <= MOST_SENT) return jpeg;
        }
      }
    }
  } finally { bitmap.close(); }
  throw new Error("The picture could not be made small enough; try a simpler one.");
}

export class ImageField extends Component {
  constructor(props) {
    super(props);
    this.state = { error: null };
  }

  componentDidMount() { this.show(); }

  componentDidUpdate(before) { if (before.value !== this.props.value) this.show(); }

  async show() {
    const { value } = this.props;
    if (!value || !this.canvas || !globalThis.createImageBitmap) return;
    const [head, body] = value.split(",");
    const raw = Uint8Array.from(globalThis.atob(body), (ch) => ch.charCodeAt(0));
    const bitmap = await globalThis.createImageBitmap(new globalThis.Blob([raw], { type: head.slice(5, head.indexOf(";")) }));
    if (this.canvas) draw(this.canvas, bitmap, 320);
    bitmap.close();
  }

  async choose(file) {
    if (!file) return;
    try {
      const picture = await encoded(file);
      this.setState({ error: null });
      this.props.onChange(picture);
    } catch (error) { this.setState({ error: error.message }); }
  }

  render({ id, label, value, disabled, onChange }, { error }) {
    return html`<div class="plg-image">
      ${value ? html`<canvas class="plg-picture" ref=${(el) => { this.canvas = el; }} role="img" aria-label=${label}></canvas>` : null}
      ${disabled ? null : html`<div class="plg-image-acts">
        <label class="plg-file"><${Icon} name="image" /> ${value ? "Change" : "Choose a picture"}
          <input id=${id} type="file" class="visually-hidden" accept=${ACCEPT}
            onChange=${(e) => this.choose(taken(e)[0])} /></label>
        ${value ? html`<button type="button" class="linkish" onClick=${() => onChange(null)}>Remove</button>` : null}</div>`}
      ${error ? html`<p class="err" role="alert">${error}</p>` : null}
    </div>`;
  }
}
