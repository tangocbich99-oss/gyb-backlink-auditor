import { useMemo, useState } from "react";

interface ActionDef {
  code: string;
  badgeClass: string;
  meaning: string;
  trigger: string;
}

const ACTION_DEFINITIONS: ActionDef[] = [
  {
    code: "AUTO_DISAVOW",
    badgeClass: "bg-red-50 text-brandRed border-brandRed/20",
    meaning: "Đưa vào danh sách disavow tự động ở cấp URL (không tự mở rộng lên cấp domain).",
    trigger: "Match ít nhất 1 rule SP01–SP06, không nằm trong Whitelist/Partner/Override. Bỏ qua Crawl & AI (kể cả SEMrush Lost).",
  },
  {
    code: "DISAVOW_REVIEW",
    badgeClass: "bg-amber-50 text-brandAmber border-brandAmber/20",
    meaning: "Đề xuất disavow nhưng cần SEO Leader/Specialist kiểm tra lại trước khi xuất chính thức.",
    trigger: "Confirmed Spam hoặc High Risk (nhưng không thuộc nhóm High Value) hoặc chưa đủ điều kiện Auto Spam.",
  },
  {
    code: "MANUAL_REVIEW",
    badgeClass: "bg-amber-50 text-brandAmber border-brandAmber/20",
    meaning: "Chuyển hàng đợi rà soát thủ công, tuyệt đối không Auto Disavow.",
    trigger: "Xung đột bảo vệ (Whitelist/Partner nhưng match Spam), High Value + High Risk, bằng chứng mâu thuẫn, hoặc HTTP 403.",
  },
  {
    code: "PROTECT",
    badgeClass: "bg-green-50 text-brandGreen border-brandGreen/20",
    meaning: "Bảo vệ liên kết giá trị cao hoặc đối tác đang hoạt động.",
    trigger: "High Value + Active/Recovered Verified + Low Risk, hoặc link thuộc Whitelist/Partner đang hoạt động.",
  },
  {
    code: "RECOVER_OUTREACH",
    badgeClass: "bg-blue-50 text-brandBlue border-brandBlue/20",
    meaning: "Liên hệ webmaster/đối tác để khôi phục backlink đã bị gỡ.",
    trigger: "High Value + qua Risk Gate + Live Crawler xác nhận REMOVED_VERIFIED.",
  },
  {
    code: "RECOVER_TECHNICAL",
    badgeClass: "bg-blue-50 text-brandBlue border-brandBlue/20",
    meaning: "Sửa lỗi kỹ thuật nội bộ (404, lỗi redirect) trên trang đích.",
    trigger: "High Value + qua Risk Gate + trang đích báo TARGET_BROKEN / lỗi redirect.",
  },
  {
    code: "KEEP",
    badgeClass: "bg-green-50 text-brandGreen border-brandGreen/20",
    meaning: "Giữ nguyên liên kết bình thường, không cần can thiệp.",
    trigger: "Whitelisted không có rủi ro mới, hoặc chất lượng NORMAL không có rủi ro mới.",
  },
  {
    code: "IGNORE",
    badgeClass: "bg-slate-100 text-slate-600 border-slate-200",
    meaning: "Bỏ qua liên kết giá trị thấp nhưng không gây hại (không disavow).",
    trigger: "LOW_VALUE và không có tín hiệu rủi ro mới.",
  },
  {
    code: "MONITOR",
    badgeClass: "bg-slate-100 text-slate-700 border-slate-200",
    meaning: "Theo dõi thêm ở các lần snapshot/audit kế tiếp.",
    trigger: "Chưa đủ bằng chứng/rubric (fallback MD42), thiếu từ snapshot scope không đồng đều, hoặc link NORMAL bị mất.",
  },
  {
    code: "ADDITIONAL_ASSESSMENT",
    badgeClass: "bg-blue-50 text-brandBlue border-brandBlue/20",
    meaning: "Cần thu thập thêm bằng chứng (Quick/Content Crawl hoặc kiểm tra thay thế).",
    trigger: "Protected/High Value/Potential Value nhưng đang báo Lost hoặc thiếu bằng chứng bắt buộc.",
  },
  {
    code: "PENDING",
    badgeClass: "bg-amber-50 text-brandAmber border-brandAmber/20",
    meaning: "Tạm dừng chờ xử lý hoặc chờ điều kiện môi trường/cấu hình.",
    trigger: "Hết ngân sách AI/Crawl, AI trả JSON lỗi sau 1 lần retry, hoặc thiếu rubric B/R/T.",
  },
  {
    code: "EXCLUDE",
    badgeClass: "bg-slate-100 text-slate-500 border-slate-200",
    meaning: "Loại khỏi luồng audit vì không hợp lệ hoặc trùng nội bộ.",
    trigger: "Self-link (cùng registrable domain với target), URL không hợp lệ, hoặc bản ghi trùng xử lý.",
  },
];

