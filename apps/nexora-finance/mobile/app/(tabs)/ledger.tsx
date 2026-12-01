import { useCallback, useEffect, useState } from 'react';
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { useLocalSearchParams, useRouter } from 'expo-router';

import { AdaptiveHeader, ResponsiveContainer, ResponsiveScaffold } from '@/components/layout';
import { useFinanceLedgerApi, type FinanceJournalEntry, type FinanceLedgerAccount, type FinanceTrialBalance } from '@/lib/features/accounts/financeLedgerApi';
import { useFinanceAccountsApi, type FinanceCurrency } from '@/lib/features/accounts/accountApi';
import { formatMinorAmount } from '@/lib/features/accounts/currency';
import { useTheme } from '@/lib/theme';



export default function AccountLedgerScreen() {
  const params = useLocalSearchParams<{ accountId: string }>();
  const accountId = Array.isArray(params.accountId) ? params.accountId[0] : params.accountId;
  const router = useRouter();
  const { theme } = useTheme();
  const styles = createStyles(theme);
  const { listLedgerAccounts, listJournals, getTrialBalance } = useFinanceLedgerApi(accountId ?? '');
  const { listAccounts } = useFinanceAccountsApi();
  const [currency, setCurrency] = useState<FinanceCurrency>('IDR');
  const [accounts, setAccounts] = useState<FinanceLedgerAccount[]>([]);
  const [journals, setJournals] = useState<FinanceJournalEntry[]>([]);
  const [trialBalance, setTrialBalance] = useState<FinanceTrialBalance | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    if (!accountId) return;
    setLoading(true);
    setError(null);
    try {
      const [ledgerAccounts, entries, balance, financeAccounts] = await Promise.all([listLedgerAccounts(), listJournals(), getTrialBalance(), listAccounts()]);
      const financeAccount = financeAccounts.find((item) => item.id === accountId);
      if (financeAccount) setCurrency(financeAccount.currency);
      setAccounts(ledgerAccounts);
      setJournals(entries);
      setTrialBalance(balance);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Unable to load ledger.');
    } finally {
      setLoading(false);
    }
  }, [accountId, listJournals, listLedgerAccounts, getTrialBalance, listAccounts]);

  useEffect(() => { void refresh(); }, [refresh]);

  return (
    <ResponsiveScaffold>
      <ResponsiveContainer maxWidth={1000}>
        <ScrollView contentContainerStyle={styles.content}>
          <AdaptiveHeader title="General ledger" subtitle="Chart of accounts and posted double-entry journals." />
          <View style={styles.journalHeader}><Pressable onPress={() => router.back()} style={styles.back}><Text style={styles.backText}>Back to account</Text></Pressable><Pressable onPress={() => router.push({ pathname: '/(tabs)/reports', params: { accountId: accountId ?? '' } })} style={styles.back}><Text style={styles.backText}>Financial reports</Text></Pressable><Pressable onPress={() => router.push({ pathname: '/(tabs)/reconciliation', params: { accountId: accountId ?? '' } })} style={styles.back}><Text style={styles.backText}>Reconcile bank</Text></Pressable></View>
          {error ? <View style={styles.error}><Text style={styles.errorText}>{error}</Text><Pressable onPress={() => void refresh()}><Text style={styles.action}>Retry</Text></Pressable></View> : null}
          {loading ? <View style={styles.empty}><ActivityIndicator color={theme.colors.primary} /><Text style={styles.muted}>Loading ledger…</Text></View> : (
            <>
              <View style={styles.section}>
                <View style={styles.journalHeader}><Text style={styles.heading}>Trial balance</Text><Text style={trialBalance?.is_balanced ? styles.posted : styles.errorText}>{trialBalance?.is_balanced ? 'Balanced' : 'Needs review'}</Text></View>
                <View style={styles.total}><Text style={styles.muted}>Total debit</Text><Text style={styles.totalValue}>{formatMinorAmount(trialBalance?.debit_total_minor ?? 0, currency)}</Text></View>
                <View style={styles.total}><Text style={styles.muted}>Total credit</Text><Text style={styles.totalValue}>{formatMinorAmount(trialBalance?.credit_total_minor ?? 0, currency)}</Text></View>
              </View>
              <View style={styles.section}>
                <Text style={styles.heading}>Chart of accounts</Text>
                {accounts.length === 0 ? <Text style={styles.muted}>No ledger accounts have been generated yet. Add a posted transaction to initialize the account ledger.</Text> : accounts.map((item) => (
                  <View key={item.id} style={styles.accountRow}>
                    <View style={styles.copy}><Text style={styles.accountName}>{item.name}</Text><Text style={styles.muted}>{item.code} · {item.account_type}</Text><Text style={styles.balance}>{formatMinorAmount(item.net_balance_minor, currency)}</Text><Text style={styles.muted}>Dr {formatMinorAmount(item.debit_total_minor, currency)} · Cr {formatMinorAmount(item.credit_total_minor, currency)}</Text></View>
                    <Text style={styles.system}>{item.is_system ? 'System' : 'Custom'}</Text>
                  </View>
                ))}
              </View>
              <View style={styles.section}>
                <Text style={styles.heading}>Journal entries</Text>
                {journals.length === 0 ? <Text style={styles.muted}>No posted journals yet.</Text> : journals.map((entry) => (
                  <View key={entry.id} style={styles.journal}>
                    <View style={styles.journalHeader}>
                      <View style={styles.copy}><Text style={styles.accountName}>{entry.description || 'Journal entry'}</Text><Text style={styles.muted}>{entry.posted_at ? new Date(entry.posted_at).toLocaleString() : 'Not posted'}</Text></View>
                      <Text style={styles.posted}>{entry.status}</Text>
                    </View>
                    {entry.lines.map((line) => (
                      <View key={line.id} style={styles.line}>
                        <View style={styles.copy}><Text style={styles.lineName}>{line.ledger_account_name}</Text><Text style={styles.muted}>{line.ledger_account_code}</Text></View>
                        <View style={styles.amounts}>
                          {line.debit_minor > 0 ? <Text style={styles.debit}>Dr {formatMinorAmount(line.debit_minor, currency)}</Text> : null}
                          {line.credit_minor > 0 ? <Text style={styles.credit}>Cr {formatMinorAmount(line.credit_minor, currency)}</Text> : null}
                        </View>
                      </View>
                    ))}
                    <View style={styles.total}><Text style={styles.muted}>Balanced totals</Text><Text style={styles.totalValue}>{formatMinorAmount(entry.debit_total_minor, currency)} = {formatMinorAmount(entry.credit_total_minor, currency)}</Text></View>
                  </View>
                ))}
              </View>
            </>
          )}
        </ScrollView>
      </ResponsiveContainer>
    </ResponsiveScaffold>
  );
}

