import type { FinanceCurrency } from './accountApi';

export const CURRENCY_EXPONENTS: Record<FinanceCurrency, number> = {
  IDR: 0, USD: 2, EUR: 2, GBP: 2, JPY: 0, SGD: 2, AUD: 2, CAD: 2,
  CHF: 2, CNY: 2, INR: 2, KRW: 0, THB: 2, MYR: 2, PHP: 2, VND: 0,
  AED: 2, SAR: 2, NZD: 2, HKD: 2, KWD: 3, BHD: 3, OMR: 3,
};

export function formatMinorAmount(amountMinor: number, currency: FinanceCurrency): string {
  const exponent = CURRENCY_EXPONENTS[currency];
  return new Intl.NumberFormat('id-ID', {
    style: 'currency', currency, minimumFractionDigits: exponent, maximumFractionDigits: exponent,
  }).format(amountMinor / (10 ** exponent));
}

export function parseMajorAmount(value: string, currency: FinanceCurrency): number | null {
  const normalized = value.trim().replace(',', '.');
  const exponent = CURRENCY_EXPONENTS[currency];
  if (!normalized || !/^[0-9]+(?:\.[0-9]+)?$/.test(normalized)) return null;
  const [whole, fraction = ''] = normalized.split('.');
  if (fraction.length > exponent) return null;
  const minorText = whole + fraction.padEnd(exponent, '0');
  const amount = Number(minorText);
  return Number.isSafeInteger(amount) && amount > 0 ? amount : null;
}
