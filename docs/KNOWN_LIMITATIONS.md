# Known Limitations & Blocked Production Items

Theo [12_DECISIONS_REQUIRED.md](../12_DECISIONS_REQUIRED.md), các hạng mục sau **chưa được kích hoạt production** và chỉ chạy ở chế độ `1.0-draft` / `dry-run` cho tới khi chủ dự án/chuyên gia SEO xác nhận:

1. **Spam Rules (`config/spam_rules.json` & `config/spam_signatures.json`):**
   - `production_enabled = false`.
   - Bộ `spam_signatures.json` được trích từ `sample_data`, chưa có benchmark kiểm định độc lập trên nhiều site khác nhau (precision / false-positive rate).
   - Định nghĩa chi tiết của `explicit_spam_advertising`, `contact_or_offer`, và `domain_url_pattern_anchor_or_signature` (SP05) đang dùng heuristic nháp.

2. **Quality Screening & Final Scoring (`config/quality_rules.json` & `config/quality_weights.json`):**
   - `screening_predicates = null`, `production_enabled = false`.
   - `ai_rubric.json` mới có rubric cho `relevance` và `context`; 4 tiêu chí còn lại (`authority`, `content`, `naturalness`, `technical`) đang là `null` → `final_score` luôn giữ `NULL` (`NOT_ASSESSED`).

3. **AI Provider & Budget (`config/ai_rubric.json`):**
   - `provider = null` — chưa chọn nhà cung cấp/model/ngân sách và chưa có API key. Khi chưa cấu hình, mọi yêu cầu AI trả về `PENDING_PROVIDER_SELECTION`.

4. **Decision Precedence & Recovery B/R/T (`config/decision_rules.json` & `config/recovery_rules.json`):**
   - `decision_rules.json` là catalog `MD01`–`MD42` ở trạng thái `production_enabled = false`.
   - `recovery_rules.json` có `rubrics = null` → điểm `RP` giữ `NULL` và `priority_tier = PENDING`.

5. **Tích hợp Google Search Console & Docker Compose:**
   - GSC Performance API và URL Inspection chưa có OAuth credentials.
   - `docker-compose.yml` (PostgreSQL 16 + Redis 7 + Celery worker) chưa chạy kiểm chứng thực tế trên máy do chưa cài Docker Desktop.
