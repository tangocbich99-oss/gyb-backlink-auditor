# Changelog

## Phase 8 — Release, Security, Performance & Docs (2026-12-01)
- Thêm `tests/test_phase8_release.py` kiểm tra project isolation, idempotency, không lộ secret và benchmark chuẩn hóa 100.000 bản ghi.
- Tạo `docs/KNOWN_LIMITATIONS.md` và cập nhật `README.md` ghi nhận rõ các mục `BLOCKED` chưa kích hoạt production.

## Phase 7 — Complete UI & Reports Export (2026-12-01)
- Triển khai `exporter.py` xuất `disavow.txt` (UTF-8, dedupe unique URL, merge entry cũ, không tự promote domain, đánh dấu Draft nếu chưa xác nhận file cũ), `Master Backlink Audit Report.xlsx` (13 sheets, freeze/filter/wrap, navy header, Be Vietnam Pro, chống formula injection), `Backlink Recovery Report.xlsx` và `Audit Configuration.json`.
- Thêm API `/api/v1/exports` (`POST`, `GET`, `GET /{id}/download`) và `/api/v1/overview`.
- Hoàn thiện toàn bộ 11 trang UI: `OverviewPage.tsx`, `AuditRunsPage.tsx`, `BacklinksPage.tsx` (kèm Detail Drawer & Override), `ReportsPage.tsx`.

## Phase 6 — Decision & Recovery Engine (2026-12-01)
- Triển khai `decision_engine.py` theo 8 nhóm ưu tiên (`validation -> protection_conflict -> auto_spam -> risk -> required_evidence -> recovery -> quality -> fallback`), ưu tiên Live Crawler hơn SEMrush Lost, ghi nhận Override + `decision_history`.
- Triển khai `recovery_engine.py` có cổng kiểm tra Risk Gate, phân biệt outreach/technical/replacement, cập nhật `RECOVERED_VERIFIED` sau recrawl, và giữ `PENDING` khi thiếu rubric B/R/T.
- Thêm API `/api/v1/backlinks`, `/api/v1/backlinks/{id}/override`, `/api/v1/recovery`, `/api/v1/audits/decision-dry-run` và giao diện `RecoveryPage.tsx`, `ManualReviewPage.tsx`.

## Phase 5 — AI Integration (Unified Adapter & Guardrails) (2026-12-01)
- Triển khai `ai_adapter.py` tách dữ liệu website vào `<untrusted_website_data>` chống prompt injection, không lộ secret.
- Triển khai `ai_engine.py`: bỏ qua Auto Spam, chặn gọi AI khi chưa chọn provider (`PENDING_PROVIDER_SELECTION`), kiểm tra ngân sách (`usage_logs`), cache theo `input_hash + provider + model + prompt_version + rubric_version`, từ chối `final_action` và `evidence_refs` giả, retry JSON lỗi tối đa 1 lần rồi chuyển `PENDING`.
- Thêm API `GET /api/v1/usage` và `POST /api/v1/audits/ai-assess`.

## Phase 4 — Quality Screening + Crawler (2026-12-01)
- Triển khai `crawler_ssrf.py` chặn SSRF (chỉ `http`/`https`, chặn IP private/loopback/link-local/metadata trước kết nối và sau mỗi redirect).
- Triển khai `crawler_engine.py` hỗ trợ Quick & Content crawl (BeautifulSoup HTML parser), cache theo `(project_id, fetch_url, crawl_level, crawler_version)` với TTL (`7`/`30` ngày), giữ `403` là `ACCESS_RESTRICTED` và `429`/`5xx`/`timeout` là `UNVERIFIED` (không đánh dấu `REMOVED_VERIFIED`).
- Triển khai `quality_engine.py` loại bỏ Auto Spam khỏi hàng đợi crawl, tính `observed_score`/`coverage_pct` an toàn với `NULL`, và giữ `final_score = NULL` khi `screening_predicates` và 4/6 rubric đang ở trạng thái `BLOCKED`.
- Thêm API `/api/v1/audits/crawl-candidates`, `/api/v1/audits/crawl-url` và trang `HighValuePage.tsx`.

## Phase 3 — Spam Rule Engine (Dry-run Benchmark & Protection) (2026-12-01)
- Triển khai `spam_engine.py` với Protection Gate (whitelist URL/domain, partner_domains, overrides) và bộ rule `SP01`–`SP06` đọc từ `config/spam_rules.json` & `config/spam_signatures.json` ở chế độ `dry-run` (`production_enabled = false`).
- Đảm bảo `Auto Spam = Auto Disavow` (bỏ qua Crawl & AI, áp dụng cả `Lost`), `NULL != 0` (`NO_MATCH` khi thiếu trường bắt buộc), đếm nhóm theo unique source URL & registrable domain (PSL/IDNA).
- Thêm API `/api/v1/whitelist`, `/api/v1/audits/spam-dry-run`, `/api/v1/audits/spam-results` và giao diện `SpamDisavowPage.tsx`.
- Kiểm thử test cases `01, 02, 03, 04, 05, 14, 29` và benchmark đối chiếu trên `sample_data/`.

## Phase 2 — Import & Data Normalization (2026-12-01)
- Thêm `normalization.py` chuẩn hóa domain theo PSL + IDNA, giữ nguyên hoa/thường path/query/scheme, bỏ `#fragment` chỉ cho `fetch_url`, chuẩn hóa anchor NFKC + casefold + whitespace, bảo toàn `NULL`.
- Thêm `csv_importer.py` xử lý 4 file SEMrush CSV, dedupe `backlinks` theo `(project_id, normalized_source_url, normalized_target_url)`, bảo toàn toàn bộ `backlink_observations`, kiểm tra `page_role` cho `indexed_pages` trước khi join và sinh Data Quality Report.
- Thêm API `/api/v1/imports` (`POST`, `GET`, `POST /{id}/confirm`) và giao diện `DataSourcesPage.tsx`.
- Kiểm thử & benchmark trên 4 file thật trong `sample_data/`.

## Phase 1 — Foundation & Architecture (2026-12-01)
- Khởi tạo cấu trúc thư mục `backend/`, `frontend/`, `backend/migrations/`, `tests/`, `docs/`.
- Tạo `docker-compose.yml`, `.env.example`, `backend/Dockerfile`, `frontend/Dockerfile`.
- Định nghĩa đầy đủ 26 bảng SQLAlchemy với UUID, UTC timestamps, foreign keys và `project_id` scope.
- Tạo `config_loader.py` nạp 8 file cấu hình trong `config/` và giữ nguyên trạng thái `production_enabled = false`.
- Triển khai API `/api/v1/health`, `/api/v1/projects` (`GET/POST/PATCH`), `/api/v1/rules` (`GET`) và Celery worker shell.
- Khởi tạo Frontend React/TypeScript/Vite/Tailwind với font Be Vietnam Pro và điều hướng đầy đủ theo `09_UI_UX_SPECIFICATION.md`.
