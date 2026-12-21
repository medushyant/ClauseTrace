# Research and dependency notes

[ContractNLI](https://stanfordnlp.github.io/contract-nli/) pairs inference with evidence identification. ClauseTrace uses that distinction to separate a source match from a reviewer decision. The checklist and numeric partial rule are application-specific. No research dataset or third-party contract is bundled.

## Engineering references

- [FastAPI file uploads](https://fastapi.tiangolo.com/tutorial/request-files/) explains spooled uploads. [Self-hosted documentation assets](https://fastapi.tiangolo.com/how-to/custom-docs-ui-assets/) informed the local Swagger UI build.
- [PyMuPDF multiprocessing guidance](https://pymupdf.readthedocs.io/en/latest/recipes-multiprocessing.html) describes its threading constraint. The parser runs in a separate process.
- [OpenAI Structured Outputs](https://developers.openai.com/api/docs/guides/structured-outputs), [Chat Completions](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create) and the [GPT-4.1 mini page](https://developers.openai.com/api/docs/models/gpt-4.1-mini) document the selected interface. The application independently checks every returned ID and deadline.
- [Google Gemini structured outputs](https://ai.google.dev/gemini-api/docs/structured-output), [API keys](https://ai.google.dev/gemini-api/docs/api-key) and [terms](https://ai.google.dev/gemini-api/terms) cover the optional Google interface. The server validates the returned structures independently.
- [all-MiniLM-L6-v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) and its [pinned revision](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/tree/1110a243fdf4706b3f48f1d95db1a4f5529b4d41) provide the optional tokenizer and quantized ONNX encoder. These are installed separately. See the model card and the NumPy, ONNX Runtime and Tokenizers distributions for terms.

## Distribution

Consult the installed packages for their full license notices. [PyMuPDF](https://pymupdf.readthedocs.io/en/latest/about.html) documents AGPL and commercial licensing options. Review those terms before distributing or deploying a derivative product. No blanket license for new project code has been selected here.

| Component | License or notice |
|---|---|
| FastAPI, Pydantic, React, React DOM, Vite, Prettier | MIT |
| HTTPX, Uvicorn, ReportLab, pytest, python-multipart | See installed distribution notices for their individual terms |
| TypeScript, Swagger UI, Playwright | Apache 2.0 |
| Lucide | ISC with MIT attribution for Feather-derived icons |
| jsdiff | BSD |
| Source Serif 4 and Public Sans | SIL Open Font License 1.1 |

The build copies the fonts' licenses and Swagger UI notices under `web/dist/vendor`. The application mark and page illustration are local SVG artwork. The sample documents are fictional and generated with ReportLab. The original fixture definitions, input checker and scorer are development resources only.
