import { useCallback, useEffect, useMemo, useState } from 'react';
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { useLocalSearchParams, useRouter } from 'expo-router';

import { AdaptiveHeader, ResponsiveContainer, ResponsiveScaffold } from '@/components/layout';
import { useFinanceReportsApi } from '@/lib/features/accounts/financeReportsApi';
import type { FinanceBalanceSheet, FinanceCashFlow, FinanceIncomeStatement } from '@/lib/features/accounts/financeReportsApi';
import { useTheme } from '@/lib/theme';

const dateString = (date: Date) => {
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, '0');
  const day = String(date.getDate()).padStart(2, '0');
  return year + '-' + month + '-' + day;
};
const currencyExponent: Record<string, number> = { IDR: 0, USD: 2, EUR: 2, GBP: 2, JPY: 0, SGD: 2, AUD: 2, CAD: 2, CHF: 2, CNY: 2, INR: 2, KRW: 0, THB: 2, MYR: 2, PHP: 2, VND: 0, AED: 2, SAR: 2, NZD: 2, HKD: 2, KWD: 3, BHD: 3, OMR: 3 };
const money = (amount: number, currency = 'IDR') => new Intl.NumberFormat('id-ID', { style: 'currency', currency, maximumFractionDigits: currencyExponent[currency] ?? 2 }).format(amount / (10 ** (currencyExponent[currency] ?? 2)));

export default function FinanceReportsScreen() {
  const params = useLocalSearchParams<{ accountId: string }>();
  const accountId = Array.isArray(params.accountId) ? params.accountId[0] : params.accountId;
  const router = useRouter();
  const { theme } = useTheme();
  const styles = useMemo(() => createStyles(theme), [theme]);
  const today = dateString(new Date());
  const monthStart = dateString(new Date(new Date().getFullYear(), new Date().getMonth(), 1));
  const { getIncomeStatement, getBalanceSheet, getCashFlow } = useFinanceReportsApi(accountId ?? '');
  const [income, setIncome] = useState<FinanceIncomeStatement | null>(null);
  const [balance, setBalance] = useState<FinanceBalanceSheet | null>(null);
  const [cashFlow, setCashFlow] = useState<FinanceCashFlow | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    if (!accountId) return;
    setLoading(true);
    setError(null);
    try {
      const [incomeResult, balanceResult, cashResult] = await Promise.all([
        getIncomeStatement(monthStart, today),
        getBalanceSheet(today),
        getCashFlow(monthStart, today),
      ]);
      setIncome(incomeResult);
      setBalance(balanceResult);
      setCashFlow(cashResult);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Unable to load financial reports.');
    } finally {
      setLoading(false);
    }
  }, [accountId, getIncomeStatement, getBalanceSheet, getCashFlow, monthStart, today]);

  useEffect(() => { void refresh(); }, [refresh]);

  return (
    <ResponsiveScaffold>
      <ResponsiveContainer maxWidth={1000}>
        <ScrollView contentContainerStyle={styles.content}>
          <AdaptiveHeader title="Financial reports" subtitle={'Period: ' + monthStart + ' to ' + today} />
          <Pressable onPress={() => router.back()} style={styles.back}><Text style={styles.action}>Back to ledger</Text></Pressable>
          {error ? <View style={styles.error}><Text style={styles.errorText}>{error}</Text><Pressable onPress={() => void refresh()}><Text style={styles.action}>Retry</Text></Pressable></View> : null}
          {loading ? <View style={styles.empty}><ActivityIndicator color={theme.colors.primary} /><Text style={styles.muted}>Calculating reports…</Text></View> : (
            <>
              <View style={styles.section}>
                <Text style={styles.heading}>Profit and loss</Text>
                <Metric label="Income" value={money(income?.income_minor ?? 0, income?.currency)} />
                <Metric label="Expenses" value={money(income?.expense_minor ?? 0, income?.currency)} />
                <Metric label="Net profit" value={money(income?.net_profit_minor ?? 0, income?.currency)} strong />
                {income?.lines.map((line) => <View key={line.code} style={styles.line}><Text style={styles.muted}>{line.name} · {line.account_type}</Text><Text style={styles.value}>{money(line.balance_minor, income?.currency)}</Text></View>)}
              </View>
              <View style={styles.section}>
                <View style={styles.headerRow}><Text style={styles.heading}>Balance sheet</Text><Text style={balance?.is_balanced ? styles.good : styles.bad}>{balance?.is_balanced ? 'Balanced' : 'Review'}</Text></View>
                <Text style={styles.subheading}>Assets</Text>
                {balance?.assets.map((line) => <Metric key={line.code} label={line.name} value={money(line.balance_minor, balance?.currency)} />)}
                <Metric label="Total assets" value={money(balance?.total_assets_minor ?? 0, balance?.currency)} strong />
                <Text style={styles.subheading}>Liabilities</Text>
                {balance?.liabilities.map((line) => <Metric key={line.code} label={line.name} value={money(line.balance_minor, balance?.currency)} />)}
                <Metric label="Total liabilities" value={money(balance?.total_liabilities_minor ?? 0, balance?.currency)} strong />
                <Text style={styles.subheading}>Equity</Text>
                {balance?.equity.map((line) => <Metric key={line.code} label={line.name} value={money(line.balance_minor, balance?.currency)} />)}
                <Metric label="Retained earnings" value={money(balance?.retained_earnings_minor ?? 0, balance?.currency)} />
                <Metric label="Total equity" value={money(balance?.total_equity_minor ?? 0, balance?.currency)} strong />
              </View>
              <View style={styles.section}>
                <Text style={styles.heading}>Cash flow</Text>
                <Metric label="Cash inflow" value={money(cashFlow?.cash_inflow_minor ?? 0, cashFlow?.currency)} />
                <Metric label="Cash outflow" value={money(cashFlow?.cash_outflow_minor ?? 0, cashFlow?.currency)} />
                <Metric label="Net cash flow" value={money(cashFlow?.net_cash_flow_minor ?? 0, cashFlow?.currency)} strong />
                <Text style={styles.muted}>{cashFlow?.scope}</Text>
              </View>
            </>
          )}
        </ScrollView>
      </ResponsiveContainer>
    </ResponsiveScaffold>
  );
}

