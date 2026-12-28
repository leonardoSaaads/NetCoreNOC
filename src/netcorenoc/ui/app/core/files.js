/* What a screen hands over as a file, made here in the browser: a CSV of the rows it shows, or text
 * the server gave it; and how a file's size is said, the same everywhere.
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

/** A file's size as a person says it: `340 B`, `34 KB`, `1.2 MB`. */
export function fileSize(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  return bytes < 1024 * 1024 ? `${(bytes / 1024).toFixed(0)} KB` : `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

/** The files somebody chose, leaving the input empty: a browser says nothing when the same file is
 * chosen again, which is what a person does after correcting it. */
export function taken(event) {
  const files = [...(event.currentTarget.files || [])];
  event.currentTarget.value = "";
  return files;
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
