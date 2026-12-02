# Product Requirements — Melorin

## 1. Product boundary

The code implements a multi-store digital service storefront and reseller-management platform. Its central workflow is: a customer enters a store through a web or Telegram channel, authenticates, browses sellable VPN service packages, obtains a quote, pays from that store's wallet, and receives a provisioned account backed by an external VPN panel. The platform operator administers stores, resellers, payment configuration, products, panels, support, finance and operational governance.

This is a code-derived product boundary. It does not imply that every listed workflow is production-ready or commercially approved.

## 2. Actors and authority

| Actor | Authority evidenced by code |
|---|---|
| Anonymous visitor | Read public storefront/catalog information and begin supported sign-in flows |
| Customer | Operate only their own data within the active store context: orders, payments, wallet, VPN accounts, tickets, identity links and rewards |
| Reseller owner | Manage permitted data/configuration of their own store, customers, prices, accounts, payment review and store integrations |
| Platform administrator | Use admin-channel authenticated session, privileged admin APIs, operational controls and cross-store administration |
| Main Telegram bot runner | Transport user updates to Core; business authorization remains in Core |
| Reseller bot runner | Isolated Telegram bot per reseller store, dynamically supervised by Core |
| Worker | Execute durable asynchronous side effects, reconciliation and scheduled maintenance |
| External provider | Payment gateway, VPN panel, Telegram, Google, SMTP, S3-compatible storage or webhook receiver |

**Authority principle:** clients and runners are untrusted presentation/transport surfaces. Core MUST resolve the authenticated actor, channel, store and permission on the server. A client-supplied store identifier MUST NOT by itself grant access.

## 3. Product capabilities

### 3.1 Identity and account access
- Support user identity based on available credentials/identity providers (email/password/code, Google and Telegram flows).
- Issue short-lived access credentials and rotating refresh sessions bound to channel/store context.
- Support account linking, person consolidation, review/reauthentication and account recovery paths.
- Protect administrator access with a separate admin-channel session and TOTP requirement.
- Preserve revocation, session expiry, rate limiting and auditability.

### 3.2 Storefront and catalog
- Expose active stores and public catalog data.
- Support products, packages, bundles, selectable panels/targets, store-specific availability and reseller pricing.
- Calculate a quote from the actual store, currency, selected product/bundle/target and applicable coupon.
- Never imply implicit currency conversion where the store/product currency does not match.

### 3.3 Checkout, payments and finance
- Create an order with an idempotency key and a stable snapshot of the request and price.
- In the current implementation, checkout debits the wallet belonging to the same store; external gateways/manual transfer top up that wallet rather than directly completing an order.
- Support payment intent creation, gateway callbacks, manual receipt review, OCR assistance, bank-SMS reconciliation and refund recovery.
- Record financial movements through a balanced append-only ledger; wallet balance is a projection, not the sole financial source of truth.
- Ensure payment callback replay and concurrent requests cannot duplicate a credit, debit, refund or order.

### 3.4 Provisioning and VPN lifecycle
- Provision an account on a selected panel after a paid order.
- Deliver credentials/subscription links to the originating store/channel.
- Support renewal, queued renewal where applicable, suspension, return/refund rules, account inquiry and live refresh.
- Normalize panel-specific status and capability behavior.
- Reconcile local records with remote panel state and surface orphans/drift for operator review.

### 3.5 Reseller and multi-store
- Onboard a reseller through an application/approval process.
- Create a reseller store with isolated branding, bot, catalog/prices, customers, payment destination and operational policies.
- Enforce store scope on all customer-owned records and owner scope on reseller-owned resources.
- Support Core-driven hosting of multiple reseller Telegram bots without restarting the runner for every store change.

### 3.6 Administration and operations
- Provide platform-level overview, directory, product/catalog, panel, payment, order, reseller, identity, support, integration and audit screens.
- Support scoped operational actions, panel governance, bulk operations, monitoring, reconciliation and feature flags.
- Record privileged actions and make dangerous operations explicit, permission-checked and recoverable.

### 3.7 Engagement and support
- Support notifications, broadcasts, Event Center topics, support tickets, loyalty rewards and referral commissions.
- Deduplicate externally visible notifications and make asynchronous delivery durable.
- Keep reward settlement/reversal tied to order completion/refund rules.

## 4. Core business rules

