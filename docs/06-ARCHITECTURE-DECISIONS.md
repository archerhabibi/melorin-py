 the dashboard contract of Reports.
- Store hub: the eight tabs are drawn as three captioned groups (profile, operational settings, integrations and access) under the heading «مدیریت فروشگاه‌ها و نمایندگان». Tab ids, permissions and `?tab=` deep links are unchanged.
- Admin Team permission matrix, final: bulk panel operations stay `infrastructure` only; support gets no bulk operation. If support ever needs one, add a narrow dedicated permission, never the whole `infrastructure` area. Telegram buttons stay `system` (owner) and sit in «سیستم و امنیت».
- Remaining `authFetch(` call sites (2) are binary CSV downloads (`reports/orders.csv`, report export), which need the raw `Response` and so cannot go through the JSON typed client; they keep the same transport rules.
- r15 verification (2026-11-15, Ubuntu, Python 3.12, Node 22, PostgreSQL 16 from apt, no Docker): API suite (`-m 'not integration and not concurrency'`) 2726 passed, 1 skipped; `tests/postgres` lane 8 passed against a real PostgreSQL; `alembic upgrade head` from an empty database reached the current head (see docs/STATUS.md) and `alembic check` reported no model drift; `mypy` clean with an empty ratchet; admin-web `tsc`, `eslint`, vitest 303 passed. Downgrade is intentionally blocked (restore from backup). Still NOT run here: Docker Compose, real panels, Telegram bots, backup/restore drill, Playwright; run `make deploy-test` on a Docker host before the first release.
- r15 real-stack evidence (2026-11-15, Docker 29 + Compose 2.40 on the test server): `docker compose build` of all 8 images; a bare `up` ran the one-shot `migrate` to exit 0 on an empty database before api/worker/backup started (audit 8.2 confirmed live); `scripts/e2e_smoke.py` against the real stack: ALL PASSED (wallet top-up, purchase, provisioning via worker, outbox, 401/403, channel mismatch, throttling); Playwright (store + admin, built apps with mocked Core): 24 passed, 2 skipped; real encrypted backup (`backup_secure.sh`) and restore drill (`backup_restore_drill.sh` + `backup_restore_verify.sh`): passed, 76 tables restored.
- **Restore-drill finding, fixed:** `backup_secure.sh` called the `pg_dump` wrapper, which picks client 17 in the image (clients 16 and 17 are installed); that archive could NOT be restored into the PostgreSQL 16 server (`unrecognized configuration parameter "transaction_timeout"`). The script now asks the server for `server_version_num` and runs the matching `/usr/lib/postgresql/<major>/bin/pg_dump`. Guarded by `tests/contracts/test_backup_dump_client_matches_server.py`. Backups already made before this fix by the 17 client must be restored with a 17 server or client.
- Playwright specs for the removed legacy bookmarks were deleted; the store-hub spec now expects three captioned groups with eight tabs.
- Still NOT run: a real PasarGuard panel, Telegram bots against Telegram, Caddy/Prometheus/Alertmanager profile, Zarinpal sandbox.

##### r16 - audit follow-up (branch `refactor/audit-r16-impl`)
- **mypy now gates the whole backend** (`files = ["melorin"]`, no ratchet entries): reports, tickets, notifications, loyalty, webhooks, vpn_accounts, admin, panelops, channels and the panel_integrations adapters joined the earlier packages (audit 8.5). Type-only fixes except the failure paths below.
- Adapter mixins (`pasarguard/*`, `sanaei/*`) declare what their host class provides inside `if TYPE_CHECKING:` blocks (no runtime change). Optional adapter capabilities (`ensure_role`, `list_hosts`, ...) are reached through `optional_ops(adapter)` in `adapters/base.py`, always after a `supports()` gate.
- Failure-path behaviour changes (a missing row used to raise `AttributeError`, now a clean answer): `reconcile_account` returns `missing` for a deleted panel; admin ticket message edit, panel admin password reset, server patch with a vanished panel, reconciliation issue action without an account and reseller approval without a target store answer 404 `NotFound`; the panel webhook for a vanished panel answers 401.
- `panelops/bulk.py` is split: lifecycle and reporting stay in `bulk.py`, the worker side (`claim_next`, `execute`, `run_next`) moved unchanged to `panelops/bulk_runner.py`. The commit ratchet follows (6 + 6 = the old 12).
- Infrastructure menu (audit 5.6): three entries, «پنل‌ها و سرورها», «پایش و سلامت» (was «سلامت زیرساخت») and «عملیات مدیریتی» (one hub, tabs «عملیات پنل» and «عملیات گروهی»; `#/panel-ops?tab=bulk`). The stand-alone bulk entry and its slug `bulk-operations` are gone; the dashboard queue «failed_bulk_operations» now links to `panel-ops`. Permission stays `infrastructure` for all three.

