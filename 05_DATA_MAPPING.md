# Data mapping
Raw headers verified directly from included CSVs:

## hoanglongcomputer.vn-backlinks.csv
Records: 16314

Page ascore, Source title, Source url, Target url, Anchor, External links, Internal links, Nofollow, Sponsored, Ugc, Text, Frame, Form, Image, Sitewide, First seen, Last seen, New link, Lost link

## hoanglongcomputer.vn-backlinks_anchors.csv
Records: 8445

Anchor, Domains, Backlinks, First seen, Last seen

## hoanglongcomputer.vn-backlinks_pages.csv
Records: 30000

Source url, Source title, Response code, Backlinks, Domains, External links, Internal links, Last seen

## hoanglongcomputer.vn-backlinks_refdomains.csv
Records: 1395

Domain ascore, Domain, Backlinks, IP Address, Country, First seen, Last seen

Backlinks mapping: Page ascore→page_as; Source title→source_title; Source url→source_url; Target url→target_url; Anchor→anchor_text; External links→external_links; Internal links→internal_links; Nofollow/Sponsored/Ugc/Text/Frame/Form/Image/Sitewide→is_*; First seen/Last seen→first_seen/last_seen; New link/Lost link→is_new/is_lost. Refdomains: Domain ascore→domain_as, Domain→referring_domain, Backlinks→backlink_count, IP Address→ip_address, Country→country, dates as above. Anchors: Anchor→anchor_text, Domains→referring_domain_count, Backlinks→backlink_count, dates as above. Pages: Source url→reported_page_url, Source title→page_title, Response code→reported_http_status, Backlinks/Domains→counts, External/Internal links→counts, Last seen→last_seen. Validate role before joining pages to target. PSL/IDNA domain normalization; host lowercase, preserve path case/query/scheme, strip fragment only for fetch, preserve raw. NFKC/casefold/whitespace for anchor. NULL missing. Exact host then validated domain join, report unmatched/ambiguous. GSC Performance API page/clicks/impressions/ctr/position/date range; Links manual CSV (no official Links API), optional URL Inspection only authorized property. Snapshot absence not proof of loss. Validate columns, preview, scope, completeness, dedupe, joins, data quality report.
