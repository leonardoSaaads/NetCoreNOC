# 402. Profile photos: re-encoded in the browser, re-checked on the server, cached by digest

Release: v0.25.0

- **In the browser** (`ui/app/avatar.js`): the chosen file is decoded, the centre square cropped
  and drawn at 192 px on a canvas, and the canvas's re-encoding (WebP, else PNG) is what is sent.
  That strips EXIF (location included), colour profiles and anything appended to the file. The
  preview is the canvas, so `img-src 'self'` needs no `blob:`/`data:` exception.
- **On the server** (`crosscutting/avatar.py`), with no image library: the format from the magic
  number (PNG, WebP or JPEG — SVG is refused by construction), the dimensions from the format's own
  header (16–320 px a side), at most 64 KiB, read with a cap so an oversized body is refused before
  it is held. The declared `Content-Type` is ignored.
- **Stored** in `user_avatar`, a table of its own, so listing people reads the digest and never
  the image; deleting the account deletes it. **Served** as the type it was checked to be, with
  `nosniff`, `Content-Security-Policy: default-src 'none'; sandbox`, an ETag, and
  `Cache-Control: private, max-age=31536000, immutable` under `?v=<digest>` — each browser fetches
  each photo once. Nothing is held in the server's memory; 300 photos are a few MB of database.
- **Who may see whose**: your own always; another person's only for a role that may see who other
  people are (`shaping.sees_people`, the rule the history's names already follow, #269). A refusal
  and an absent photo are the same 404.
- **No photo** is initials on a colour derived from the username, drawn by CSS: zero bytes.
