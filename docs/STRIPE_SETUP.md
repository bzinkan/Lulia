# Stripe setup for Lulia

Subscriptions and credit packs each have a separate switch. Both default to off.
The flags control new sales. Existing customers can still manage or cancel a
subscription, and signed provider events continue to reconcile settled payments.

| Setting | Effect |
| --- | --- |
| `LULIA_BILLING_ENABLED=1` | Offer subscriptions and enforce metering of generated work |
| `LULIA_CREDIT_PACKS_ENABLED=1` | Offer one-time credit packs |
| `CREDITS_ENFORCED=1` | Meter generated work in a pilot without requiring subscription checkout |
| `STRIPE_MODE=test` | Use test resources in local, CI or staging environments |
| `STRIPE_MODE=live` | Use live resources in production only |

## Prices

The catalog in [pricing.py](../src/lms_agents/config/pricing.py) is authoritative.
Use distinct price IDs for each configured item. Subscription prices use a
monthly, licensed, per-unit USD price. Packs use a one-time per-unit USD price.
Checkout compares each price against Stripe before opening a session.

| Price variable | USD | Purpose |
| --- | ---: | --- |
| `STRIPE_PRICE_PRO` | 4.99 | Pro subscription in launch mode |
| `STRIPE_PRICE_BASIC` | 14.99 | Basic subscription in full mode |
| `STRIPE_PRICE_PLUS` | 29.99 | Plus subscription in full mode |
| `STRIPE_PRICE_PREMIUM` | 49.99 | Premium subscription in full mode |
| `STRIPE_PRICE_MAX` | 99.99 | Max subscription in full mode |
| `STRIPE_PRICE_CREDITS_75` | 14.99 | 75 credits |
| `STRIPE_PRICE_CREDITS_200` | 29.99 | 200 credits |
| `STRIPE_PRICE_CREDITS_400` | 49.99 | 400 credits |
| `STRIPE_PRICE_CREDITS_1500` | 99.99 | 1,500 credits |

## Test locally

Use a disposable database and test-mode Stripe account. Keep the test API key
and webhook signing secret in the configured local secret store. Configure
`STRIPE_API_KEY`, `STRIPE_WEBHOOK_SECRET`, and the selected test prices.
The API requires both secrets for checkout. Production and test environments
must have separate credentials, endpoints, databases and price IDs.

For an interactive test run, use the Stripe CLI listener with the local endpoint.

```sh
stripe listen --forward-to http://localhost:8000/api/v1/webhooks/stripe
```

Use the signing secret for that listener. Complete checkout from a synthetic
teacher account so that the customer mapping exists. Verify both that account
and a second teacher with a different balance. For offline regression tests,
the synthetic Stripe fixtures make no calls to the payment provider.

```sh
docker compose exec -T api python -B -m pytest -q -p no:cacheprovider tests/test_billing_isolation.py tests/test_stripe_webhook_idempotency.py tests/test_account_dashboard.py tests/test_teacher_generation_credits.py
```

## Reconcile existing data

Run [the read-only review](../scripts/review_billing_isolation.sql) against a
restored snapshot or approved reporting session with complete visibility.
It returns aggregate counts and stops if row policies would hide records.
Zero findings cover only the listed database invariants. Reconcile each
customer, subscription and invoice with Stripe separately before enabling sales.
Migration 0075 stops on duplicate mappings, assignment debits, payment grants or
refunds. Resolve differences using verified billing evidence. Do not assign a
duplicate to an arbitrary account or discard ledger rows.

For accounts that already had active subscriptions before migration, reconcile
the first period marker with Stripe and the last applied renewal. The first
provider update for such an account preserves the existing wallet to avoid
granting the same credits twice. Verify that a renewal due during the transition
has been credited exactly once.

## Handle notifications

Configure `/api/v1/webhooks/stripe` for subscription creation, update and
deletion, invoice payment success and failure, and successful payment intents.
The API checks signatures and environment, resolves one teacher and verifies the
current subscription with Stripe. A paid activation must have a paid invoice for
the same customer and subscription. Trialing status is also recognized. Changes
to subscription state never reset purchased credits.

A provider lookup failure, unknown mapping, price mismatch or failed write
returns a retryable error. The event receipt and wallet changes commit together.
Inspect the provider event, correct the mapping or configuration, then redeliver
the original event. A duplicate receipt is safe to acknowledge. Before any
authorized live rollout, follow [the AWS release runbook](AWS_DEPLOYMENT_PLAN.md)
and verify the deployed key mode, separate signing secret and both sales gates.

Keep the replay receipts in `processed_webhooks` indefinitely. Each receipt
contains only the Stripe event ID, event type and processing time. It has no
customer, teacher, payment details or event payload. The API cannot delete
receipts. The former monthly deletion job is retired so a late delivery remains
recognizable after 90 days.