##### r17 - audit verification (branch refactor/audit-r17-impl)
- Re-checked every audit item against the r16 code: sections 5, 6, 7, 8.1-8.3, 8.5 and 9 have nothing left open. Menu regroup, Store hub, migrate compose service, web-kit lockfile, whole-backend mypy, panelops split by capability, no router re-exports, no legacy hash aliases, Reports owning /admin/reports/* are in place and test-guarded.
- Kept on purpose (audit 7.3): /admin/reports/summary and /timeseries are the all-time multi-currency dashboard contract, not duplicates of /analytics.
- Product decisions unchanged from r15: bulk panel operations stay infrastructure-only, Telegram buttons stay system (owner).
- r17 verification (2026-11-15, Ubuntu 24.04, Python 3.12, Node 22): lint-imports 8 contracts kept, ruff check and format clean, mypy clean on 349 files, admin-web eslint clean and vitest 303 passed, API suite (not integration, not concurrency) 2728 passed, 1 skipped after fixing 3 bulk tests that now patch bulk_runner.CHUNK.
- r17 stabilization evidence: tests/postgres lane 8 passed on real PostgreSQL 16; alembic upgrade head from an empty DB reached the current head (see docs/STATUS.md) and alembic check found no drift. Not run here: upgrade from an older DB, real panels, Telegram bots, Playwright, backup restore drill (needs a Docker host).

##### r18 - audit implementation (branch refactor/audit-r18-impl)
- Tickets moved to the menu group «اعلان‌ها، ارتباطات و پشتیبانی» (with broadcasts and the event center). UI grouping only: no backend module is merged. Still 8 groups; role matrix pinned by `nav-role-matrix.test.js`.
- Large backend files split behind unchanged facades (`payments.bank_sms` package, `loyalty.service`, `referral.service`, `reports.analytics`). Public names, worker patch points and API contracts are unchanged. `upstream_bot/adapter.py` is intentionally left whole (ordered bot protocol).
- Dead code removed (unreferenced functions, schemas and admin-web exports). Backend modules are kept.
- admin-web moved to `app/`, `api/`, `features/*` (pure moves). `docs/21-ROADMAP-TECHNICAL-DEBT.md` is the live audit status and debt register; `docs/21-ROADMAP-TECHNICAL-DEBT.md` is historical.

##### r19 - audit leftovers (branch refactor/audit-r19-impl)
- `upstream_bot/adapter.py`: defaults moved to `config.py`, mapping store and chat lock to `state.py` (the test patch point is now `upstream_bot.state`). Flows deliberately stay in one class.
- admin-web: shared kit/ui/charts/theme/types/useDialog moved to `src/shared/` (pure move, imports rewritten, tsc/eslint/vitest green).

##### r20 - audit follow-up (branch refactor/audit-r20-impl)
- admin-web PanelsView: the KPI strip, search/filter/sort toolbar and scope banner moved to PanelsToolbar.tsx (pure move, 638 to 562 lines). No behaviour change.
- Re-verified on a clean checkout: lint-imports 8 kept, ruff clean, mypy clean (371 files), admin-web tsc, eslint and vitest (42 files, 309 tests) green.
- Still open on purpose: remaining 500-600 line admin-web bodies (see docs/21-ROADMAP-TECHNICAL-DEBT.md debt register); rotate the GitHub token that was pasted into chat.

- r20 (2): ServerForm to ServerImport, UpstreamBotFields to UpstreamGuide and UpstreamEditors, TelegramLoginSettings to TelegramLoginParts, infra to InfraChain, ReportsView to ReportsSections (typed ReportModel props). Pure moves; typing ratchet lowered 2031 to 2029; tsc, eslint, vitest 309 and 210 UI contract tests green.

##### r21 - final verification (branch refactor/audit-r21-verified)
- Re-ran on the server from branch r20: lint-imports 8 kept, ruff clean (684 files), mypy clean (371 files), API suite 2728 passed / 1 skipped, admin-web tsc and eslint clean, vitest 309 passed (42 files). No code change; all audit items are implemented (see docs/21-ROADMAP-TECHNICAL-DEBT.md). Not run: real panels, Telegram bots, Playwright, restore drill.

##### Person account linking follow-up

- Re-authentication for sensitive linking changes: password if the account has one, else a single-use e-mail code (purpose identity_reauth, bound to the user id). Accounts with neither keep session proof plus the last-login-method guard: accepted for now because the access token is short-lived and a stronger proof (fresh Google sign-in or bot confirmation) would need a product call.
- Audit 13 and 14 stay as decided in r15/r17: bulk panel operations infrastructure-only, Telegram buttons in the system area.

### منبع / Source: `06-ARCHITECTURE-DECISIONS.md`

#### ADR-R1 (2026-11-18): decisions taken for the open business items of audit M-12

Pre-release defaults, recorded so schema and API match; any of them can change before the first release.

| Topic | Decision |
|---|---|
| Refund | Gateway refund is an asynchronous-safe workflow (`refund_operations`). Providers without a refund API (manual card, destination) answer `REFUND_NOT_SUPPORTED` and park in `manual_review`; the admin compensates through an audited wallet reversal. An unknown gateway outcome is never resent blindly. |
| Commission on refund | Commission already paid out is not clawed back automatically; it is flagged for manual review. |
| Currency / FX | No implicit conversion between stores or currencies (unchanged, see I39). Cross-store transfers stay forbidden until a rate source and accounting document exist. |
| Identity linking | Accounts with the same e-mail are never auto-linked without a verified e-mail proof; linking stays an explicit, audited action. |
| Online gateway V1 | Zarinpal only; sandbox verification is a release blocker (M-08). |


#### ADR-R2 (2026-11-18): npm audit policy while picomatch has no patched release

`npm audit` failed the quality gate on GHSA-fc5q-39xc-vjpf (picomatch ReDoS, <=4.0.7, no fixed version published). It is reachable only through dev tooling (vite, vitest, eslint); runtime dependencies report 0 vulnerabilities. Policy: runtime audit (`--omit=dev`) blocks at `high`; dev-tooling audit blocks at `critical`. Revisit when picomatch publishes a fix (then restore `high` for both).

#### ADR-R3 (2026-11-26): "Melorin" is the platform's name, never a store's

Before this decision the product name and the store name were one string: the installer created the main store as `Melorin Main Store`, the storefront hard-coded «ملورین» in its header, footer, title and login button, and the login-code e-mail and the Zarinpal payment description said "Melorin" no matter whose store the customer was in. A reseller's customers therefore saw the platform's brand, and the main store could not be given its own name.

| Topic | Decision |
|---|---|
| Two identities | **Product identity** = Melorin (software, admin panel, operator documentation, admin invitations, the admin's TOTP issuer). **Store identity** = `Store.name`, chosen by the store's owner; it is the brand a customer sees. Nothing assumes a store is called Melorin (a store may choose that name; it is just not the default). |
| One module | `melorin.core.brand` holds `PRODUCT_NAME`, `DEFAULT_MAIN_STORE_NAME`, the single validation `normalize_store_name` (whitespace collapsed, control characters refused, ZWNJ kept, <= 200) and the lookups used by customer-facing text. |
| Naming the main store | `MELORIN_BOOTSTRAP_MAIN_STORE_NAME` (installer question / `MAIN_STORE_NAME`); empty = the neutral default «فروشگاه اصلی». Only the first bootstrap reads it: a re-run never renames an existing store. Renaming later: `PATCH /admin/stores/main` (audited `store.renamed`; resellers keep `PATCH /admin/resellers/{id}`). The slug `main` is an identifier and never changes. |
| Customer-facing text | The login-code, link-e-mail and re-authentication e-mails are sent in the name of the store whose website the request came through (`site_brand`; it never raises, and falls back to the product name only when no store can be determined). The Zarinpal request description is `<store name> <payment id>`; the store name reaches the adapter through `store_payment_settings` (public, never a secret). |
| Customer 2FA and notices | A customer's authenticator app shows the store they signed in to (`POST /me/2fa/setup`: issuer and label are percent-encoded by `brand.otpauth_url`); the admin panel and a session with no store keep the product name. A worker notice that carries no title is headed by its store's name. |
| Installer | `melorin install --store-name NAME` / `MAIN_STORE_NAME` / the sixth interactive question; the name is cleaned of characters Compose's `.env` syntax would reinterpret and cut on a UTF-8 boundary before it is written. |
| Storefront | `store-web` renders the store's own name (from `GET /stores/by-domain/...` or `/stores/main`) in the header, footer, page title and sign-in text; the static HTML shell is neutral. |
| Not changed | The admin panel keeps the product name: it belongs to the operator of the platform, not to a store. Internal identifiers (`MELORIN_*`, `@melorin/*`, the `melorin_brand_name` panel custom variable) are the project's namespace, not a brand shown to customers. |

#### Melorin Change Log

Every change to the project (by anyone: owner, Claude, contractors) is recorded here,
newest first. Git history keeps the exact diff; this file keeps the *why*.

##### It fills itself - nobody has to remember

| Layer | What records the change | Who it covers |
|---|---|---|
| Code (this file) | `.github/workflows/changelog.yml` runs `scripts/changelog_auto.py` on **every push to `main`** and commits an entry for each commit that has none | anyone who pushes, aware of this log or not |
| Server (`var/ops-log.md`) | `scripts/ops_watch.sh` (cron, every 5 min) records new deployed commit, `.env` key changes (names only), hand-edited files, container restarts/crashes | anyone who touches the server |
| Server, deploys | `deploy.yml` writes success/failure with the commit | automatic deploys |
| Server, manual notes | `scripts/ops_log.sh` | people who want to add the *reason* |

Auto entries are honest: fields the author did not supply say "_not provided by the author_".
To make an entry complete without editing this file, put single-line trailers in the commit message
(`make setup-git` enables a template): `Area:`, `Before:`, `Problem:`, `Action:`, `After:`.
A commit that edits this file itself is considered already documented and is skipped.
Commits containing `[skip changelog]` and the bot's own commits are skipped.
If `main` is protected, allow `github-actions[bot]` to bypass so the bot can push the log.

> Entries before 2026-11-09 were archived (T-R12) and live in git tag `changelog-archive-2026-11-09` (`git show changelog-archive-2026-11-09:docs/06-ARCHITECTURE-DECISIONS.md`), per DOCUMENTATION-POLICY.

##### 2026-11-18 - Verification on a real host (PostgreSQL 16, Redis 7, Docker Compose) and deploy diagnostics
- **Area:** tests / ci / ops evidence
- **Evidence (Ubuntu 24.04, 2 vCPU / 4 GB, branch `fix/report-implementation`):** `tests/postgres` 12 passed (including `test_migration_baseline` with `TEST_PG_ADMIN_URL`, and the new `test_refund_concurrency_postgres`: 5 parallel refunds -> 1 gateway call, 1 ledger reversal, the rest `REFUND_IN_PROGRESS`); `docker compose build` of all images; stack `postgres redis migrate api worker store_web admin_web` healthy from an empty database (`0001_initial_baseline`); `scripts/e2e_smoke.py` ALL PASSED (login with TOTP, catalog, top-up approval, purchase, provisioning with the mock panel, RBAC 401/403, channel mismatch, throttling, outbox drained); `load_probe` 30 workers x 20 s on `/health/ready` + `/api/v1/catalog`: 74 rps, p95 984 ms, error rate 0 (1 shared vCPU, includes the proxy-less API only).
- **Deploy (audit M-09):** exit code 255 is ssh's connection-level failure. `deploy.yml` now checks the four secrets and SSH reachability first (`BatchMode`, `ConnectTimeout`) and names the cause (missing secret, wrong key, host key mismatch, unreachable host). The actual cause of run 128 still has to be read from that run's log.
- **Not done:** real provider sandboxes (Sanaei, PasarGuard, Telegram, Zarinpal, S3) need credentials; the Telegram services were not started (no tokens).

##### 2026-11-18 - CI: npm audit policy split (runtime high, dev critical)
- **Area:** ci / docs
- **Before:** `npm audit --include=dev --audit-level=high` failed on an unpatchable dev-only advisory (picomatch).
- **Action:** runtime deps still block at `high`; dev tooling blocks at `critical` (ADR-R2). Gate script and both CI jobs updated.
- **After:** quality gate no longer red for a vulnerability that cannot be fixed and is not shipped.

##### 2026-11-18 - Report remediation: durable refunds, bounded rate limiter, blocking E2E
- **Area:** api / db / ci / docs
- **Before:** `refund_payment` called the gateway while the payment row lock and DB transaction were open; the dev rate-limit fallback never evicted keys; `/health` said `local_degraded` in production while the limiter fails closed; `web-e2e` had `continue-on-error`.
- **Problem:** deep technical audit M-04, M-05, M-10, M-11 (and M-03: manual-card refunds raised `NotImplementedError`).
- **Action:** new `refund_operations` table (state machine pending/processing/succeeded/failed/manual_review, unique idempotency key, lease, attempts); refund = claim (commit) -> gateway without locks -> persist gateway ref -> ledger reversal once; `refund_recovery_job` finishes crashed refunds without a second gateway call and parks unknown outcomes in manual_review; local limiter counters use a monotonic clock, per-key windows, a sweep and a 10,000-key cap; health reports `fail_closed`; E2E job is blocking (not verified locally: no Chromium download in the audit sandbox).
- **After:** a gateway/DB crash can no longer leave an unrecoverable refund; no blind resend. Schema baseline changed (1 new table, 82 total): rebuild dev databases from the baseline.

##### 2026-11-15 - Audit leftovers: whole-backend mypy, bulk split, infrastructure hub
- **Area:** api / admin-web / typing / docs
- **Before:** mypy gated 10 packages (about 235 errors elsewhere), `panelops/bulk.py` held lifecycle and worker in 690 lines, infrastructure had four menu entries with bulk runs apart from panel operations.
- **Problem:** the architecture audit (5.6, 8.4, 8.5) asked for staged typing, smaller files and one operations screen.
- **Action:** every remaining error fixed (annotations, host stubs for adapter mixins, `optional_ops`, guards that answer 404 instead of crashing); `bulk_runner.py` split off; menu is now «پنل‌ها و سرورها» / «پایش و سلامت» / «عملیات مدیریتی» (tabs ops + bulk). Decision: `docs/06-ARCHITECTURE-DECISIONS.md` (r16).
- **After:** `mypy` clean on the whole package; API behaviour unchanged except clean 404/401 answers on vanished-row paths.

##### 2026-11-15 - Pre-release audit: menu regroup, migrate service, web-kit lockfile
- **Area:** admin-web / compose / ci / docs
- **Before:** bulk panel operations sat under sales operations, manual tasks and Telegram buttons had menus that did not match their owner or permission, compose could start API/worker before the schema existed, web-kit had no lockfile.
- **Problem:** confusing admin menu and a fragile first start on a clean server, found by the architecture audit.
- **Action:** menu regrouped by job; manual tasks became the tab "اقدامات تکمیلی" of reseller applications; Telegram buttons moved to system settings; one-shot `migrate` compose service gating api/worker/backup; web-kit lockfile + CI audit; authFetch ratchet; two vulture false positives made explicit. Details: `docs/06-ARCHITECTURE-DECISIONS.md` (r13).
- **After:** fresh `docker compose up -d` migrates first; the menu mirrors the permission model. API behaviour is unchanged.

##### 2026-11-12 - Admin team: invite admins with roles to the web panel
- **Area:** api / admin-web / identity / docs
- **Before:** every admin-panel user was all-powerful and the only way to add one was the CLI bootstrap; there was no role, no invitation and no way to take access away.
- **Problem:** the owner could not give an accountant, a support agent or a viewer their own login without handing over everything.
- **Action:** roles (owner, manager, finance, support, viewer) over permission areas enforced server-side by a path->area table (`domain/admin_access.py`, unknown paths owner-only, empty role = no access); one-time hashed invite links (72h) where the invitee sets their own password and authenticator (`/auth/admin-invite/*`); owner screen "مدیران سامانه" (invite, change role, suspend, reset access, revoke sessions, remove) and "حساب من" for everyone; self-protection and last-owner protection; migration `0055_admin_team` back-fills existing admins as owner. Design: `docs/09-ADMIN-UI-ARCHITECTURE.md`.
- **After:** the owner can add admins from the panel with least-privilege roles; every denial is audited; existing admins keep full access.

##### 2026-11-12 - Persian Telegram alerts; first backup at install
- **Area:** infra / scripts / ops
- **Before:** Telegram alerts were Alertmanager's default English dump (labels, annotations, an internal Prometheus "Source:" link), and the critical `MelorinBackupStale` alert fired about 10 minutes after every install (no backup exists until the 02:00 UTC schedule), then "resolved" by itself.
- **Problem:** hard to read for an Iranian operator; a false critical alarm on every fresh install.
- **Action:** every rule in `infra/alerts.yml` has `summary_fa` and `hint_fa`; `alertmanager-entrypoint.sh` renders a Persian message template (severity, what happened, panel/server/job, hint, start/end in Iran time, no internal link; English summary is the fallback); `post_install.sh` takes the first backup immediately.
- **After:** one readable Persian message per alert group; no false backup alarm after install.

##### 2026-11-12 - HTTPS did not come up after repeated installs (Let's Encrypt rate limit); Redis overcommit
- **Area:** infra / scripts / ops
- **Before:** after several installs of the same domains the post-install check printed "did not answer 200 (got '000')" with no explanation, and the sites had no certificate.
- **Problem:** `melorin uninstall` ran `compose down -v`, which also deleted the `caddy_data` volume (certificates + ACME account), so every reinstall requested new certificates; Let's Encrypt allows 5 per exact hostname set per 7 days (HTTP 429, retry-after shown in the Caddy log). Caddy had no ACME e-mail, so its ZeroSSL fallback never registered. Redis warned that `vm.overcommit_memory` is 0.
- **Action:** Caddyfile sets `email` (from the admin e-mail, passed as `MELORIN_ACME_EMAIL`); uninstall now keeps the certificate volumes; `post_install.sh` explains why HTTPS fails (rate limit with retry time / port 80 unreachable / other issuance error), waits 60 s instead of 30 s, and sets `vm.overcommit_memory=1` persistently.
- **After:** a reinstall reuses the stored certificate. ZeroSSL refuses `.ir` hostnames, so for `.ir` the only CA is Let's Encrypt and an already exhausted limit can only be waited out.

##### 2026-11-11 - Installer wires the Telegram alert receiver; container logs are rotated
- **Area:** scripts / ops / docs
- **Before:** `install_server.sh` never set `ALERT_TELEGRAM_BOT_TOKEN` / `ALERT_TELEGRAM_CHAT_ID`; no service had a log-rotation policy.
- **Problem:** found on a clean-server install (T05/T06): Alertmanager started with "no alert receiver configured", so every Prometheus alert was dropped even though the bot token and the admin's Telegram ID had been given to the installer. Docker's default `json-file` driver never rotates, so logs could slowly fill the disk.
- **Action:** when both bot token and admin ID are supplied the installer now sets the two `ALERT_TELEGRAM_*` keys; `melorin` menu 1 (bot token) and 5 (admin ID) keep them in sync unless a separate alert bot was configured. `docker-compose.yml` gets an `x-logging` anchor (`json-file`, 10m x 3) on all 12 services. Reports: `docs/T05..T08`.
- **After:** verified live: Alertmanager loaded the receiver without the warning and delivered a test alert to the admin's Telegram (`alertmanager_notifications_total{integration="telegram"}` = 1, all failure counters 0); `docker compose config` valid, `scripts/check_ops_p0.py` green; all 12 containers healthy after recreation with `max-size=10m, max-file=3`.

##### 2026-11-09 - Panel backup verification works against a newer panel PostgreSQL
- **Area:** scripts / docs / ops
- **Before:** `scripts/verify_panel_backup.sh` always called the host's `pg_restore`.
- **Problem:** found live on the test host: the panel database is PostgreSQL 17, Ubuntu 24.04 ships `pg_restore` 16, so the check of a perfectly good archive failed with `unsupported version (1.16) in file header`.
- **Action:** optional `PG_RESTORE` (a command, e.g. `docker exec -i pasarguard-timescaledb-1 pg_restore`); the dump is read from stdin; a failure prints pg_restore's message plus a hint. Default behaviour is unchanged. RUNBOOK step 6 documents it.
- **After:** the latest real archive verified on the test host: checksum OK, age decrypt OK, 330 database objects, 9 data entries (certs included). Prometheus checked live after the `nobody` chown: target `up`, 4 rule groups / 21 rules, `melorin_panel_nodes` returns data.

##### 2026-11-09 - PG-12: the store role name is the admin's choice; PG-05 proven on the live panel
- **Area:** api / tests / docs / ops
- **Before:** the store role was the fixed name `melorin-store`; `applied_role()` only recognised that exact name. PG-05 provision/rotate had never been run against a real panel.
- **Problem:** a store (or another deployment) may need its own role name; and "verified on fakes" is not "verified live".
- **Action:** `store_role.normalize_role_name` (default `melorin-store`; 2-32 chars `a-z 0-9 - _`; `owner`, `administrator`, `operator`, `melorin-service` refused, validated BEFORE any panel call). `apply {role_name}` creates that role and records `panel.config.admin_role` + `admin_role_managed`; `plan?role_name=` previews it; `revert` clears both. Admin-web/API client regenerated (`StoreRoleIn.role_name`). Live on the test panel (5.6.0): `rotate` run with a temporary owner key (created and deleted by the operator, never stored) - new service key verified as `melorin-service` before the switch, old key deleted, a stray service key left by an earlier attempt found and removed, panel health read with the new key.
- **After:** 127 tests of the affected area green (SQLite lane, run from the source tree); `gen_docs --check` clean; api-client typecheck + tests green.

##### 2026-11-09 - Live proof on the test panel: three bugs only a real panel showed, branding verified end to end, panel backup complete
- **Area:** api / tests / docs / ops
- **Before:** PG-05, the `melorin-store` role, branding and the panel backup were verified on fakes only; the docs said "existing admins change on their next sync" and "unverified: how `custom_variables` reach the page".
- **Problem:** (1) `sync_all` only re-pushes unfinished rows and `ensure_admin` never sent `role_id`, so an admin that already existed never got the new role; (2) the service role lacked `admin_roles.read_simple` (403 on the role lookup); (3) rotate sent `token_urlsafe(32)` as the service admin's password, which the panel's password rule refuses when it has no special character (422, random); (4) the backup could not read the panel's `privkey.pem` (root, 0600) as the worker's non-root user.
- **Action:** `ensure_admin` moves an existing admin to the wanted role (never an owner); `store_role.apply/revert` flag the panel's admin rows for the next sync; `admin_roles.read_simple` added to the single capability table; service admin password built with `generate_password()`; ACL for uid 10001 on the panel cert directory (operator step, RUNBOOK). Live results: `ml_main` now holds `melorin-store` on the panel; rotate works repeatedly; branding applied for a test store -> a test user's subscription page shows brand name, support link and logo (so `user.admin.custom_variables` is the right path; the template needed no change); then reverted and the test user deleted. Panel backup now holds database + certs + templates (195 KB) and `verify_panel_backup.sh` passed (330 DB objects, 9 data entries).
- **After:** affected tests green (new: role move, owner untouched, password rule, flagged rows); ruff clean; temporary owner keys created for the proof were deleted; the old owner key `bot` is still active on the panel (revoke it there).

##### 2026-11-09 - Mediator rework: verification pass (layering contract, near-expiry warning, formatting)
- **Area:** api / worker / tests / docs
- **Before:** `import-linter` reported the layers contract BROKEN on this branch (`vpn.manual_assign` imported `catalog.service`); `near_expiry_job` warned from Melorin's sold expiry alone, so an `on_hold` account (clock not started) or an account renewed on the panel could get a wrong "ends soon" notice; four PG-12 files were not `ruff format`-clean.
- **Problem:** the sold expiry is Melorin's entitlement, not the panel's "now"; a warning is a statement about "now".
- **Action:** `product_snapshot` moved to `domain/product_snapshot.py` (pure; `catalog` and `vpn` both use it, 6/6 contracts kept). `near_expiry_job` now nominates candidates from the sold expiry and sends only after a live read says the panel agrees (not `on_hold`, panel expiry inside the window); a panel that does not answer sends nothing and leaves the flag unset so the next run retries; accounts without a panel keep the sold expiry. New test `test_near_expiry_warning_is_sent_only_when_the_panel_agrees`. Formatting fixed.
- **After:** verified on this branch: backend suite 2319 passed / 10 skipped; mediator, live-view, manual-assign, connections and PostgreSQL concurrency tests also green on PostgreSQL 16; `alembic upgrade tip` -> `downgrade 0050` -> `upgrade head` -> `alembic check` clean; `ruff check`/`format` clean; admin-web 212 and store-web 76 vitest tests pass, both lint (0 errors) and admin-web build pass.

##### 2026-11-09 - PG-12: vetted base subscription template that reads the `melorin_*` variables
- **Area:** infra / docs / tests
- **Before:** branding values were written into the store admin's `custom_variables`, but nothing in the repo could display them.
- **Problem:** without an installed page template the "apply to panel" step changes nothing a customer sees. PasarGuard's docs say the subscription page is built from the admin's `sub_template` or the default template (Jinja) but do not say how `custom_variables` reach a template.
- **Action:** `infra/sub-template/index.html`: one fixed, operator-installed page (no script, no external request, CSP `default-src 'none'`, every value escaped with `|e`, only https/tg links and https logo accepted, neutral page when variables are absent). It tries `admin.custom_variables` and `custom_variables`. Melorin still never writes `sub_template` or HTML. `tests/test_sub_template.py` renders it with an escaping-off Jinja environment (worst case).
- **After:** 5 new tests pass. STILL UNVERIFIED on a live panel: under which name the panel exposes `custom_variables` to the template; the first apply on a test store must confirm it, and the template line that reads them must be adjusted if not.

##### 2026-11-09 - PG-12: screens for store usage report and subscription branding (store-web, admin-web)
- **Area:** store-web / admin-web / tests
- **Before:** the usage-report API (`/reseller/usage-report`), the branding fields API (`/reseller/sub-branding`) and the admin apply/revert API existed, but no web screen used them; only the reseller bot showed the usage report.
- **Problem:** a store owner on the site could not see usage or set the subscription-page brand, and the admin had no button for the audited "apply to panel" step.
- **Action:** store-web: new tab "گزارش مصرف" (`ResellerUsage.jsx`: live summary, 5 top consumers, "temporarily unavailable" and no numbers when the panel does not answer, never IP/links) and a branding form under "ادمین پنل" (`ResellerSubBranding.jsx`: name, support link, logo; saves only changed fields, nothing is sent to a panel). admin-web: `SubBrandingCard.jsx` in the panel-admin drawer (shows wanted vs on-panel, apply/remove only after typing the panel name, disabled while the panel is unreachable). No backend change.
- **After:** 4 new store-web tests (76 total) and 3 new admin-web tests (212 total) pass; the 26 backend tests of both features pass. The panel's page template reading `melorin_*` variables is still unverified on a live panel (PasarGuard docs do not describe it).

##### Entry template

```
### YYYY-MM-DD HH:MM UTC - <who> - <area>
- **Before:** state/behaviour before the change
- **Problem:** the bug, error or missing piece (with error text / evidence)
- **Action:** what was changed to fix it (files, commands)
- **After:** verified result (tests run, health check, screenshot)
- **Ref:** commit hash / PR
```

Never write secrets (tokens, passwords, keys, `.env` values) in this file.

---

<!-- AUTO-ENTRIES-BELOW (newest first) -->

###### 2026-11-26 - Claude (with owner) - Mandatory channel membership (force join) for the main bot
- **Before:** every Telegram user got a Core session from `POST /auth/telegram/bot`; there was no way to require joining the store's channel.
- **Problem:** the owner wants main-bot users to join one or more channels first, switchable from the admin panel.
- **Action:** pure rules in `domain/channel_join.py`; new module `modules/channel_gate` (getChatMember with the main bot token, positive answers cached per user + channel set, negatives never cached, fail-open on unreadable channels / Telegram outage with metrics); the bot sign-in keeps the sign-up and referral but answers `403 CHANNEL_JOIN_REQUIRED` with `{title, url}` of the missing channels; reseller bots never gated. Admin `GET/PUT /admin/telegram/channel-join` (audited) + `POST .../check` with typed response models; bot join screen + "✅ عضو شدم" with deep-link replay; admin-web page «عضویت اجباری کانال» (switch, up to 5 channels, ordering, message, cache, live preview, Telegram check before enabling). Decision: enforcement in Core (not the runner) so it cannot be bypassed and the runner stays transport-only.
- **After:** API: `test_channel_join_domain.py`, `test_channel_join_http.py`, contracts, admin access, lint-imports pass; telegram-main/reseller suites pass; admin-web 48 files / 370+ tests, lint, typecheck, build pass. NOT tested against live Telegram.
- **Ref:** branch `feat/channel-join-gate`

###### 2026-11-09 - Claude (with owner) - PG-12 per-store subscription branding
- **Before:** every store's subscription page carried the shared panel branding; `stores.branding` was free-form JSON replaced wholesale by the owner patch.
- **Problem:** a reseller could not show its own name, support link or logo; a free-form value that a panel page may print is an injection risk.
- **Action:** `modules/vpn_accounts/sub_branding.py` (validated fields in `stores.branding["sub"]`; admin `preview` / `apply` / `revert` writing three `custom_variables` keys of the store's panel admin, other keys kept, read-back verified with restore, typed panel name, audited without values); owner `GET/PUT /stores/{id}/reseller/sub-branding`; the generic branding patch can no longer set or wipe `sub`/`sub_applied`; adapter `read_custom_variables` / `write_custom_variables`; no `sub_template`, no HTML from stores.
- **After:** `tests/test_sub_branding.py` (9 tests) and the 5.6.0 contract replay pass. No migration. NOT run against a live panel; how the panel page reads `custom_variables` is unconfirmed.
- **Ref:** this commit

### منبع / Source: `06-ARCHITECTURE-DECISIONS.md`

#### History

All former phase reports, completion notes and audits are preserved in git under the annotated tag
**`docs-history-2026-10-22`** (the commit just before they were removed from the working tree). They are
evidence of what changed and why - **never current status or release approval** (see `docs/STATUS.md` and
`docs/20-TESTING-QUALITY-RELEASE.md`).

Read one:

```bash
git show docs-history-2026-10-22:docs/history/<file>
git ls-tree --name-only docs-history-2026-10-22 docs/history/    # list them all
git checkout docs-history-2026-10-22 -- docs/history/<file>        # restore one temporarily
```

The same tag also holds the pre-merge document set (separate EN/FA setup guides, `API-ROUTES-ACTIVE.md`, `API-IMPLEMENTATION.md`,
`12-Change-Log-v1.1.md`, `15-Store-Isolation-Rollout.md`, `RUNTIME-EVIDENCE.md`, `TELEGRAM-SCOPE.md`, `BACKUP-IMPLEMENTATION.md`,
`INFRA_REDESIGN_FA.md`, `RESELLER_BOT_DESIGN_FA.md`, `FULL_PROJECT_AUDIT.md`, `DOCUMENTATION-STATUS.md`).

##### Kept in `docs/history/` because tests and guards read them

| File | Title |
|---|---|
| `06-ARCHITECTURE-DECISIONS.md` (archived in Git history) | I33: documentation status policy |
| `06-ARCHITECTURE-DECISIONS.md` (archived in Git history) | I39: IRT/IRR compatibility audit |
| `15-PAYMENTS-WALLET-FINANCE.md` (archived in Git history) | I40: currency/payment contract |
| `18-OPERATIONS-DEPLOYMENT-DR.md` (archived in Git history) | I41: backup and restore drill |

##### Index of the 84 reports now only in the tag

###### I - infrastructure / hardening passes (I17-I66) (45)

| File | Title |
|---|---|
| `I17_BOOTSTRAP.md` | I17: first-install bootstrap |
| `I18_WORKER_MODEL_REGISTRATION.md` | I18: worker model registration |
| `I19_OUTBOX_SESSION_SAFETY.md` | I19: outbox session safety and replay protection |
| `I20_ARQ_SCHEDULER.md` | I20: reliable ARQ polling |
| `I21_WEB_LOCKFILES.md` | I21: Web dependency lockfiles |
| `I22_CI_QUALITY_GATE.md` | I22: CI quality gate |
| `I23_WORKER_ADAPTER_IMPORT.md` | I23: worker adapter registry import |
| `I24_SSRF_GUARD.md` | I24: webhook SSRF guard |
| `I25_RATE_LIMIT_HARDENING.md` | I25: rate-limit and login throttling |
| `I26_OPERATIONAL_ENDPOINTS.md` | I26: operational endpoint exposure |
| `I27_ASYNC_INTEGRATION_TESTS.md` | I27: async and integration test depth |
| `I28_LINT_GATE.md` | I28: lint gate cleanup |
| `I29_FRONTEND_RUNTIME_DATA.md` | I29: frontend runtime data |
| `I30_TOKEN_STORAGE.md` | I30: browser token storage |
| `I31_READINESS_OBSERVABILITY.md` | I31: readiness and worker observability |
| `I32_SINGLE_WORKER_ENTRYPOINT.md` | I32: single worker entrypoint |
| `I34_EXTERNAL_INTEGRATIONS.md` | I34: external integration smoke gate |
| `I35_TEST_MATRIX.md` | I35: test matrix and runtime evidence |
| `I36_OPERATIONS_CLI.md` | I36: operations CLI |
| `I37_PRIVACY_RETENTION.md` | I37: privacy retention job |
| `I38_PGCLOCK_GATEWAYS_IRT.md` | PGClockBot payment destination integration |
| `I42_ADMIN_FRONTEND_AUTH.md` | I42 — Admin frontend auth/runtime fix |
| `I43_SANAEI_3XUI_ADAPTER.md` | I43 — تکمیل Adapter پنل سنایی (3x-ui) |
| `I45_J01_DEPENDENCY_HARDENING.md` | I45: J01 Dependency Hardening |
| `I46_J02_TRUSTED_PROXY_CIDR.md` | I46: J02 Trusted Proxy CIDR Handling |
| `I47_J03_IDEMPOTENCY_RACE.md` | I47: J03 Concurrent Idempotency-Key Requests |
| `I48_STORE_SCOPED_RESELLERS.md` | I48: Store-Scoped Reseller Model |
| `I49_J04_ENVIRONMENT_SAFETY.md` | I49: J04 Environment Safety |
| `I50_J05_TEST_STRATEGY.md` | I50: J05 Test Strategy and Coverage Gate |
| `I51_J06_STAGING_EVIDENCE.md` | I51: J06 Staging Evidence Gate |
| `I52_J07_REDIS_RATE_LIMIT_POLICY.md` | I52: J07 Redis Outage Rate-Limit Policy |
| `I53_J08_READINESS_HEALTHCHECKS.md` | I53: J08 Readiness Semantics and Healthchecks |
| `I54_J09_OPERATIONAL_ENDPOINT_AUTH.md` | I54: J09 Operational Endpoint Authentication |
| `I55_J10_ASYNC_PASSWORD_KDF.md` | I55: J10 Async Password KDF |
| `I56_J11_ADMIN_SECURITY.md` | I56: J11 Admin Security |
| `I57_J12_FIXED_PAYMENT_CALLBACK_ORIGIN.md` | I57: J12 Fixed Payment Callback Origin |
| `I58_J13_FRONTEND_DEPENDENCY_HARDENING.md` | I58: J13 Frontend Dependency Hardening |
| `I59_J14_REPORTS_REFERRALS.md` | I59: Reports and Referral Modules |
| `I60_J15_MULTI_STORE_RESELLER_BOTS.md` | I60: J15 Multi-Store Reseller Bots |
| `I61_BOT_STORE_OWNER_MAPPING.md` | I61: Bot, Store, Owner Mapping |
| `I62_J16_OBSERVABILITY_ALERTING.md` | I62: Observability and Alerting |
| `I63_J17_EXPLICIT_CORS_POLICY.md` | I63: J17 Explicit CORS Policy |
| `I64_J18_HTTPONLY_ADMIN_SESSION.md` | I64: J18 HttpOnly Admin Session |
| `I65_J19_QUALITY_GATE_HARDENING.md` | I65: J19 Quality Gate Hardening |
| `I66_J20_DOCUMENTATION_CONSOLIDATION.md` | I66: J20 Documentation Consolidation |

###### F / H / CI - finding and completion reports (37)

| File | Title |
|---|---|
| `Melorin_Admin_Web_Completion_FA.md` | تکمیل اجزای پنل Admin Web |
| `Melorin_CI_Execution_EN.md` | Melorin CI Execution |
| `Melorin_CI_Execution_FA.md` | اجرای CI ملورین |
| `Melorin_F001-F005_Refresh_FA.md` | بازبینی نهایی F001 تا F005 |
| `Melorin_F001-F010_Completion_EN.md` | Melorin F001-F010 Completion |
| `Melorin_F001-F010_Completion_FA.md` | تکمیل F001 تا F010 ملورین |
| `Melorin_F001-F010_Final_EN.md` | Melorin F001-F010 Final Completion |
| `Melorin_F001-F010_Final_FA.md` | تکمیل نهایی F001 تا F010 ملورین |
| `Melorin_F002-F005_Completion_EN.md` | Melorin F002-F005 Completion |
| `Melorin_F002-F005_Completion_FA.md` | تکمیل F002 تا F005 ملورین |
| `Melorin_F005-F008_Completion_FA.md` | تکمیل F005 تا F008 ملورین |
| `Melorin_F007-F010_Completion_FA.md` | تکمیل F007 تا F010 ملورین |
| `Melorin_F010-F013_Completion_FA.md` | تکمیل F010 تا F013 ملورین |
| `Melorin_F010-F015_Completion_EN.md` | Melorin F010-F015 Completion |
| `Melorin_F010-F015_Completion_FA.md` | تکمیل F010 تا F015 ملورین |
| `Melorin_F015-F018_Completion_FA.md` | تکمیل F015 تا F018 ملورین |
| `Melorin_F015-F038_Final_Completion_FA.md` | Melorin F015-F038 Final Completion |
| `Melorin_F019-F021_Completion_FA.md` | تکمیل F019 تا F021 ملورین |
| `Melorin_F021-F023_Completion_FA.md` | تکمیل F021 تا F023 ملورین |
| `Melorin_F024-F026_Completion_FA.md` | تکمیل F024 تا F026 ملورین |
| `Melorin_F026-F032_Completion_FA.md` | تکمیل F026 تا F032 ملورین |
| `Melorin_F027-F030_Completion_FA.md` | تکمیل F027 تا F030 ملورین |
| `Melorin_F031-F033_Completion_FA.md` | تکمیل F031 تا F033 ملورین |
| `Melorin_F033-F038_Completion_FA.md` | تکمیل F033 تا F038 ملورین |
| `Melorin_H001_Completion_FA.md` | تکمیل H001: نصب و پیش‌نیازهای اجرای واقعی |
| `Melorin_H002_Completion_FA.md` | تکمیل H002: explicit Alembic baseline |
| `Melorin_H003_Completion_FA.md` | تکمیل H003: اتصال واقعی وضعیت Backup به Admin Web |
| `Melorin_H004_Completion_FA.md` | تکمیل H004: reproducible Web dependencies |
| `Melorin_H005_Completion_FA.md` | تکمیل نهایی H005: Telegram runner واقعی |
| `Melorin_H006_Completion_FA.md` | تکمیل H006: refund واقعی پرداخت |
| `Melorin_H007_Completion_FA.md` | تکمیل H007: backup orchestration و restore evidence boundary |
| `Melorin_H008_Completion_FA.md` | تکمیل H008: provider/panel و DNS runtime boundaries |
| `Melorin_H009_Completion_FA.md` | تکمیل H009: صحت مالی و concurrency evidence |
| `Melorin_H010_Completion_FA.md` | تکمیل H010: Observability عملیاتی |
| `Melorin_H011_Completion_FA.md` | تکمیل H011: release evidence matrix و یکپارچه‌سازی مستندات |
| `Melorin_H012_Completion_FA.md` | تکمیل H012: quality gate و test/contract suite |
| `Melorin_Website_Completion_FA.md` | تکمیل بخش وبسایت Melorin |

###### Audits and reviews (2)

| File | Title |
|---|---|
| `FINAL_IMPLEMENTATION_REPORT.md` | Melorin Comprehensive Implementation Report |
| `REVIEW_CHANGES_2026-10-12.md` | Comprehensive review changes - 2026-10-12 |

### منبع / Source: `history/I33_DOCUMENTATION_STATUS.md`

#### I33: documentation status policy

The release evidence matrix is the single source of current release status.
Phase and finding completion reports remain useful historical records, but
cannot imply runtime or production approval.

The policy is enforced by the release-matrix checker and documented in both
the matrix and the project README. New implementation work must land in source
and tests first, then update the canonical evidence record.

### منبع / Source: `history/I39_IRT_IRR_AUDIT.md`

#### I39: IRT/IRR compatibility audit

The currency boundary is now explicit:

- **IRT** is the user-facing default for new stores, wallets, products, and
  concurrency smoke data.
- **IRR** remains supported only when a Store or legacy record explicitly uses
  it.
- Wallet, ledger, order, payment, coupon, commission, and reseller operations
  continue to require exact currency matching. No implicit application-level
  conversion is allowed.
- Zarinpal converts IRT to rial at the adapter edge only, using `amount * 10`
  for request/verify, while Melorin records the original IRT amount and
  currency.

Existing IRR records are not rewritten. A migration or financial reconciliation
is required before changing any existing Store currency. Provider sandbox
verification is still required before release.

### I67: مالیات عملیاتی، صف تطبیق و انتشار امن / Financial reconciliation and release gates

- **Before:** payment inquiry selected a fixed prefix of the oldest pending rows and filtered exponential backoff in Python; a large backlog could starve newer due payments. The daily ledger audit inspected only the first 100 rows per category, without a pagination path. Worker logs could contain financial findings without a Prometheus alert.
- **Problem:** a successful scheduled job did not prove that the entire outstanding financial queue had been inspected or that findings reached the operator.
- **Action:** persist `next_at` in payment reconciliation metadata and filter due rows in SQL, including translating the existing `last_at`/`count` backoff of legacy rows into due-time predicates; expose durable backlog gauges and alerts from the worker metrics endpoint; add stable ordered pagination to ledger audit and consume every page in the daily job. Align the upstream-bot local fallback scan with `get()`. Require release tags to point to a main-ancestry commit with a successful CI push run for that exact SHA. Exclude the local `.venv` from source secret scanning so the documented install-then-quality-gate workflow does not inspect vendored test/development dependencies.
- **After:** regression tests cover backoff starvation (including legacy rows), Redis-flush local mapping consistency, and ledger audit pagination beyond 100 rows. The secret scanner checks source/config rather than the local Python environment. CI remains the authority for test status; provider and production evidence remain separate.

### I68: ژورنال پایدار عملیات پنل بالادستی / Durable upstream-panel operation journal

- **Before:** upstream-bot purchase and paid-renewal state (pending delivery/renewal, upstream reference and subscription URL) existed in Redis plus a process-local fallback. The Melorin `Order` already had a stable UUID, but the operation state was not durable after Redis loss or a worker restart.
- **Problem:** a parent-bot confirmation could have charged the provider while the delivery response was delayed or the worker died. Losing the Redis record could make a retry unable to distinguish an uncertain charge from a purchase that had never started.
- **Action:** add nullable `orders.panel_operation_state` in Alembic revision `0002_upstream_bot_ops`. Order-scoped purchases and paid renewals use the order UUID; PostgreSQL is authoritative and commits the pending intent before the external confirm click, then stores the delivered account state or renewal evidence. The independent DB write uses the shared `core.uow.unit_of_work`; a missing/corrupt journal fails closed and never falls back to stale Redis for an order-scoped call. On provisioning completion, refresh the journal attribute and clear it in the same transaction that persists `VpnAccount.panel_ref` and completion events. Redis remains a cache and chat lock, not the source of truth.
- **After:** PostgreSQL tests cover worker restart + Redis flush, delayed purchase delivery and renewal reconciliation without duplicate payment, corrupt journal fail-closed behavior, stale cache isolation, username/order binding, and clearing a journal when the main provisioning session had loaded a stale Order instance. The migration is verified against an empty PostgreSQL database and the schema/model diff remains clean.

### I69: محرک امن انتشار و نسخه / Release trigger and exact-SHA verification

- **Before:** the release workflow used a regex-like tag filter in a GitHub Actions glob field, queried workflow runs with `status=success`, and only validated the tag/version after the workflow started.
- **Problem:** ordinary `vX.Y.Z` tags may not match the glob as intended, and `success` is a conclusion rather than a run status in the Actions workflow-runs API. The release gate could fail to start or fail to find the successful CI run.
- **Action:** trigger on `v*`, let `check_release_version.py` enforce the strict canonical `vX.Y.Z` tag, query completed runs, and require a successful `push` run for the exact tag SHA plus ancestry from `origin/main`.
- **After:** a regression contract checks the broad tag trigger, main ancestry and exact-SHA successful CI predicate.

## منابع و ارجاع‌ها / References

- کد و تست‌های مرتبط در `apps/` و `scripts/`؛ سند فهرست: [00](00-DOCUMENTATION-INDEX.md).