const SPAM_RULES = [
  {
    id: "SP01",
    thresholds: "Page AS ≤ 5",
    grouping: "Đơn lẻ từng link",
    requires: "explicit_spam_advertising + contact_or_offer (Telegram/WhatsApp/@handle/mua bán link)",
  },
  {
    id: "SP02",
    thresholds: "Page AS ≤ 5, Domain AS ≤ 10 (mặc định bật)",
    grouping: "Theo normalized_anchor: ≥ 50 unique URLs & ≥ 5 registrable domains",
    requires: "explicit_spam_anchor",
  },
  {
    id: "SP03",
    thresholds: "Page AS ≤ 5",
    grouping: "Theo (signature + contact/distinctive message): ≥ 20 unique URLs",
    requires: "Spam signature + thông điệp/liên hệ đặc trưng",
  },
  {
    id: "SP04",
    thresholds: "Page AS ≤ 5, External links ≥ 1000, Ratio Ext/Int ≥ 10",
    grouping: "Đơn lẻ từng link",
    requires: "explicit_spam_anchor_or_title",
  },
  {
    id: "SP05",
    thresholds: "Page AS ≤ 5",
    grouping: "Theo (domain + URL pattern + anchor/signature): ≥ 30 unique URLs",
    requires: "explicit_spam_advertising",
  },
  {
    id: "SP06",
    thresholds: "Page AS ≤ 5, Domain AS ≤ 10",
    grouping: "Theo spam_signature: ≥ 50 unique URLs & ≥ 10 registrable domains",
    requires: "Match bộ spam_signatures.json",
  },
];

const LINK_STATUSES = [
  { code: "ACTIVE_VERIFIED", desc: "Live Crawler đã truy cập trang nguồn và xác nhận link vẫn tồn tại." },
  { code: "ACTIVE_REPORTED", desc: "SEMrush báo còn link nhưng Live Crawler chưa kiểm tra." },
  { code: "LOST_REPORTED", desc: "SEMrush đánh dấu Lost link — CHƯA phải bằng chứng link đã bị gỡ." },
  { code: "REMOVED_VERIFIED", desc: "Live Crawler tải trang nguồn thành công (HTTP 2xx) và xác nhận không còn link." },
  { code: "ACCESS_RESTRICTED", desc: "Trang nguồn trả HTTP 403 / chặn truy cập — KHÔNG kết luận là đã gỡ link." },
  { code: "UNVERIFIED", desc: "HTTP 429/5xx/timeout hoặc trang dùng JS chưa render tĩnh — cần kiểm tra lại." },
  { code: "RECOVERED_VERIFIED", desc: "Link từng mất đã được Recrawl xác nhận xuất hiện trở lại." },
];

