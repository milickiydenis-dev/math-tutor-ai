# Third-party components

The source distribution declares Python dependencies in `backend/requirements.txt` and npm dependencies in `frontend/package-lock.json`. Dependency licenses apply separately from the Apache-2.0 license for original application code.

| Component | Upstream license reference |
| --- | --- |
| Manrope, installed through Fontsource | [SIL Open Font License 1.1 and copyright notice](https://github.com/google/fonts/blob/main/ofl/manrope/OFL.txt) |
| Lucide React | [ISC and MIT for Feather-derived icons](https://lucide.dev/license) |
| React, React DOM, and Scheduler | [MIT and copyright notice](https://github.com/facebook/react/blob/main/LICENSE) |

The planned release contains source and dependency manifests. Vite output can embed fonts, icons, and JavaScript. Before distributing a build, collect the license and attribution files from the exact installed versions, including any bundled transitive components. Before distributing Python wheels or a packaged runtime, collect the notices from those artifacts as well.

## Original release materials

The 39 curated diagnostic questions, their Russian, English and German wording, and the two SVG illustrations in the table below were created specifically for Community Edition v0.1.0 in MT-OSS-04B. The new questions preserve the competency mapping and difficulty levels. The illustrations are standalone vector drawings. Neither set incorporates material from external sources.

| Material | Files |
| --- | --- |
| Curated diagnostic bank and translations | backend/diagnostics/questions.ru.json, backend/diagnostics/translations.json |
| Geometric construction and orbital illustration | frontend/public/explore.svg, frontend/public/space.svg |

The exact installed license notices for the frontend components listed above are preserved under [third-party-licenses/](third-party-licenses/).
