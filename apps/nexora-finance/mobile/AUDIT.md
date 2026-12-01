# Frontend / Mobile Audit

## Repository audit

- Monorepo: `zaynhmi47-hash/nexora-lab-studio`
- Package manager: pnpm 10.15.0.
- Workspace already includes `apps/*/mobile`.
- Existing mobile code was present under `apps/nexora-finance/mobile`, but it only contained a partial `lib/api/tenant.ts` implementation and no Expo application shell.
- Existing web frontends include `apps/nexora-office/web`; `apps/nexora-finance/web` currently contains migration audit documentation rather than an application shell.
- Most other app directories under `apps/` are placeholders with `.gitkeep` files.

## Expo Router baseline

`apps/nexora-finance/mobile` is now a real Expo Router application with:

- Expo SDK 57 baseline.
- Expo Router 57 with file-based routing.
- React Native 0.86 / React 19.2.
- TypeScript strict mode.
- Typed Expo Router routes enabled.
- Metro web support enabled.
- Root API and organization provider boundaries.
- Initial Home / Transactions / Profile tab routes.

## Architecture rules

1. `app/` owns navigation and screens only.
2. `lib/` owns provider-neutral API, auth, organization, and infrastructure adapters.
3. Screens must not contain Firebase/Admin SDK logic directly.
4. Nexora UUIDs remain the internal identity anchor; provider subjects are external identifiers.
5. Tenant-owned API calls must use the active organization context.
6. Mobile configuration must use `EXPO_PUBLIC_*` variables only for non-secret client configuration.
7. Secrets must never be committed to the repository.

## Next audit targets

- Add Expo mobile shells for Dignity, Nexora Education, Nexora News, Nexora Launch, Nexverse, Nexora Social, Nexora Business, and Nexora Studio when each product enters implementation.
- Standardize shared UI/theme primitives under `packages/` before duplicating design systems across apps.
- Add CI jobs for mobile typecheck/lint once the workspace scripts are finalized.
- Add EAS configuration only when a build profile and application identifiers are finalized.


## Stage 13 — Multi-currency foundation (in progress)

- Added a provider-neutral ISO currency metadata module with minor-unit precision for IDR, USD, EUR, GBP, JPY, SGD, AUD, CAD, CNY, INR, KRW, THB, MYR, PHP, VND, AED, SAR, NZD, HKD, KWD, BHD, and OMR.
- Finance accounts can now select a supported currency. Existing accounts retain the IDR default.
- Account-linked transactions must use the same currency as their finance account. This prevents mixed-currency aggregation in a single account ledger; cross-currency conversion is intentionally not implemented yet.
- Statement rows must match their account currency. Removed the database-level IDR-only statement-line constraint through migration 0011.
- CSV and OFX parsing now convert decimal major-unit amounts into integer minor units using the account currency exponent. OFX statement currency is checked against the selected account.
- Internal transfers remain restricted to accounts with the same currency. Same-currency transfer support no longer has an IDR-only service restriction.
- Financial statement APIs now return the account currency. Mobile account creation exposes currency selection and reports format values using the currency exponent.
- CI found and exposed a circular import caused by placing currency primitives inside the eager-imported services package. The module was moved to apps.finance.currency; affected imports were corrected.
- Currency-aware account activity is now implemented: mobile amount input converts major units to minor units, while account balance and transaction history display the account currency.
- Ledger, trial balance, financial reports, reconciliation preview, manual statement rows, CSV totals, and OFX totals now use the account currency and precision.
- Account-scoped transaction API and statement import service default omitted currency values to the account currency; explicit currency mismatches remain rejected by model validation.
- Added backend regression tests for account currency matching/defaults and financial report currency propagation.
- Pending: confirm latest backend and frontend CI, then add explicit FX rate snapshots and base-currency accounting before enabling cross-currency transfers.


### Stage 13 verification snapshot — 2026-12-01

- Backend Django checks, migration consistency, migration application (including finance.0011), and Ruff passed on the verification run.
- Backend regression job: 227 passed, 6 failed. All six failures are in Nexverse manuscript/asset processing tests; no Finance test appears in the failure list.
- Finance mobile TypeScript typecheck passed after correcting the remaining IDR-only reconciliation contract type.
- Frontend isolated workspace passed. Nexverse mobile typecheck failed separately; Dignity, Dating, Nexora Core, and Nexora Muslim typechecks passed in the same run. Nexora Office web was still running at the last status check.
- The complete monorepo CI is therefore not green. Finance-specific checks observed in this run passed, but a fresh full run is still needed after the final backend reconciliation-default and CSV non-finite hardening commits.
- FX-rate snapshots, base/reporting-currency consolidation, and cross-currency transfers remain explicitly out of scope for this foundation increment.


