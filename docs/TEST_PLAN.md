# Letterhead Studio — Test Plan

## 1. Automated Backend & Engine Suite (`backend/tests/`)

Run with:
```bash
cd backend
pytest -v
```

### Coverage Matrix
| Test Area | File | Verified Behavior |
| :--- | :--- | :--- |
| 1, 4, and 10-page PDF Overlay | `test_engines.py` | Multi-page composition, full-page white fill neutralization, letterhead repetition, zero errors. |
| Baava Tech Reference Test (`Letterhead_CTC.pdf` + `A2_RACHNA_INVOICE_26-27_002_07DEC2026.pdf`) | `test_engines.py` | 4 output pages, letterhead on every page, tables/highlights/signatures preserved, logo/footer untouched, visual pixel similarity vs reference target, deterministic repeat runs. |
| PNG/JPG Templates & Continuation Pages | `test_engines.py` | Lossless image-to-PDF conversion, A4 auto-detection, distinct page 1 vs page 2+ templates. |
| Landscape, Rotation & Mixed Dimensions | `test_engines.py` | Portrait/landscape matching, rotated page handling, `MIXED_OUTPUT_DIMENSIONS` detection. |
| Scanned PDF, Unembedded Fonts & Oversized Collision | `test_engines.py` | `SCANNED_PDF_DETECTED`, `MISSING_UNEMBEDDED_FONTS`, `OUTSIDE_PAGE_BOUNDARIES`, `HEADER_COLLISION`, `FOOTER_COLLISION`, per-page overrides. |
| DOCX & TXT Smart Reflow (LibreOffice) | `test_engines.py` | Multi-page `sample_multipage_agreement.docx` paragraphs, 31-row repeating header table, embedded PNG seal, signature block kept together, long TXT conversion. |
| REST API E2E & Security Isolation | `test_security_and_api.py` | Auth registration/login, template CRUD/duplicate, job create/settings/reprocess/preview/download/delete, 403 cross-user isolation, tampered/expired download tokens, spoofed MIME, `/JavaScript` PDF, password-locked PDF, macro DOCX, binary TXT rejection. |

## 2. Frontend Build & End-to-End Browser Verification
- `pnpm exec tsc --noEmit` (strict TypeScript validation)
- `pnpm run build` (Next.js production build of all 13 routes)
- Live browser verification driving registration, template upload, document overlay/reflow, editor preview, validation panel, and export across desktop and mobile viewports.