export function GuidePage() {
  const [query, setQuery] = useState("");
  const q = query.trim().toLowerCase();

  const filteredActions = useMemo(
    () =>
      ACTION_DEFINITIONS.filter(
        (a) =>
          !q ||
          a.code.toLowerCase().includes(q) ||
          a.meaning.toLowerCase().includes(q) ||
          a.trigger.toLowerCase().includes(q),
      ),
    [q],
  );

  const filteredSpam = useMemo(
    () =>
      SPAM_RULES.filter(
        (r) =>
          !q ||
          r.id.toLowerCase().includes(q) ||
          r.thresholds.toLowerCase().includes(q) ||
          r.grouping.toLowerCase().includes(q) ||
          r.requires.toLowerCase().includes(q),
      ),
    [q],
  );

  return (
    <div className="space-y-8 max-w-5xl">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-[24px] font-bold text-navy">Hướng dẫn sử dụng & Tiêu chuẩn đánh giá</h1>
          <p className="text-slate-600 mt-1">
            Tra cứu quy trình vận hành, định nghĩa 12 Primary Actions, bộ rule SP01–SP06 và tiêu chuẩn Quality / Recovery.
          </p>
        </div>
        <input
          type="text"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Tìm nhanh (VD: AUTO_DISAVOW, SP01, 403...)"
          className="px-3 py-2 border border-borderSoft rounded-lg text-sm bg-white w-72"
        />
      </div>

      {/* 1. Quy trình 5 bước */}
      <section id="workflow" className="bg-white border border-borderSoft rounded-xl p-5 space-y-3">
        <h2 className="text-base font-bold text-navy">1. Quy trình sử dụng chuẩn (5 bước)</h2>
        <ol className="list-decimal list-inside space-y-2 text-sm text-slate-700">
          <li>
            <strong>Tạo Project:</strong> Bấm <strong>+ Tạo Project</strong> ở thanh bên trái để khai báo Domain, Ngành nghề và Partner Domains.
          </li>
          <li>
            <strong>Nhập dữ liệu (Data Sources):</strong> Chọn cùng lúc 4 file SEMrush CSV (`backlinks`, `_anchors`, `_pages`, `_refdomains`), hệ thống tự nhận diện theo header và bấm <strong>Upload & Confirm Snapshot</strong>.
          </li>
          <li>
            <strong>Chạy Audit Dry-run (Overview & Audit):</strong> Bấm <strong>Chạy Full Audit Dry-run (1-Click)</strong> để chạy tuần tự Spam Rule Engine → Master Decision → Recovery Gate.
          </li>
          <li>
            <strong>Rà soát & Xử lý (Backlink Workbench):</strong> Lọc theo từng nhóm (`Auto Disavow`, `Manual Review`, `High-value / Protect`, `Recovery`), mở <strong>Chi tiết</strong> để thêm Whitelist hoặc Override (có lưu Audit Trail).
          </li>
          <li>
            <strong>Xuất báo cáo (Reports & Export):</strong> Tải `disavow.txt` (UTF-8), `Master Backlink Audit Report.xlsx` (13 sheets) và upload <strong>thủ công</strong> lên Google Search Console.
          </li>
        </ol>
      </section>

      {/* 2. Định nghĩa 12 Actions */}
      <section id="actions" className="space-y-3">
        <h2 className="text-base font-bold text-navy">2. Định nghĩa các Primary Actions</h2>
        <div className="bg-white border border-borderSoft rounded-xl overflow-hidden">
          <table className="w-full text-left border-collapse text-[13px]">
            <thead className="bg-navy text-white">
              <tr>
                <th className="px-4 py-3 font-semibold">Action</th>
                <th className="px-4 py-3 font-semibold">Ý nghĩa nghiệp vụ</th>
                <th className="px-4 py-3 font-semibold">Điều kiện kích hoạt</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-borderSoft">
              {filteredActions.map((a) => (
                <tr key={a.code} className="align-top">
                  <td className="px-4 py-3">
                    <span className={`inline-flex px-2 py-0.5 rounded-md text-xs font-mono font-semibold border ${a.badgeClass}`}>
                      {a.code}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-slate-800">{a.meaning}</td>
                  <td className="px-4 py-3 text-slate-600 text-xs">{a.trigger}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {/* 3. Tiêu chuẩn Hard Spam SP01-SP06 */}
      <section id="spam-rules" className="space-y-3">
        <h2 className="text-base font-bold text-navy">3. Tiêu chuẩn đánh giá Hard Spam (SP01–SP06 · Chế độ 1.0-draft)</h2>
        <div className="bg-amber-50 border border-brandAmber/30 rounded-xl p-4 text-xs text-slate-800 space-y-1">
          <div><strong>Nguyên tắc bất biến:</strong></div>
          <ul className="list-disc list-inside space-y-1">
            <li><strong>Auto Spam = Auto Disavow</strong> ở cấp URL mặc định, bỏ qua Crawl & AI (kể cả SEMrush <code>Lost</code>).</li>
            <li><strong>NULL không phải 0:</strong> Thiếu trường bắt buộc (VD: <code>Page AS = NULL</code>) → <code>NO_MATCH</code>.</li>
            <li><strong>Không dùng tín hiệu yếu đơn độc:</strong> <code>AS = 0</code> đơn độc, IP chung, sitewide, nofollow, lost, hay anchor brand lặp không phải bằng chứng spam độc lập.</li>
            <li><strong>Protection ưu tiên:</strong> Link thuộc Whitelist/Partner/Manual Override sẽ chặn Auto Disavow và chuyển <code>MANUAL_REVIEW</code>.</li>
          </ul>
        </div>
        <div className="bg-white border border-borderSoft rounded-xl overflow-hidden">
          <table className="w-full text-left border-collapse text-[13px]">
            <thead className="bg-navy text-white">
              <tr>
                <th className="px-4 py-3 font-semibold">Rule</th>
                <th className="px-4 py-3 font-semibold">Ngưỡng chỉ số</th>
                <th className="px-4 py-3 font-semibold">Phạm vi gom nhóm (Unique URL / Domain)</th>
                <th className="px-4 py-3 font-semibold">Điều kiện bắt buộc</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-borderSoft">
              {filteredSpam.map((r) => (
                <tr key={r.id} className="align-top">
                  <td className="px-4 py-3 font-mono font-bold text-brandRed">{r.id}</td>
                  <td className="px-4 py-3 text-slate-800">{r.thresholds}</td>
                  <td className="px-4 py-3 text-slate-700 text-xs">{r.grouping}</td>
                  <td className="px-4 py-3 text-slate-600 text-xs">{r.requires}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {/* 4. Quality, Recovery & Link Status */}
      <section id="quality-recovery" className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div className="bg-white border border-borderSoft rounded-xl p-5 space-y-2 text-xs text-slate-700">
          <h3 className="text-sm font-bold text-navy">4A. Tiêu chuẩn Quality Score</h3>
          <p><strong>Trọng số 6 tiêu chí:</strong> Authority (20%), Relevance (25%), Context (20%), Content (15%), Naturalness (10%), Technical (10%).</p>
          <p><strong>Ngưỡng phân hạng:</strong> ≥ 80 High Value · ≥ 60 Potential Value · ≥ 40 Normal · &lt; 40 Low Value.</p>
          <p className="text-brandAmber">
            <strong>Lưu ý BLOCKED:</strong> Hiện mới có rubric cho Relevance & Context; 4 tiêu chí còn lại và <code>screening_predicates</code> đang chờ phê duyệt nên <code>final_score</code> giữ <code>NULL</code>.
          </p>
        </div>

        <div className="bg-white border border-borderSoft rounded-xl p-5 space-y-2 text-xs text-slate-700">
          <h3 className="text-sm font-bold text-navy">4B. Tiêu chuẩn Recovery Priority (RP)</h3>
          <p><strong>Công thức:</strong> <code>RP = 0.4×Q + 0.3×B + 0.2×R + 0.1×T</code> (chỉ tính sau khi qua cổng Risk Gate).</p>
          <p><strong>Ngưỡng ưu tiên:</strong> ≥ 80 P1 · ≥ 60 P2 · ≥ 40 P3 · &lt; 40 P4.</p>
          <p className="text-brandAmber">
            <strong>Lưu ý BLOCKED:</strong> Rubric chấm điểm B/R/T đang là <code>null</code> nên các cơ hội Recovery hiện giữ mức <code>PENDING</code>.
          </p>
        </div>
      </section>

      <section id="link-status" className="space-y-3">
        <h2 className="text-base font-bold text-navy">5. Ý nghĩa trạng thái Link Status (Crawler & SEMrush)</h2>
        <div className="bg-white border border-borderSoft rounded-xl overflow-hidden">
          <table className="w-full text-left border-collapse text-[13px]">
            <thead className="bg-navy text-white">
              <tr>
                <th className="px-4 py-3 font-semibold">Trạng thái</th>
                <th className="px-4 py-3 font-semibold">Giải thích</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-borderSoft">
              {LINK_STATUSES.map((s) => (
                <tr key={s.code}>
                  <td className="px-4 py-2.5 font-mono text-xs font-semibold text-navy">{s.code}</td>
                  <td className="px-4 py-2.5 text-slate-700 text-xs">{s.desc}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
