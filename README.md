# GYB Backlink Auditor V1.0

Ứng dụng audit backlink theo nguyên tắc **Rule-first**, bảo toàn dữ liệu thô & snapshot, tách riêng chế độ **dry-run/draft** cho các logic nghiệp vụ chưa kiểm định.

## Tính năng đã hoàn thiện (Phase 1–8)
- **Phase 1 — Foundation:** FastAPI, SQLAlchemy 2.0 (26 bảng lõi, UUID, UTC, project scope), Alembic migrations, Config Loader (`config/*.json`), Docker Compose, React/TS/Vite/Tailwind (`Be Vietnam Pro`).
- **Phase 2 — Import & Normalization:** Import 4 file SEMrush CSV, chuẩn hóa domain PSL + IDNA, URL giữ nguyên hoa/thường path/query/scheme, anchor NFKC + casefold, bảo toàn `NULL`, dedupe `backlinks` + lưu toàn bộ `backlink_observations`, kiểm tra `page_role` cho `indexed_pages`, Data Quality Report.
- **Phase 3 — Spam Rule Engine (Dry-run):** `SP01`–`SP06` + Protection Gate (Whitelist/Partner/Override), `Auto Spam = Auto Disavow` cấp URL (bỏ qua Crawl & AI, áp dụng cả `Lost`), `NULL != 0`.
- **Phase 4 — Crawler & Quality:** SSRF-safe Quick/Content Crawler (chặn IP private/loopback/metadata + mọi redirect hop), cache theo `(fetch_url, level, version)`, `403` → `ACCESS_RESTRICTED`, `observed_score`/`coverage_pct`, giữ `final_score = NULL` khi thiếu rubric.
- **Phase 5 — AI Guardrails:** Unified AI Adapter bọc `<untrusted_website_data>`, từ chối `final_action` và `evidence_refs` không hợp lệ, retry 1 lần rồi `PENDING`, kiểm tra ngân sách (`usage_logs`), cache theo `input_hash`.
- **Phase 6 — Decision & Recovery:** Master Decision Engine theo 8 nhóm ưu tiên, Override + `decision_history`, Recovery Engine sau Risk Gate, cập nhật `RECOVERED_VERIFIED` sau recrawl.
- **Phase 7 — UI & Exports:** Đủ 11 trang UI; xuất `disavow.txt` (UTF-8, dedupe, merge, draft mode), `Master Backlink Audit Report.xlsx` (13 sheets, chống formula injection), `Backlink Recovery Report.xlsx`, `Audit Configuration.json`.
- **Phase 8 — Release & Verification:** Regression test cô lập project, chống lộ secret, benchmark 100k bản ghi và tài liệu [KNOWN_LIMITATIONS.md](docs/KNOWN_LIMITATIONS.md).

## Chạy kiểm thử local (Python)
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt
.venv/bin/pytest -v -s tests/
```

## Chạy Frontend build
```bash
cd frontend
npm install
npm run build
```

## Chạy toàn bộ stack với Docker Compose
```bash
cp .env.example .env
docker compose up --build
```
