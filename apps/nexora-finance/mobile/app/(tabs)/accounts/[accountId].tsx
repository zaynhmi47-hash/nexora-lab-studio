import { useCallback, useEffect, useMemo, useState } from 'react';
import { ActivityIndicator, Alert, Modal, Pressable, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';
import { useLocalSearchParams, useRouter } from 'expo-router';
import { AdaptiveHeader, ResponsiveContainer, ResponsiveScaffold } from '@/components/layout';
import { useFinanceAccountsApi, type FinanceAccount } from '@/lib/features/accounts/accountApi';
import { useAccountTransactionsApi, type AccountTransaction, type AccountTransactionDirection } from '@/lib/features/accounts/accountTransactionsApi';
import { useAccountReversalsApi } from '@/lib/features/accounts/accountReversalsApi';
import { useTheme } from '@/lib/theme';
import { formatMinorAmount, parseMajorAmount } from '@/lib/features/accounts/currency';

export default function AccountDetailScreen() {
  const router = useRouter();
  const params = useLocalSearchParams<{ accountId: string }>();
  const accountId = Array.isArray(params.accountId) ? params.accountId[0] : params.accountId;
  const { theme } = useTheme();
  const styles = createStyles(theme);
  const { listAccounts } = useFinanceAccountsApi();
  const [account, setAccount] = useState<FinanceAccount | null>(null);

  const { listTransactions, createTransaction } = useAccountTransactionsApi(accountId ?? '', account?.currency ?? 'IDR');
  const { reverseTransaction } = useAccountReversalsApi(accountId ?? '');
  const [transactions, setTransactions] = useState<AccountTransaction[]>([]);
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
      const [accounts, records] = await Promise.all([listAccounts(), listTransactions()]);
      setAccount(accounts.find((item) => item.id === accountId) ?? null);
      setTransactions(records);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Unable to load account activity.');
    } finally { setLoading(false); }
  }, [accountId, listAccounts, listTransactions]);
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
    const amountValue = parseMajorAmount(amount, account?.currency ?? 'IDR');
    if (amountValue === null) { setError('Enter a valid amount using the decimal precision for ' + (account?.currency ?? 'IDR') + '.'); return; }
    if (!category.trim()) { setError('Category is required.'); return; }
    setSaving(true); setError(null);
    try {
      const record = await createTransaction({
        direction, amountMinor: amountValue, currency: account?.currency ?? 'IDR', category: category.trim(),
        description: description.trim(), occurredAt: new Date().toISOString(),
      });
      setTransactions((current) => [record, ...current]);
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
                <Text style={styles.muted}>Calculated balance · {account.currency}</Text>
                <Text style={styles.balance}>{formatMinorAmount(balance, account.currency)}</Text>
                <Text style={styles.muted}>Calculated from posted account transactions. Not a bank-synced balance.</Text>
              </View>
              <View style={styles.toolbar}>
                <View style={styles.copy}><Text style={styles.sectionTitle}>Activity</Text><Text style={styles.muted}>{transactions.length} transactions</Text></View>
                <View style={styles.toolbarActions}><Pressable onPress={() => router.push({ pathname: '/(tabs)/ledger', params: { accountId } } as never)} style={styles.ledgerButton}><Text style={styles.ledgerButtonText}>Ledger</Text></Pressable><Pressable onPress={() => router.push({ pathname: "/(tabs)/accounts/[accountId]/exchange-rates", params: { accountId: account.id } } as never)} style={styles.ledgerButton}><Text style={styles.ledgerButtonText}>FX rates</Text></Pressable><Pressable onPress={() => { setError(null); setModalOpen(true); }} style={styles.primary}><Text style={styles.primaryText}>+ Add</Text></Pressable></View>
              </View>
              {transactions.length === 0 ? <View style={styles.empty}><Text style={styles.sectionTitle}>No transactions yet</Text><Text style={styles.muted}>Add an income or expense to start the account history.</Text></View> :
                <View style={styles.list}>{transactions.map((item) => (
                  <View key={item.id} style={styles.row}>
                    <View style={styles.copy}><Text style={styles.transactionTitle}>{item.category}</Text><Text style={styles.muted}>{new Date(item.occurred_at).toLocaleString()} {item.description ? '· ' + item.description : ''}</Text></View>
                    <View style={styles.transactionActions}>
                      <Text style={[styles.amount, item.direction === 'income' ? styles.income : styles.expense]}>{item.direction === 'income' ? '+' : '−'}{formatMinorAmount(item.amount_minor, account.currency)}</Text>
                      {item.status === 'posted' && !item.reversal_of_id && !item.is_reversed ? (
                        <Pressable disabled={reversingId === item.id} onPress={() => confirmReversal(item)}>
                          <Text style={styles.actionText}>{reversingId === item.id ? 'Reversing…' : item.metadata.transfer_type === 'internal' ? 'Reverse transfer' : 'Reverse'}</Text>
                        </Pressable>
                      ) : null}
                    </View>
                  </View>
                ))}</View>
              }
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
          <Text style={styles.label}>Amount ({account?.currency ?? 'IDR'})</Text>
          <TextInput value={amount} onChangeText={setAmount} keyboardType="numeric" placeholder={account?.currency === 'IDR' ? 'e.g. 50000' : account?.currency === 'KWD' ? 'e.g. 12.345' : 'e.g. 125.50'} placeholderTextColor={theme.colors.muted} style={styles.input}/>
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
    toolbarActions: { flexDirection: 'row', alignItems: 'center', gap: 8 },
    ledgerButton: { minHeight: 42, paddingHorizontal: 12, borderRadius: 10, borderWidth: 1, borderColor: theme.colors.primary, alignItems: 'center', justifyContent: 'center' },
    ledgerButtonText: { color: theme.colors.primary, fontSize: 13, fontWeight: '800' },
    primary: { minHeight: 42, paddingHorizontal: 14, borderRadius: 10, alignItems: 'center', justifyContent: 'center', backgroundColor: theme.colors.primary },
    primaryText: { color: '#fff', fontSize: 13, fontWeight: '800' },
    list: { paddingHorizontal: 16, borderRadius: 16, borderWidth: 1, borderColor: theme.colors.border, backgroundColor: theme.colors.surface },
    row: { minHeight: 72, flexDirection: 'row', alignItems: 'center', gap: 12, borderBottomWidth: 1, borderBottomColor: theme.colors.border },
    transactionTitle: { color: theme.colors.text, fontSize: 14, fontWeight: '800' },
    transactionActions: { alignItems: 'flex-end', gap: 6 },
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