function Metric({ label, value, strong = false }: { label: string; value: string; strong?: boolean }) {
  const { theme } = useTheme();
  return <View style={{ flexDirection: 'row', justifyContent: 'space-between', gap: 12, paddingVertical: 7, borderBottomWidth: 1, borderBottomColor: theme.colors.border }}>
    <Text style={{ color: theme.colors.textSecondary, fontSize: 13, fontWeight: strong ? '800' : '500', flex: 1 }}>{label}</Text>
    <Text style={{ color: theme.colors.text, fontSize: 13, fontWeight: strong ? '900' : '700' }}>{value}</Text>
  </View>;
}

function createStyles(theme: ReturnType<typeof useTheme>['theme']) {
  return StyleSheet.create({
    content: { paddingTop: 20, paddingBottom: 40, gap: 16 },
    back: { alignSelf: 'flex-start', paddingVertical: 8 },
    action: { color: theme.colors.primary, fontWeight: '800' },
    section: { padding: 16, gap: 10, borderWidth: 1, borderColor: theme.colors.border, borderRadius: 16, backgroundColor: theme.colors.surface },
    heading: { color: theme.colors.text, fontSize: 18, fontWeight: '900' },
    subheading: { color: theme.colors.text, fontSize: 14, fontWeight: '800', paddingTop: 8 },
    muted: { color: theme.colors.muted, fontSize: 12, lineHeight: 18 },
    value: { color: theme.colors.text, fontSize: 13, fontWeight: '800' },
    line: { flexDirection: 'row', justifyContent: 'space-between', gap: 10, paddingVertical: 6 },
    headerRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
    good: { color: theme.colors.success, fontSize: 11, fontWeight: '900' },
    bad: { color: theme.colors.danger, fontSize: 11, fontWeight: '900' },
    empty: { minHeight: 140, alignItems: 'center', justifyContent: 'center', gap: 8 },
    error: { padding: 14, borderWidth: 1, borderColor: theme.colors.danger, borderRadius: 12, gap: 8 },
    errorText: { color: theme.colors.danger, fontSize: 13 },
  });
}