function createStyles(theme: ReturnType<typeof useTheme>['theme']) {
  return StyleSheet.create({
    content: { paddingTop: 20, paddingBottom: 40, gap: 16 },
    back: { alignSelf: 'flex-start', paddingVertical: 8 },
    backText: { color: theme.colors.primary, fontWeight: '800' },
    section: { padding: 16, gap: 12, borderWidth: 1, borderColor: theme.colors.border, borderRadius: 16, backgroundColor: theme.colors.surface },
    heading: { color: theme.colors.text, fontSize: 18, fontWeight: '900' },
    copy: { flex: 1, gap: 3 },
    accountRow: { minHeight: 56, flexDirection: 'row', alignItems: 'center', gap: 12, borderBottomWidth: 1, borderBottomColor: theme.colors.border },
    accountName: { color: theme.colors.text, fontSize: 14, fontWeight: '800' },
    balance: { color: theme.colors.text, fontSize: 13, fontWeight: '900' },
    muted: { color: theme.colors.muted, fontSize: 12, lineHeight: 18 },
    system: { color: theme.colors.textSecondary, fontSize: 11, fontWeight: '700' },
    journal: { padding: 12, gap: 10, borderWidth: 1, borderColor: theme.colors.border, borderRadius: 12 },
    journalHeader: { flexDirection: 'row', alignItems: 'center', gap: 8 },
    posted: { color: theme.colors.success, fontSize: 11, fontWeight: '900', textTransform: 'uppercase' },
    line: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingVertical: 7, borderTopWidth: 1, borderTopColor: theme.colors.border },
    lineName: { color: theme.colors.text, fontSize: 13, fontWeight: '700' },
    amounts: { alignItems: 'flex-end', gap: 3 },
    debit: { color: theme.colors.text, fontSize: 12, fontWeight: '800' },
    credit: { color: theme.colors.primary, fontSize: 12, fontWeight: '800' },
    total: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingTop: 8, borderTopWidth: 1, borderTopColor: theme.colors.border },
    totalValue: { color: theme.colors.text, fontSize: 12, fontWeight: '900' },
    empty: { minHeight: 140, alignItems: 'center', justifyContent: 'center', gap: 8 },
    error: { padding: 14, borderWidth: 1, borderColor: theme.colors.danger, borderRadius: 12, gap: 8 },
    errorText: { color: theme.colors.danger, fontSize: 13 },
    action: { color: theme.colors.primary, fontWeight: '800' },
  });
}