1. **Store isolation:** a customer can only access their own records in the store context currently used. Another store's or another customer's object should behave as not found, not disclose its existence.
2. **Channel-bound sessions:** an access/refresh session is bound to the channel and store context used to authenticate.
3. **Wallet-first checkout:** an order is paid from the wallet of the same store; gateways/manual transfers fund the wallet.
4. **Idempotency:** retrying the same operation with the same key and same request identity returns the existing result; reusing the key for a different request is a conflict.
5. **Financial atomicity:** order, wallet debit, ledger postings, coupon redemption and related durable event creation must commit atomically.
6. **Outbox delivery:** side effects are delivered asynchronously at least once; handlers and consumers must be idempotent.
7. **Panel uncertainty:** a timeout or unknown remote outcome must not be blindly retried when it could create duplicate remote accounts or charges. Reconcile remote state first.
8. **No silent currency conversion:** price and currency must be compatible with the store and payment destination.
9. **Reseller isolation:** a reseller owner is limited to their own store; platform administration is separate.
10. **Auditability:** financial, security-sensitive and privileged operations must be traceable without logging secrets or unnecessary personal data.
11. **Feature control:** global/store/channel flags may disable critical workflows; maintenance and emergency controls must fail predictably.
12. **No client-side authority:** the server is the final authority for price, ownership, permissions, payment status, provisioning status and reward eligibility.

## 5. Product-level functional requirements

| ID | Requirement | Acceptance evidence |
|---|---|---|
| MEL-FR-PROD-001 | A visitor MUST be able to retrieve a public store catalog without receiving privileged data. | Anonymous HTTP tests; schema/data contract |
| MEL-FR-PROD-002 | A customer MUST authenticate using an enabled identity method and receive a context-bound session. | Identity flow tests; token claims |
| MEL-FR-PROD-003 | A customer MUST only see their own records within the active store. | Cross-user and cross-store negative tests |
| MEL-FR-PROD-004 | A customer MUST be able to quote and submit a purchase using a valid sellable package. | Quote/checkout service tests |
| MEL-FR-PROD-005 | A purchase MUST be idempotent and financially atomic. | Concurrent checkout and ledger contract tests |
| MEL-FR-PROD-006 | A successful paid order MUST enter a durable provisioning workflow. | Outbox and worker integration tests |
| MEL-FR-PROD-007 | The platform MUST reconcile ambiguous external outcomes before retrying non-idempotent operations. | Adapter failure simulation and recovery tests |
| MEL-FR-PROD-008 | A reseller MUST only administer their own store and its permitted resources. | Owner-scope tests |
| MEL-FR-PROD-009 | Platform administrators MUST have separately authenticated privileged access. | Admin 2FA/channel tests |
| MEL-FR-PROD-010 | Financial records MUST be auditable and balanced. | Ledger invariants and daily audit |
| MEL-FR-PROD-011 | Background work MUST survive process restart and worker concurrency. | Outbox lease/retry/concurrency tests |
| MEL-FR-PROD-012 | Customer and admin clients MUST use the same server contracts and error semantics. | OpenAPI/client compatibility tests |

## 6. Non-functional product requirements

- **Security:** default-deny authorization, tenant isolation, secret encryption, secure cookies/tokens, SSRF protection, upload validation, rate limiting and redacted logs.
- **Consistency:** atomic financial state transitions, explicit transaction boundaries, append-only ledger and durable event publication.
- **Reliability:** bounded retries, lease recovery, health/readiness probes, graceful shutdown, backup and restore verification.
- **Performance:** bounded concurrency, pagination, query limits, background processing for expensive OCR/provider calls and observable latency.
- **Maintainability:** enforceable layer dependencies, small module boundaries, explicit provider contracts and typed client schemas.
- **Operability:** health, metrics, logs, traces/correlation IDs, audit trails, reconciliation tools and actionable alerts.
- **Accessibility/localization:** Persian-facing messages are present; complete language, locale and accessibility requirements remain an open product decision.

## 7. Product decisions still required

The owner must explicitly decide supported currencies/countries, refund policy beyond coded limits, retention and deletion periods, support SLAs, uptime/latency targets, expected tenant/user volume, data residency, payment provider contracts, account linking trust policy, legal/compliance requirements and whether multi-region or multi-tenant deployment is a future goal.
