'use client';

import { useEffect, useState } from 'react';
import { ArrowUpRight } from 'lucide-react';
import { apiFetch } from '@/lib/api';
import { useReportShareConfig } from '@/lib/useReportShareConfig';
import { useAuth } from '@/components/AuthContext';
import BrowserTaskUsage from '@/components/BrowserTaskUsage';
import styles from '@/components/AccountPages.module.css';

const currency = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD' });
const quantity = new Intl.NumberFormat('en-US');

export default function BillingPage() {
  const { teacher } = useAuth();
  const { browserAssistantEnabled } = useReportShareConfig();
  const [data, setData] = useState(null);
  const [attempt, setAttempt] = useState(0);
  const [loadError, setLoadError] = useState(false);
  const [checkout, setCheckout] = useState('');
  const [actionError, setActionError] = useState('');

  useEffect(() => {
    let active = true;
    setLoadError(false);
    Promise.all([
      apiFetch('/api/v1/billing/me'), apiFetch('/api/v1/billing/credit-packs'), apiFetch('/api/v1/billing/usage'),
    ]).then(([billing, catalog, usage]) => {
      if (active) setData({ billing, packs: catalog.packs, usage: usage.usage });
    }).catch(() => { if (active) setLoadError(true); });
    return () => { active = false; };
  }, [attempt]);

  async function openCheckout(path, body) {
    if (checkout) return;
    setCheckout(body?.pack_id || path);
    setActionError('');
    try {
      const response = await apiFetch('/api/v1/billing/' + path, { method: 'POST', body: body ? JSON.stringify(body) : undefined });
      const url = response.checkout_url || response.portal_url;
      if (!url) throw new Error('Missing billing URL');
      window.location.assign(url);
    } catch {
      setActionError(body?.pack_id ? 'This pack could not be opened at the displayed price. Please try again later.' : 'Could not open billing. Please try again.');
      setCheckout('');
    }
  }

  const billing = data?.billing;
  const monthly = billing?.credits_per_month;
  const remaining = billing?.credit_balance;
  const manageSubscription = billing?.tier !== 'free' && billing?.has_billing_account;
  const packPurchasesAvailable = data?.packs.some(pack => pack.checkout_available);
  return (
    <div className={styles.workspace}>
      <header className={styles.header}>
        <div className={styles.heading}><img src="/icons/calculator.png" alt="" /><div>
          <h1 className={styles.title}>Billing &amp; Credits</h1><p className={styles.lead}>Check your monthly allowance or add a one-time credit pack.</p>
        </div></div>
        {billing && <div className={styles.actions}>
          {billing.upgrade_tier && !manageSubscription && <button className={'action-primary ' + styles.button}
            disabled={!!checkout || !billing.upgrade_checkout_available}
            onClick={() => openCheckout('checkout/subscription', { tier: billing.upgrade_tier })}>
            Upgrade plan <ArrowUpRight size={16} aria-hidden="true" />
          </button>}
          {manageSubscription && <button className={'action-secondary ' + styles.button}
            disabled={!!checkout} onClick={() => openCheckout('portal')}>Manage subscription</button>}
        </div>}
      </header>
      <div id="browser-tasks">{teacher?.teacher_id && browserAssistantEnabled && <BrowserTaskUsage key={teacher.teacher_id} />}</div>
      {actionError && <p className={styles.error} role="alert">{actionError}</p>}
      {loadError ? <div role="alert">Could not load billing. <button className={styles.rowButton} onClick={() => setAttempt(n => n + 1)}>Try again</button></div> :
        !data ? <p role="status">Loading billing…</p> : <>
          <section className={styles.plan} aria-label="Plan and credit balance">
            <div className={styles.planBlock}>
              <p className={styles.planLabel}>Current plan</p>
              <p className={styles.planValue} style={{ textTransform: 'capitalize' }}>{billing.tier || 'Free'}</p>
            </div>
            <div className={styles.planBlock}>
              <p className={styles.planLabel}>Monthly credits remaining</p>
              <p className={styles.planValue}>{monthly < 0 ? 'Unlimited' : monthly === 0 && remaining > 0 ? quantity.format(remaining) : quantity.format(remaining) + ' of ' + quantity.format(monthly)}</p>
              {monthly > 0 && <div className={styles.meter} aria-hidden="true">
                <span style={{ width: Math.max(0, Math.min(100, 100 * remaining / monthly)) + '%' }} />
              </div>}
              {monthly === 0 && <p className={styles.hint}>This plan includes no monthly credit allowance.</p>}
              <p className={styles.hint}>Purchased and earned credits remaining: <strong>{quantity.format(billing.credits_purchased)}</strong></p>
            </div>
          </section>
          <section className={styles.section}>
            <div className={styles.sectionHeading}><h2>Buy more credits</h2></div>
            <p className={styles.hint}>Purchased credits carry over between billing cycles.</p>
            <div className={styles.packs}>
              {data.packs.map(pack => <article className={styles.pack} key={pack.id}>
                <h3>{quantity.format(pack.credits)} <small>credits</small></h3>
                <p className={styles.price}>{currency.format(pack.price_cents / 100)}</p>
                {pack.savings && <p className={styles.hint}>Save {pack.savings}</p>}
                <button className={'action-secondary ' + styles.button} disabled={!!checkout || !pack.checkout_available}
                  onClick={() => openCheckout('checkout/credits', { pack_id: pack.id })}>
                  {checkout === pack.id ? 'Opening checkout…' : 'Buy ' + quantity.format(pack.credits) + ' credits'}
                </button>
              </article>)}
            </div>
            {!packPurchasesAvailable && <p className={styles.hint + ' mt-3'}>Credit purchases are currently unavailable.</p>}
          </section>
          {data.usage.length > 0 && <section className={styles.section}>
            <div className={styles.sectionHeading}><h2>This month’s usage</h2></div>
            <ul className={styles.panel}>
              {data.usage.map(row => <li className={styles.usageRow} key={row.reference_type || 'other'}>
                <span className="capitalize">{(row.reference_type || 'Other').replaceAll('_', ' ')}</span>
                <strong>{quantity.format(row.credits_used)} credits · {row.count} {Number(row.count) === 1 ? 'item' : 'items'}</strong>
              </li>)}
            </ul>
          </section>}
        </>}
    </div>
  );
}
