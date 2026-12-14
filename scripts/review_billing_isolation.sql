-- Billing review for an approved, full-visibility reporting session or restored snapshot.
-- Run before migration 0075 and again after reconciliation. Only aggregate counts leave
-- PostgreSQL. An empty report after an error must never be interpreted as zero findings.
BEGIN TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY;
SET LOCAL statement_timeout = '60s';
SET LOCAL lock_timeout = '3s';

DO $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM unnest(ARRAY['public.teachers', 'public.subscription_history', 'public.invoices',
                                  'public.credit_transactions_v2', 'public.assignments']) AS tables(name)
        WHERE row_security_active(name::regclass)
    ) THEN
        RAISE EXCEPTION 'The review session has filtered visibility. No global billing conclusion is possible.';
    END IF;
END $$;

WITH ledger AS NOT MATERIALIZED (
    SELECT transaction_id, teacher_id, type, reference_type, reference_id, amount, balance_after
    FROM public.credit_transactions_v2
), findings AS (
    SELECT 'duplicate_customer_ids' AS check_name, count(*) AS finding_count FROM (
        SELECT stripe_customer_id FROM public.teachers WHERE stripe_customer_id IS NOT NULL
        GROUP BY stripe_customer_id HAVING count(*) > 1
    ) AS duplicates
    UNION ALL
    SELECT 'duplicate_subscription_ids', count(*) FROM (
        SELECT stripe_subscription_id FROM public.teachers WHERE stripe_subscription_id IS NOT NULL
        GROUP BY stripe_subscription_id HAVING count(*) > 1
    ) AS duplicates
    UNION ALL
    SELECT 'subscription_without_customer', count(*) FROM public.teachers
    WHERE stripe_subscription_id IS NOT NULL AND stripe_customer_id IS NULL
    UNION ALL
    SELECT 'subscription_history_owner_mismatch', count(*) FROM public.subscription_history h
    JOIN public.teachers t ON t.stripe_subscription_id = h.stripe_subscription_id
    WHERE h.teacher_id IS DISTINCT FROM t.teacher_id
    UNION ALL
    SELECT 'subscription_history_multiple_owners', count(*) FROM (
        SELECT stripe_subscription_id FROM public.subscription_history WHERE stripe_subscription_id IS NOT NULL
        GROUP BY stripe_subscription_id HAVING count(DISTINCT teacher_id) > 1
    ) AS duplicates
    UNION ALL
    SELECT 'invoices_missing_owner', count(*) FROM public.invoices i
    LEFT JOIN public.teachers t ON t.teacher_id = i.teacher_id WHERE t.teacher_id IS NULL
    UNION ALL
    SELECT 'ledger_missing_owner', count(*) FROM ledger l
    LEFT JOIN public.teachers t ON t.teacher_id = l.teacher_id WHERE t.teacher_id IS NULL
    UNION ALL
    SELECT 'negative_wallet_balance', count(*) FROM public.teachers WHERE credit_balance < 0 OR credits_purchased < 0
    UNION ALL
    SELECT 'ledger_invalid_amount_or_balance', count(*) FROM ledger
    WHERE balance_after < 0 OR (type = 'generation_charge' AND amount >= 0)
       OR (type IN ('pack_purchase', 'manual_grant', 'share_reward', 'refund') AND amount <= 0)
    UNION ALL
    SELECT 'duplicate_stripe_payment_intents', count(*) FROM (
        SELECT reference_id FROM ledger WHERE type = 'pack_purchase' AND reference_type = 'stripe_payment_intent'
        AND reference_id IS NOT NULL GROUP BY reference_id HAVING count(*) > 1
    ) AS duplicates
    UNION ALL
    SELECT 'assignment_debit_owner_mismatch', count(*) FROM ledger l
    JOIN public.assignments a ON a.assignment_id::text = l.reference_id
    WHERE l.type = 'generation_charge' AND l.reference_type = 'assignment'
      AND a.teacher_id IS DISTINCT FROM l.teacher_id
    UNION ALL
    SELECT 'duplicate_assignment_debits', count(*) FROM (
        SELECT reference_id FROM ledger WHERE type = 'generation_charge' AND reference_type = 'assignment'
        AND reference_id <> '' GROUP BY reference_id HAVING count(*) > 1
    ) AS duplicates
    UNION ALL
    SELECT 'duplicate_refunds', count(*) FROM (
        SELECT reference_id FROM ledger WHERE type = 'refund' AND reference_id IS NOT NULL
        GROUP BY reference_id HAVING count(*) > 1
    ) AS duplicates
    UNION ALL
    SELECT 'refund_unmatched_or_wrong_owner_or_amount', count(*) FROM ledger r
    LEFT JOIN ledger c ON c.transaction_id::text = r.reference_id
    WHERE r.type = 'refund' AND (c.transaction_id IS NULL OR c.type <> 'generation_charge'
          OR c.teacher_id IS DISTINCT FROM r.teacher_id OR c.amount >= 0 OR r.amount::bigint + c.amount <> 0)
)
SELECT check_name, finding_count FROM findings ORDER BY check_name;
ROLLBACK;
