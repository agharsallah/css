# CSS Voicebot — Avatar Selection Gallery

Interactive picker for evaluating generated Swiss adviser avatars (Photorealistic & Stylized 3D, matched Frau / Mann pairs) using the repo's official `ui-design-token` palette and typography.

## Open locally

From the repository root (so `../../ui-design-token/` webfonts and CSS tokens load over HTTP):

```bash
python3 -m http.server 8090
```

Then open: `http://127.0.0.1:8090/Amine_prompt_injection/gallery/`

You can also open `Amine_prompt_injection/gallery/index.html` directly in a browser (`file://`); `avatars.js` embeds the catalog so no fetch/CORS setup is required.