### Stage 13 — Multi-currency foundation and FX snapshots (in progress)
- Supports 23 currencies with explicit minor-unit exponents, including zero-, two-, and three-decimal currencies.
- Finance accounts select one currency; account-linked transactions and statement lines are validated against that account currency.
- CSV and OFX/QFX statement imports normalize major-unit decimal amounts to integer minor units using the selected account currency. OFX currency is checked against the account before import.
- Account activity, manual statement entry, and financial reports use shared currency formatting/parsing. Reports are calculated within one account currency; no cross-account currency aggregation is performed.
- Internal transfers remain same-currency only. Cross-currency transfers are rejected until FX conversion legs and balanced journals are implemented.
- Added immutable, timestamped FinanceExchangeRate snapshots with source/reference metadata, positive-rate and distinct-currency constraints, and migration 0012_finance_exchange_rate.py.
- Added FinanceExchangeRateService to record quotes and resolve the latest quote at or before a requested time. It does not fetch market rates, infer inverse rates, or silently use stale quotes when a max-age bound is supplied.
- Added tests for historical rate resolution, same-currency identity rates, missing inverse pairs, stale-rate rejection, invalid/non-finite rates, timezone-aware observations, and immutable snapshots.
- Pending: run backend tests, Django checks, migration consistency/application, Ruff, and Finance mobile typecheck on the latest head. FX snapshots are not yet attached to transactions or used to post converted amounts; consolidated base-currency reporting and cross-currency transfers remain disabled.


### Stage 13 validation and FX conversion follow-up
- Added a Decimal-only conversion primitive that converts integer minor units using source and target currency exponents, rounds target minor units with ROUND_HALF_UP, and returns the exact quote plus the rounding difference for audit.
- Finance-specific validation on commit 6af362e: Django system checks passed; migration consistency passed; migration 0012 applied successfully; Ruff passed; Finance mobile typecheck passed.
- Backend CI reported 234 passed / 6 failed and API Guardrails reported 252 passed / 6 failed. All six failures were existing Nexverse tests; no Finance failure was reported. Dependency Boundaries frontend passed; backend isolated environment reported the same six Nexverse failures.
- Workspace Frontend CI still has the unrelated Nexverse mobile syntax errors in app/creator/works/[id]/upload.tsx (TS1005 and TS1381). Finance mobile typecheck passed.
- The conversion primitive is not yet used by transaction creation, transfer posting, or financial reports. No converted journal is posted until both sides and FX gain/loss treatment are defined and tested.


### Stage 13 corrected validation — tested code head 7634cbe
- Django system checks, migration consistency, migration application (including 0012), and Ruff all passed.
- Backend CI: 237 passed / 6 failed. API Guardrails: 255 passed / 6 failed. All six failures are in Nexverse; no Finance test failed. The earlier two Finance assertion failures around Decimal string scale were corrected by normalizing the rounding-difference string.
- Finance mobile typecheck passed. Dependency Boundaries frontend isolated workspace passed; backend isolated environment failed only on the same six Nexverse tests.
- Workspace Frontend CI remains blocked by Nexverse mobile parser errors TS1005 and TS1381 in app/creator/works/[id]/upload.tsx. Other workspace checks completed successfully; Nexora Office checks were still running at report time.


### Stage 13 follow-up — Account-scoped FX snapshots (in progress)
- Added an optional FinanceAccount relation to each FX snapshot and migration `0013_finance_exchange_rate_account_scope.py`; legacy unscoped snapshots remain null and are not exposed through account APIs.
- Historical lookup and minor-unit conversion now accept an account scope. An account-specific lookup cannot fall back to another account's quote or to a global quote.
- Added `GET/POST /api/v1/finance/accounts/{account_id}/exchange-rates/`. Personal account access is owner-only; business reads require `finance.read`, and business writes additionally require `finance.write`.
- Added immutable snapshot serializers, validation for supported currency pairs and positive rates, plus API and service tests for account isolation and cross-user denial.
- Mobile now has an account-specific FX history screen, manual quote recording with source/reference, and an entry point from account activity. It clearly labels quote time and does not claim to fetch live rates or enable converted transaction posting.
- Pending: validate migration/model consistency, backend tests and Ruff, and Finance mobile typecheck. Business write-permission tests and end-to-end converted journal posting remain future work.


#### Stage 13 validation update — 2026-12-01
- Django deployment/system checks: passed.
- Migration consistency (`makemigrations --check --dry-run`): passed with no model/migration drift.
- Migration application: Finance migrations `0011`, `0012`, and `0013` applied successfully.
- Ruff for Finance and the selected backend domains: passed after removing one unused import.
- Backend regression run: 243 passed, 6 failed; all six failures are existing Nexverse tests. No Finance test failure was reported.
- Finance mobile TypeScript typecheck: passed, including the new FX history screen and account navigation link.
- Repository-wide CI remains red because of the six Nexverse backend failures and Nexverse mobile syntax/typecheck failures; Nexora Office workspace typecheck was still running at this check.
- Stage 13 account-scoped snapshot/API/mobile implementation is functionally implemented; final CI sign-off and business-role write-permission test coverage remain outstanding. Do not merge yet.

- Added explicit business-role API tests: a member with `finance.read` can list snapshots but cannot create one; an admin with `finance.write` can record a snapshot. These tests passed in the latest backend run.


#### Latest backend/mobile validation for account-scoped FX
- Latest implementation test run: 263 passed, 6 failed; the six failures are all in Nexverse. Finance-specific tests, including the new business read/write permission tests, passed.
- Migration consistency and all Finance migrations through `0013` passed; Ruff passed.
- Finance mobile typecheck passed. Nexverse mobile still fails on syntax errors at `app/creator/works/[id]/upload.tsx` lines 273 and 276. Nexora Office typecheck passed but its separate unit-test step reported 4 failures across 3 test files.
- The account-scoped FX stage is complete at feature level; repository-wide CI is still blocked by unrelated domains. Cross-currency transfer posting and attaching FX snapshots to transaction journals remain deliberately disabled for the next stage.
