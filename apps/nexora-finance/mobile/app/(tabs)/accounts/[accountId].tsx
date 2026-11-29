import { useCallback, useEffect, useMemo, useState } from 'react';
import { ActivityIndicator, Alert, Modal, Pressable, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';
import { useLocalSearchParams } from 'expo-router';
import { AdaptiveHeader, ResponsiveContainer, ResponsiveScaffold } from '@/components/layout';
import { useFinanceAccountsApi, type FinanceAccount } from '@/lib/features/accounts/accountApi';
import { useAccountTransactionsApi, type AccountTransaction, type AccountTransactionDirection } from '@/lib/features/accounts/accountTransactionsApi';
import { useAccountReversalsApi } from '@/lib/features/accounts/accountReversalsApi';
import { useFinanceAccountLedgerApi, type FinanceAccountLedger } from '@/lib/features/accounts/accountLedgerApi';
import { useTheme } from '@/lib/theme';

export default function AccountDetailScreen() {
  const params = useLocalSearchParams<{ accountId: string }>();
  const accountId = Array.isArray(params.accountId) ? params.accountId[0] : params.accountId;
  const { theme } = useTheme();
  const styles = createStyles(theme);
  const { listAccounts } = useFinanceAccountsApi();
  const { listTransactions, createTransaction } = useAccountTransactionsApi(accountId ?? '');
  const { reverseTransaction } = useAccountReversalsApi(accountId ?? '');
  const { getLedger } = useFinanceAccountLedgerApi(accountId ?? '');
  const [account, setAccount] = useState<FinanceAccount | null>(null);
  const [transactions, setTransactions] = useState<AccountTransaction[]>([]);
  const [ledger, setLedger] = useState<FinanceAccountLedger | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [reversingId, setReversingId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [modalOpen, setModalOpen] = useState(false);
  const [direction, setDirection] = useState<AccountTransactionDirection>('expense');
  const [amount, setAmount] = useState('');
  const [category, setCategory] = useState('');
  const [description, setDescription] = useState('');

  const refresh = useCallback(async () => {
    if (!accountId) return;
    setLoading(true); setError(null);
    try {
      const [accounts, records, ledgerData] = await Promise.all([listAccounts(), listTransactions(), getLedger()]);
      setAccount(accounts.find((item) => item.id === accountId) ?? null);
      setTransactions(records);
      setLedger(ledgerData);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Unable to load account activity.');
    } finally { setLoading(false); }
  }, [accountId, getLedger, listAccounts, listTransactions]);
  useEffect(() => { void refresh(); }, [refresh]);

  const balance = useMemo(() => transactions.reduce((total, item) => {
    if (item.status !== 'posted') return total;
    return total + (item.direction === 'income' ? item.amount_minor : -item.amount_minor);
  }, 0), [transactions]);

  const confirmReversal = (item: AccountTransaction) => {
    Alert.alert('Reverse transaction?', 'A new opposite entry will be created. The original record will remain unchanged.', [
      { text: 'Cancel', style: 'cancel' },
      { text: 'Reverse', style: 'destructive', onPress: () => { void reverse(item); } },
    ]);
  };

  const reverse = async (item: AccountTransaction) => {
    setReversingId(item.id); setError(null);
    try {
      await reverseTransaction(item.id);
      await refresh();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Unable to reverse transaction.');
    } finally { setReversingId(null); }
  };

  const save = async () => {
    const amountValue = Number(amount);
    if (!Number.isSafeInteger(amountValue) || amountValue <= 0) { setError('Enter a valid positive amount in IDR.'); return; }
    if (!category.trim()) { setError('Category is required.'); return; }
    setSaving(true); setError(null);
    try {
      const record = await createTransaction({
        direction, amountMinor: amountValue, category: category.trim(),
        description: description.trim(), occurredAt: new Date().toISOString(),
      });
      setTransactions((current) => [record, ...current]);
      setLedger(await getLedger());
      setAmount(''); setCategory(''); setDescription(''); setModalOpen(false);
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Unable to save transaction.'); }
    finally { setSaving(false); }
  };

  return (
    <ResponsiveScaffold>
      <ResponsiveContainer maxWidth={1000}>
        <ScrollView contentContainerStyle={styles.content}>
          <AdaptiveHeader title={account?.name ?? 'Account activity'} subtitle={account ? account.ownership_type + ' · ' + account.account_type.replace('_', ' ') : 'Account transactions'} />
          {error ? <View style={styles.error}><Text style={styles.errorText}>{error}</Text><Pressable onPress={() => void refresh()}><Text style={styles.actionText}>Retry</Text></Pressable></View> : null}
          {loading ? <View style={styles.empty}><ActivityIndicator color={theme.colors.primary} /><Text style={styles.muted}>Loading account…</Text></View> : account ? (
            <>
              <View style={styles.balanceCard}>
                <Text style={styles.muted}>Calculated balance · IDR</Text>
                <Text style={styles.balance}>{new Intl.NumberFormat('id-ID', { style: 'currency', currency: 'IDR', maximumFractionDigits: 0 }).format(balance)}</Text>
                <Text style={styles.muted}>Calculated from posted account transactions. Not a bank-synced balance.</Text>
              </View>
              <View style={styles.toolbar}>
                <View style={styles.copy}><Text style={styles.sectionTitle}>Activity</Text><Text style={styles.muted}>{transactions.length} transactions</Text></View>
                <Pressable onPress={() => { setError(null); setModalOpen(true); }} style={styles.primary}><Text style={styles.primaryText}>+ Add transaction</Text></Pressable>
              </View>
              {transactions.length === 0 ? <View style={styles.empty}><Text style={styles.sectionTitle}>No transactions yet</Text><Text style={styles.muted}>Add an income or expense to start the account history.</Text></View> :
                <View style={styles.list}>{transactions.map((item) => (
                  <View key={item.id} style={styles.row}>
                    <View style={styles.copy}><Text style={styles.transactionTitle}>{item.category}</Text><Text style={styles.muted}>{new Date(item.occurred_at).toLocaleString()} {item.description ? '· ' + item.description : ''}</Text></View>
                    <View style={styles.transactionActions}>
                      <Text style={[styles.amount, item.direction === 'income' ? styles.income : styles.expense]}>{item.direction === 'income' ? '+' : '−'}{new Intl.NumberFormat('id-ID').format(item.amount_minor)}</Text>
                      {item.status === 'posted' && !item.reversal_of_id && !item.is_reversed ? (
                        <Pressable disabled={reversingId === item.id} onPress={() => confirmReversal(item)}>
                          <Text style={styles.actionText}>{reversingId === item.id ? 'Reversing…' : item.metadata.transfer_type === 'internal' ? 'Reverse transfer' : 'Reverse'}</Text>
                        </Pressable>
                      ) : null}
                    </View>
                  </View>
                ))}</View>
              }
              <View style={styles.ledgerCard}>
                <View style={styles.ledgerHeader}>
                  <View style={styles.copy}>
                    <Text style={styles.sectionTitle}>Accounting ledger</Text>
                    <Text style={styles.muted}>Double-entry journal · debit and credit</Text>
                  </View>
                  <Text style={styles.ledgerCount}>{ledger?.entries.length ?? 0} entries</Text>
                </View>
                {(ledger?.accounts ?? []).length > 0 ? (
                  <View style={styles.ledgerAccounts}>
                    {ledger?.accounts.map((item) => (
                      <View key={item.id} style={styles.ledgerAccount}>
                        <Text style={styles.transactionTitle}>{item.name}</Text>
                        <Text style={styles.muted}>{item.account_type}</Text>
                        <Text style={styles.ledgerAccountBalance}>
                          {new Intl.NumberFormat('id-ID', { style: 'currency', currency: 'IDR', maximumFractionDigits: 0 }).format(item.balance_minor)}
                        </Text>
                      </View>
                    ))}
                  </View>
                ) : <Text style={styles.muted}>Ledger accounts will be created automatically when posted account transactions are recorded.</Text>}
                {(ledger?.entries ?? []).slice(0, 5).map((entry) => (
                  <View key={entry.id} style={styles.journalEntry}>
                    <View style={styles.ledgerHeader}>
                      <Text style={styles.transactionTitle}>{entry.description || 'Journal entry'}</Text>
                      <Text style={styles.muted}>{entry.entry_date}</Text>
                    </View>
                    {entry.lines.map((line) => (
                      <View key={line.id} style={styles.journalLine}>
                        <Text style={styles.muted}>{line.ledger_account.name}</Text>
                        <Text style={styles.journalAmount}>
                          {line.debit_minor > 0 ? 'Dr ' : 'Cr '}
                          {new Intl.NumberFormat('id-ID').format(line.debit_minor || line.credit_minor)}
                        </Text>
                      </View>
                    ))}
                    <Text style={styles.ledgerBalanced}>Balanced · {new Intl.NumberFormat('id-ID').format(entry.debit_total_minor)} IDR</Text>
                  </View>
                ))}
              </View>
            </>
          ) : <View style={styles.empty}><Text style={styles.sectionTitle}>Account not found</Text><Text style={styles.muted}>The account may be archived or you may not have access.</Text></View>}
        </ScrollView>
      </ResponsiveContainer>
      <Modal visible={modalOpen} transparent animationType="slide" onRequestClose={() => !saving && setModalOpen(false)}>
        <View style={styles.backdrop}><View style={styles.modal}>
          <Text style={styles.modalTitle}>New transaction</Text>
          <View style={styles.segmentRow}>
            {(['expense', 'income'] as const).map((item) => <Pressable key={item} onPress={() => setDirection(item)} style={[styles.segment, direction === item && styles.segmentActive]}><Text style={[styles.segmentText, direction === item && styles.segmentTextActive]}>{item === 'expense' ? 'Expense' : 'Income'}</Text></Pressable>)}
          </View>
          <Text style={styles.label}>Amount (IDR)</Text>
          <TextInput value={amount} onChangeText={setAmount} keyboardType="numeric" placeholder="e.g. 50000" placeholderTextColor={theme.colors.muted} style={styles.input}/>
          <Text style={styles.label}>Category</Text>
          <TextInput value={category} onChangeText={setCategory} placeholder="e.g. Groceries" placeholderTextColor={theme.colors.muted} style={styles.input}/>
          <Text style={styles.label}>Description (optional)</Text>
          <TextInput value={description} onChangeText={setDescription} placeholder="Transaction details" placeholderTextColor={theme.colors.muted} style={styles.input}/>
          <View style={styles.actions}>
            <Pressable disabled={saving} onPress={() => setModalOpen(false)} style={styles.cancel}><Text style={styles.cancelText}>Cancel</Text></Pressable>
            <Pressable disabled={saving} onPress={() => void save()} style={styles.primary}>{saving ? <ActivityIndicator color="#fff"/> : <Text style={styles.primaryText}>Save</Text>}</Pressable>
          </View>
        </View></View>
      </Modal>
    </ResponsiveScaffold>
  );
}

function createStyles(theme: ReturnType<typeof useTheme>['theme']) {
  return StyleSheet.create({
    content: { paddingTop: 20, paddingBottom: 40, gap: 16 },
    copy: { flex: 1, gap: 4 }, sectionTitle: { color: theme.colors.text, fontSize: 18, fontWeight: '800' },
    muted: { color: theme.colors.muted, fontSize: 13, lineHeight: 19 },
    balanceCard: { padding: 22, gap: 8, borderRadius: 18, backgroundColor: theme.colors.surface, borderWidth: 1, borderColor: theme.colors.border },
    balance: { color: theme.colors.text, fontSize: 30, fontWeight: '900' },
    toolbar: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 12, padding: 16, borderRadius: 16, borderWidth: 1, borderColor: theme.colors.border, backgroundColor: theme.colors.surface },
    primary: { minHeight: 42, paddingHorizontal: 14, borderRadius: 10, alignItems: 'center', justifyContent: 'center', backgroundColor: theme.colors.primary },
    primaryText: { color: '#fff', fontSize: 13, fontWeight: '800' },
    list: { paddingHorizontal: 16, borderRadius: 16, borderWidth: 1, borderColor: theme.colors.border, backgroundColor: theme.colors.surface },
    row: { minHeight: 72, flexDirection: 'row', alignItems: 'center', gap: 12, borderBottomWidth: 1, borderBottomColor: theme.colors.border },
    transactionTitle: { color: theme.colors.text, fontSize: 14, fontWeight: '800' },
    transactionActions: { alignItems: 'flex-end', gap: 6 },
    ledgerCard: { padding: 16, gap: 14, borderRadius: 16, borderWidth: 1, borderColor: theme.colors.border, backgroundColor: theme.colors.surface },
    ledgerHeader: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 10 },
    ledgerCount: { color: theme.colors.primary, fontSize: 12, fontWeight: '800' },
    ledgerAccounts: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
    ledgerAccount: { minWidth: '45%', padding: 10, borderRadius: 10, backgroundColor: theme.colors.background },
    ledgerAccountBalance: { color: theme.colors.text, fontSize: 13, fontWeight: '900', marginTop: 5 },
    journalEntry: { paddingTop: 12, borderTopWidth: 1, borderTopColor: theme.colors.border, gap: 7 },
    journalLine: { flexDirection: 'row', justifyContent: 'space-between', gap: 10 },
    journalAmount: { color: theme.colors.text, fontSize: 12, fontWeight: '800' },
    ledgerBalanced: { color: theme.colors.success, fontSize: 11, fontWeight: '800', textAlign: 'right' },
    amount: { fontSize: 14, fontWeight: '900' }, income: { color: theme.colors.success }, expense: { color: theme.colors.text },
    empty: { minHeight: 130, padding: 20, alignItems: 'center', justifyContent: 'center', gap: 8, borderRadius: 16, borderWidth: 1, borderColor: theme.colors.border, backgroundColor: theme.colors.surface },
    error: { padding: 14, borderRadius: 12, borderWidth: 1, borderColor: theme.colors.danger, gap: 8 }, errorText: { color: theme.colors.danger }, actionText: { color: theme.colors.primary, fontWeight: '800' },
    backdrop: { flex: 1, justifyContent: 'flex-end', backgroundColor: 'rgba(0,0,0,0.38)' },
    modal: { padding: 22, gap: 12, borderTopLeftRadius: 22, borderTopRightRadius: 22, backgroundColor: theme.colors.surface },
    modalTitle: { color: theme.colors.text, fontSize: 21, fontWeight: '900' }, label: { color: theme.colors.text, fontSize: 13, fontWeight: '800' },
    input: { minHeight: 46, paddingHorizontal: 13, borderWidth: 1, borderColor: theme.colors.border, borderRadius: 10, color: theme.colors.text, backgroundColor: theme.colors.background },
    segmentRow: { flexDirection: 'row', gap: 8 }, segment: { flex: 1, minHeight: 42, borderWidth: 1, borderColor: theme.colors.border, borderRadius: 10, alignItems: 'center', justifyContent: 'center' },
    segmentActive: { borderColor: theme.colors.primary, backgroundColor: theme.colors.primary + '16' },
    segmentText: { color: theme.colors.textSecondary, fontWeight: '700' }, segmentTextActive: { color: theme.colors.primary },
    actions: { flexDirection: 'row', justifyContent: 'flex-end', gap: 10, marginTop: 6 },
    cancel: { minHeight: 42, paddingHorizontal: 14, justifyContent: 'center', borderWidth: 1, borderColor: theme.colors.border, borderRadius: 10 },
    cancelText: { color: theme.colors.text, fontWeight: '700' },
  });
}
