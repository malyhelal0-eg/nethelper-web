# NetHelper download page

Two static pages, plain HTML and CSS with one small vanilla script: `index.html`
(the site-map download page) and `changelog.html`. No framework, no build
dependency, no external fonts, no trackers, no cookies.

```
config.json                  the only file to edit for a new build
src/index.template.html      the page template, {{TOKENS}} are filled from config.json
src/changelog.template.html  changelog template
build.py                     reads config.json, writes dist/
dist/                        the built site: upload these two files as they are
```

The site map is drawn by the page: `build.py` turns the `map` object in
`config.json` into an inline SVG (desktop) and a stacked tree (phone width).
It is an illustration of what the app shows, and the caption under it says so.

## Publishing a new exe

1. Put the exe next to the two HTML files (or at whatever `download_url`
   points to), and compute its hash:

   ```
   certutil -hashfile NetHelper-5.0.0-win-x64.exe SHA256     (Windows)
   sha256sum NetHelper-5.0.0-win-x64.exe                     (Linux/macOS)
   ```

2. Edit `config.json`: set `version`, `released`, `sha256`, and remove
   `"sha256_is_placeholder": true`.
3. Run `python3 build.py`.
4. Upload `dist/index.html` and `dist/changelog.html`.

That is the whole job. The file name is derived from the version
(`NetHelper-<version>-win-x64.exe`); add a `"filename"` key only if the real exe
is named differently. The build fails if the hash is not 64 lowercase hex
characters or a token is left unfilled, and warns while the hash is still the
placeholder or when the version is not in the file name.

## What lives in config.json

| key | what it fills |
| --- | --- |
| `version`, `released`, `status` | eyebrow, button block, meta line, footer, changelog |
| `filename`, `size`, `sha256`, `download_url` | the download button, the file name, its size, the SHA-256 |
| `windows`, `arch`, `signature` | the facts table and the unsigned-build line (what Windows does with an unsigned download) |
| `facts` | the three-row table beside the download (runs on, works with, transport) |
| `equipment`, `equipment_note` | the supported-equipment table |
| `does` | the "what it does" list |
| `not_included` | the "deliberately not included" column |
| `map` | the site map: nodes, edges, stack order, caption, aria label |
| `changelog` | `changelog.html`; each entry takes `version`, `date`, `notes` |

Map nodes carry `label`, `sub`, `state` (`ok`, `down`, `idle`) and a box
(`x`, `y`, `w`, `h`) in the SVG's own coordinates. Edges are pairs of node ids;
the build routes them (straight down, one elbow, or sideways for nodes on the
same row) and dims a link whose ends are not both reachable. `stack` is the
order the phone tree lists the nodes in.

## The download URL

`download_url` in `config.json` is the only link in the built files, and it is
what the download button points at. It is currently a bare file name:

```
NetHelper-5.0.0-win-x64.exe
```

A relative name means "the exe sits next to `index.html` in the same folder", so
uploading `dist/index.html`, `dist/changelog.html` and the exe together gives a
working button on any host, with no domain to configure. Change it to a full
`https://` URL when the exe lives somewhere else (a release bucket, a redirect
you can count downloads on). Whatever you set, it must serve the file itself:
the button does not lead to a page.

`nethelper.app` came from the design mockup and is not ours. Another company
publishes a product called NetHelper there, so the build now refuses to write a
page whose `download_url` points at it.

## Checks

- Rendered and read at 1440, 1024, 820, 390 and 360 wide.
- At 760 px and below the SVG is replaced by the stacked tree, and the download
  stays above the fold (390 and 360 checked).
- The SHA-256 wraps instead of overflowing; nothing scrolls sideways.
- Animation is CSS only (dashed link flow, a pulse on the node that stopped
  answering) and stops under `prefers-reduced-motion`.
- Text and layout work with JavaScript off; the script only adds the copy button.

## The previous design

The console version of the page is kept, unchanged and still building, in
`../nethelper-site-console/`. It is a spare, not the current page.
