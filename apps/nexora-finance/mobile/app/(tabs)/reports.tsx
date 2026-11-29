import { useCallback, useEffect, useMemo, useState } from 'react';
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';

import { AdaptiveHeader, ResponsiveContainer, ResponsiveScaffold } from '@/components/layout';
import { useFinanceAccountsApi, type FinanceAccount } from '@/lib/features/accounts/accountApi';
import { useFinanceLedgerReportsApi, type FinanceLedgerReports } from '@/lib/features/accounts/ledgerReportsApi';
import { useTheme } from '@/lib/theme';

const dateString = (date: Date) => {
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, '0');
  const day = String(date.getDate()).padStart(2, '0');
  return year + '-' + month + '-' + day;
};

const formatIdr = (value: number) => new Intl.NumberFormat('id-ID', {
  style: 'currency',
  currency: 'IDR',
  maximumFractionDigits: 0,
}).format(value);

export default function ReportsScreen() {
  const { theme } = useTheme();
  const styles = createStyles(theme);
  const { listAccounts } = useFinanceAccountsApi();
  const [accounts, setAccounts] = useState<FinanceAccount[]>([]);
  const [accountId, setAccountId] = useState('');
  const [report, setReport] = useState<FinanceLedgerReports | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const now = useMemo(() => new Date(), []);
  const startDate = useMemo(() => dateString(new Date(now.getFullYear(), now.getMonth(), 1)), [now]);
  const endDate = useMemo(() => dateString(now), [now]);
  const { getReports } = useFinanceLedgerReportsApi(accountId);

  const refresh = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const available = await listAccounts();
      setAccounts(available);
      const selectedId = accountId && available.some((item) => item.id === accountId)
        ? accountId
        : available[0]?.id ?? '';
      setAccountId(selectedId);
      if (selectedId) {
        const response = await useFinanceLedgerReportsApi(selectedId).getReports(startDate, endDate);
        setReport(response);
      } else {
        setReport(null);
      }
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Unable to load financial reports.');
    } finally {
      setLoading(false);
    }
  }, [accountId, endDate, listAccounts, startDate]);

  useEffect(() => { void refresh(); }, [refresh]);

  const selectAccount = async (selectedId: string) => {
    setAccountId(selectedId);
    setLoading(true);
    setError(null);
    try {
      const response = await useFinanceLedgerReportsApi(selectedId).getReports(startDate, endDate);
      setReport(response);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Unable to load this account report.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <ResponsiveScaffold>
      <ResponsiveContainer maxWidth={1000}>
        <ScrollView contentContainerStyle={styles.content}>
          <AdaptiveHeader title="Financial reports" subtitle="Ledger-based reports · current month" />
          <View style={styles.card}>
            <Text style={styles.sectionTitle}>Finance account</Text>
            {accounts.length === 0 && !loading ? (
              <Text style={styles.muted}>Create a finance account and post transactions to generate reports.</Text>
            ) : (
              <View style={styles.accountList}>
                {accounts.map((item) => (
                  <Pressable
                    key={item.id}
                    onPress={() => void selectAccount(item.id)}
                    style={[styles.accountChip, item.id === accountId && styles.accountChipSelected]}
                  >
                    <Text style={[styles.accountName, item.id === accountId && styles.accountNameSelected]}>{item.name}</Text>
                  </Pressable>
                ))}
              </View>
            )}
            <Text style={styles.muted}>{startDate} — {endDate}</Text>
          </View>

          {error ? <View style={styles.error}><Text style={styles.errorText}>{error}</Text><Pressable onPress={() => void refresh()}><Text style={styles.link}>Retry</Text></Pressable></View> : null}
          {loading ? <View style={styles.loading}><ActivityIndicator color={theme.colors.primary} /><Text style={styles.muted}>Calculating ledger reports…</Text></View> : null}

          {report ? (
            <>
              <View style={styles.card}>
                <Text style={styles.sectionTitle}>Profit &amp; Loss</Text>
                <View style={styles.metrics}>
                  <View style={styles.metric}><Text style={styles.muted}>Income</Text><Text style={styles.metricValue}>{formatIdr(report.profit_loss.total_income_minor)}</Text></View>
                  <View style={styles.metric}><Text style={styles.muted}>Expenses</Text><Text style={styles.metricValue}>{formatIdr(report.profit_loss.total_expense_minor)}</Text></View>
                  <View style={styles.metric}><Text style={styles.muted}>Net profit</Text><Text style={styles.metricValue}>{formatIdr(report.profit_loss.net_profit_minor)}</Text></View>
                </View>
                <View style={styles.columns}>
                  <View style={styles.column}>
                    <Text style={styles.subTitle}>Income accounts</Text>
                    {report.profit_loss.income_lines.length ? report.profit_loss.income_lines.map((line) => (
                      <View key={line.ledger_account_id} style={styles.line}><Text style={styles.lineName}>{line.name}</Text><Text style={styles.lineAmount}>{formatIdr(line.amount_minor)}</Text></View>
                    )) : <Text style={styles.muted}>No income for this period.</Text>}
                  </View>
                  <View style={styles.column}>
                    <Text style={styles.subTitle}>Expense accounts</Text>
                    {report.profit_loss.expense_lines.length ? report.profit_loss.expense_lines.map((line) => (
                      <View key={line.ledger_account_id} style={styles.line}><Text style={styles.lineName}>{line.name}</Text><Text style={styles.lineAmount}>{formatIdr(line.amount_minor)}</Text></View>
                    )) : <Text style={styles.muted}>No expenses for this period.</Text>}
                  </View>
                </View>
              </View>

              <View style={styles.card}>
                <View style={styles.reportHeader}>
                  <Text style={styles.sectionTitle}>Trial balance</Text>
                  <Text style={[styles.status, report.trial_balance.is_balanced ? styles.statusGood : styles.statusBad]}>
                    {report.trial_balance.is_balanced ? 'Balanced' : 'Unbalanced'}
                  </Text>
                </View>
                {report.trial_balance.lines.map((line) => (
                  <View key={line.ledger_account_id} style={styles.trialLine}>
                    <View style={styles.trialNameBlock}>
                      <Text style={styles.lineName}>{line.name}</Text>
                      <Text style={styles.muted}>{line.account_type}</Text>
                    </View>
                    <View style={styles.trialValues}>
                      <Text style={styles.trialValue}>Dr {formatIdr(line.debit_minor)}</Text>
                      <Text style={styles.trialValue}>Cr {formatIdr(line.credit_minor)}</Text>
                    </View>
                  </View>
                ))}
                <View style={styles.totals}>
                  <Text style={styles.subTitle}>Total debit</Text>
                  <Text style={styles.metricValue}>{formatIdr(report.trial_balance.total_debit_minor)}</Text>
                </View>
                <View style={styles.totals}>
                  <Text style={styles.subTitle}>Total credit</Text>
                  <Text style={styles.metricValue}>{formatIdr(report.trial_balance.total_credit_minor)}</Text>
                </View>
              </View>
            </>
          ) : null}
        </ScrollView>
      </ResponsiveContainer>
    </ResponsiveScaffold>
  );
}

