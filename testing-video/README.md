# Amine_prompt_injection

Amine's contributions, kept in one folder like every other module (see the root [CLAUDE.md](../CLAUDE.md)).
Nothing here changes the shipped modules; each part runs on its own.

| Folder | What |
|---|---|
| [video/](video/) | The 2-minute presentation film "Heard. Understood. Supported.": [css-voicebot-film.mp4](video/css-voicebot-film.mp4), [TRANSCRIPT.md](video/TRANSCRIPT.md), [subtitles](video/css-voicebot-film.srt), script options in [SCRIPTS.md](video/SCRIPTS.md). Built with Remotion and the design tokens; narration, music and B-roll made with open models on Hugging Face Jobs. |
| [sign-language-frontend/](sign-language-frontend/) | A redesign of the sign-language app (`sign-language/frontend`) with the CSS design tokens and reusable UI components, visually checked in Firefox. A standalone copy: the module itself is unchanged. |
| [gallery/](gallery/) | Avatar selection gallery: generated Swiss adviser avatars (photorealistic and stylized 3D, Frau / Mann pairs). |
| [talking/](talking/) | Talking-head videos for the three chosen avatars (Lukas, Jonas, Nora), audio-driven with `Wan-AI/Wan2.2-S2V-14B`. |

```bash
# gallery and talking: static pages, served from the repo root so the token CSS and fonts load
python3 -m http.server 8090        # http://127.0.0.1:8090/Amine_prompt_injection/gallery/  and  .../talking/

# the redesigned sign app (needs sign-api on :8050); 5174 so it can run next to the original on 5173
cd Amine_prompt_injection/sign-language-frontend && npx -y pnpm@9 install && npx -y pnpm@9 dev --port 5174

# the film
cd Amine_prompt_injection/video && cat README.md
```
