# Letterhead Studio

Open-source **Document Composition & Automation Tool** combining **Engine A (Vector PDF Overlay)** and **Engine B (Smart DOCX/TXT Document Reflow)** with live PDF.js visual editing, protected safe zones, automated validation, and an interactive **Main Product Tour**.

Zero accounts, zero sign-in/sign-up, and zero customer data tracking—just a clean self-hosted tool.

## Key Capabilities

- **Zero-Login Tool Architecture**: Opens directly into the studio and 4-step Main Product Tour without user registration, passwords, emails, or account forms.
- **Engine A — PDF Overlay (`PyMuPDF`)**: Places reusable PDF/PNG/JPG letterheads cleanly beneath fixed-layout multi-page PDFs while preserving vector text, tables, highlights, embedded images, and signatures, neutralizing opaque white background rects (including Form XObjects), supporting per-page alignment/template overrides, and checking boundaries/collisions.
- **Engine B — Smart Document Reflow (`python-docx` + `LibreOffice Headless`)**: Strips conflicting pre-existing DOCX headers/footers, configures safe margins and header/footer reserves on DOCX and TXT documents, protects signature blocks and repeating table headers, renders pagination via LibreOffice Writer, and applies first/continuation letterheads underneath every generated page.
- **Template Library & Interactive Safe-Zone Inspector**: Upload PDF, PNG, or JPG letterheads, auto-detect page dimensions, edit header/footer bands and X/Y/W/H custom protected regions, rename/duplicate/delete templates safely.
- **Visual Document Editor**: Responsive three-pane studio (Fit-Width dynamic zoom, mobile/tablet drawer panels, Undo/Redo, AbortController race guards, dirty indicator, PDF.js thumbnails & live stage, `page_numbering_format`, and per-page alignment overrides).
- **File Security & Cleanup**: Streaming bounded uploads, magic-byte & full-xref hex-decoded PDF hazard checks (`/JavaScript`, `/OpenAction`, `/AA`, `/Launch`, `/SubmitForm`), Pillow decompression-bomb caps, expiring HMAC-SHA256 preview/download links, CSP + security headers, isolated per-job temp cleanup, and hourly Celery Beat retention cleanup.

## License

Licensed under the **GNU Affero General Public License v3.0** ([LICENSE](LICENSE)) in alignment with `PyMuPDF` (`AGPL-3.0`). See [CONTRIBUTING.md](CONTRIBUTING.md), [SECURITY.md](SECURITY.md), and [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).

## Documentation

- [Architecture](docs/ARCHITECTURE.md)
- [REST API Specification](docs/API_SPECIFICATION.md)
- [Deployment & Setup Guide](docs/DEPLOYMENT.md)
- [Test Plan](docs/TEST_PLAN.md)
- [Test Report](docs/TEST_REPORT.md)
- [Known Limitations](docs/KNOWN_LIMITATIONS.md)
