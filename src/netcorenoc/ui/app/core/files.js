/* What a screen hands over as a file, made here in the browser: a CSV of the rows it shows, or text
 * the server gave it.
 *
 * **A cell that a spreadsheet would run is written as text.** A circuit's name or a note is whatever
 * somebody typed, and Excel, LibreOffice and Sheets take a cell that begins with `=`, `+`, `-` or `@`
 * for a formula when they open the file; one that is not a number gets the apostrophe that says it
 * is not (OWASP, CSV injection).
 */

const RUNS = /^[=+\-@\t\r]/;

function cell(value) {
  const text = String(value ?? "");
  const safe = RUNS.test(text) && !Number.isFinite(Number(text)) ? `'${text}` : text;
  return `"${safe.replaceAll('"', '""')}"`;
}

/** Rows of values under their headings. The mark it begins with is how Excel knows it is UTF-8: without
 * it, "São Paulo" is not. */
export function csv(head, rows) {
  return `\ufeff${[head, ...rows].map((row) => row.map(cell).join(",")).join("\n")}\n`;
}

/** Hand `text` over as the file `name`. */
export function save(name, text, type = "text/csv") {
  const url = globalThis.URL.createObjectURL(new globalThis.Blob([text], { type }));
  const anchor = globalThis.document.createElement("a");
  anchor.setAttribute("href", url);
  anchor.setAttribute("download", name);
  anchor.click();
  globalThis.URL.revokeObjectURL(url);
}