function createStyles(theme: ReturnType<typeof useTheme>['theme']) {
  return StyleSheet.create({
    content: { padding: 20, paddingBottom: 40, gap: 16 },
    card: { padding: 18, borderRadius: 16, borderWidth: 1, borderColor: theme.colors.border, backgroundColor: theme.colors.surface, gap: 14 },
    sectionTitle: { color: theme.colors.text, fontSize: 18, fontWeight: '800' },
    subTitle: { color: theme.colors.text, fontSize: 13, fontWeight: '800' },
    muted: { color: theme.colors.muted, fontSize: 12 },
    accountList: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
    accountChip: { paddingHorizontal: 12, paddingVertical: 9, borderRadius: 12, borderWidth: 1, borderColor: theme.colors.border },
    accountChipSelected: { backgroundColor: theme.colors.primary, borderColor: theme.colors.primary },
    accountName: { color: theme.colors.text, fontSize: 12, fontWeight: '700' },
    accountNameSelected: { color: theme.colors.surface },
    metrics: { flexDirection: 'row', flexWrap: 'wrap', gap: 10 },
    metric: { flex: 1, minWidth: 140, gap: 5 },
    metricValue: { color: theme.colors.text, fontSize: 16, fontWeight: '900' },
    columns: { flexDirection: 'row', flexWrap: 'wrap', gap: 18 },
    column: { flex: 1, minWidth: 250, gap: 8 },
    line: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 8, paddingVertical: 8, borderBottomWidth: 1, borderBottomColor: theme.colors.border },
    lineName: { color: theme.colors.text, fontSize: 13, fontWeight: '700', flex: 1 },
    lineAmount: { color: theme.colors.text, fontSize: 12, fontWeight: '700' },
    reportHeader: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
    status: { fontSize: 11, fontWeight: '900' },
    statusGood: { color: theme.colors.success },
    statusBad: { color: theme.colors.danger },
    trialLine: { flexDirection: 'row', justifyContent: 'space-between', gap: 10, paddingVertical: 9, borderBottomWidth: 1, borderBottomColor: theme.colors.border },
    trialNameBlock: { flex: 1, gap: 3 },
    trialValues: { alignItems: 'flex-end', gap: 4 },
    trialValue: { color: theme.colors.text, fontSize: 11, fontWeight: '700' },
    totals: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
    loading: { padding: 30, alignItems: 'center', gap: 8 },
    error: { padding: 14, borderRadius: 12, borderWidth: 1, borderColor: theme.colors.danger, gap: 8 },
    errorText: { color: theme.colors.danger, fontSize: 12 },
    link: { color: theme.colors.primary, fontWeight: '800' },
  });
}
