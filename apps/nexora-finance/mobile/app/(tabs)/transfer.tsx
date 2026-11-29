import { useCallback, useEffect, useMemo, useState } from 'react';
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';
import { useRouter } from 'expo-router';

import { AdaptiveHeader, ResponsiveContainer, ResponsiveScaffold } from '@/components/layout';
import { useFinanceAccountsApi, type FinanceAccount } from '@/lib/features/accounts/accountApi';
import { useAccountTransfersApi } from '@/lib/features/accounts/accountTransfersApi';
import { useTheme } from '@/lib/theme';

export default function AccountTransferScreen() {
  const router = useRouter();
  const { theme } = useTheme();
  const styles = createStyles(theme);
  const { listAccounts } = useFinanceAccountsApi();
  const { createTransfer } = useAccountTransfersApi();
  const [accounts, setAccounts] = useState<FinanceAccount[]>([]);
  const [sourceId, setSourceId] = useState('');
  const [destinationId, setDestinationId] = useState('');
  const [amount, setAmount] = useState('');
  const [description, setDescription] = useState('');
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const result = await listAccounts();
      setAccounts(result.filter((account) => account.status === 'active'));
      setSourceId((current) => current || result.find((account) => account.status === 'active')?.id || '');
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Unable to load accounts.');
    } finally {
      setLoading(false);
    }
  }, [listAccounts]);

  useEffect(() => { void refresh(); }, [refresh]);

  const source = accounts.find((account) => account.id === sourceId) ?? null;
  const compatibleDestinations = useMemo(() => accounts.filter((account) => {
    if (!source || account.id === source.id || account.ownership_type !== source.ownership_type) return false;
    return source.ownership_type === 'personal'
      ? account.owner_user_id === source.owner_user_id
      : account.organization_id === source.organization_id;
  }), [accounts, source]);
  const destination = compatibleDestinations.find((account) => account.id === destinationId) ?? null;

  const submit = async () => {
    const amountMinor = Number(amount);
    if (!source) { setError('Choose a source account.'); return; }
    if (!destination) { setError('Choose a compatible destination account.'); return; }
    if (!Number.isSafeInteger(amountMinor) || amountMinor <= 0) { setError('Enter a positive amount in IDR.'); return; }
    setSaving(true); setError(null); setSuccess(null);
    try {
      const result = await createTransfer({
        sourceAccountId: source.id,
        destinationAccountId: destination.id,
        amountMinor,
        occurredAt: new Date().toISOString(),
        description: description.trim(),
      });
      setSuccess('Transfer recorded. Both account entries were created. Reference: ' + result.reference);
      setAmount(''); setDescription('');
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Unable to complete transfer. Retry safely.');
    } finally {
      setSaving(false);
    }
  };

  const chooseSource = (account: FinanceAccount) => {
    setSourceId(account.id);
    if (account.id === destinationId) setDestinationId('');
  };

  return (
    <ResponsiveScaffold>
      <ResponsiveContainer maxWidth={760}>
        <ScrollView contentContainerStyle={styles.content}>
          <AdaptiveHeader title="Transfer between accounts" subtitle="Move money between accounts with matching ownership." />
          {error ? <View style={styles.noticeError}><Text style={styles.errorText}>{error}</Text><Pressable onPress={() => void refresh()}><Text style={styles.link}>Retry</Text></Pressable></View> : null}
          {success ? <View style={styles.noticeSuccess}><Text style={styles.successText}>{success}</Text></View> : null}
          {loading ? <View style={styles.center}><ActivityIndicator color={theme.colors.primary}/><Text style={styles.muted}>Loading accounts…</Text></View> : accounts.length < 2 ? (
            <View style={styles.center}><Text style={styles.heading}>Two active accounts are required</Text><Text style={styles.muted}>Create another account with the same ownership before transferring.</Text></View>
          ) : (
            <>
              <View style={styles.panel}>
                <Text style={styles.label}>From account</Text>
                {accounts.map((account) => (
                  <Pressable key={account.id} onPress={() => chooseSource(account)} style={[styles.accountOption, sourceId === account.id && styles.selected]}>
                    <View style={styles.copy}><Text style={styles.accountName}>{account.name}</Text><Text style={styles.muted}>{account.ownership_type} · {account.account_type.replace('_', ' ')}</Text></View>
                    {sourceId === account.id ? <Text style={styles.selectedMark}>Selected</Text> : null}
                  </Pressable>
                ))}
              </View>
              <View style={styles.panel}>
                <Text style={styles.label}>To account</Text>
                {compatibleDestinations.length === 0 ? <Text style={styles.muted}>No compatible destination account. Transfers cannot cross personal/business ownership or business organizations.</Text> :
                  compatibleDestinations.map((account) => (
                    <Pressable key={account.id} onPress={() => setDestinationId(account.id)} style={[styles.accountOption, destinationId === account.id && styles.selected]}>
                      <View style={styles.copy}><Text style={styles.accountName}>{account.name}</Text><Text style={styles.muted}>{account.ownership_type} · {account.account_type.replace('_', ' ')}</Text></View>
                      {destinationId === account.id ? <Text style={styles.selectedMark}>Selected</Text> : null}
                    </Pressable>
                  ))}
              </View>
              <View style={styles.panel}>
                <Text style={styles.label}>Amount (IDR)</Text>
                <TextInput value={amount} onChangeText={setAmount} keyboardType="numeric" placeholder="e.g. 150000" placeholderTextColor={theme.colors.muted} style={styles.input}/>
                <Text style={styles.label}>Description (optional)</Text>
                <TextInput value={description} onChangeText={setDescription} placeholder="Transfer details" placeholderTextColor={theme.colors.muted} style={styles.input}/>
                <Pressable disabled={saving || !source || !destination} onPress={() => void submit()} style={[styles.submit, (saving || !source || !destination) && styles.disabled]}>
                  {saving ? <ActivityIndicator color="#fff"/> : <Text style={styles.submitText}>Confirm transfer</Text>}
                </Pressable>
              </View>
              <Text style={styles.footnote}>A successful transfer creates one expense on the source account and one matching income on the destination account. Both entries are saved atomically and protected by an idempotency key.</Text>
            </>
          )}
          <Pressable onPress={() => router.back()} style={styles.back}><Text style={styles.link}>Back to accounts</Text></Pressable>
        </ScrollView>
      </ResponsiveContainer>
    </ResponsiveScaffold>
  );
}

function createStyles(theme: ReturnType<typeof useTheme>['theme']) {
  return StyleSheet.create({
    content: { paddingTop: 20, paddingBottom: 44, gap: 16 },
    panel: { padding: 16, gap: 10, borderWidth: 1, borderColor: theme.colors.border, borderRadius: 16, backgroundColor: theme.colors.surface },
    label: { color: theme.colors.text, fontSize: 13, fontWeight: '800' },
    accountOption: { minHeight: 58, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 12, padding: 12, borderWidth: 1, borderColor: theme.colors.border, borderRadius: 11 },
    selected: { borderColor: theme.colors.primary, backgroundColor: theme.colors.primary + '12' },
    copy: { flex: 1, gap: 3 }, accountName: { color: theme.colors.text, fontSize: 14, fontWeight: '800' },
    selectedMark: { color: theme.colors.primary, fontSize: 12, fontWeight: '800' },
    muted: { color: theme.colors.muted, fontSize: 12, lineHeight: 18 },
    input: { minHeight: 46, borderWidth: 1, borderColor: theme.colors.border, borderRadius: 10, paddingHorizontal: 13, color: theme.colors.text, backgroundColor: theme.colors.background },
    submit: { minHeight: 46, alignItems: 'center', justifyContent: 'center', borderRadius: 11, backgroundColor: theme.colors.primary, marginTop: 4 },
    submitText: { color: '#fff', fontSize: 14, fontWeight: '800' }, disabled: { opacity: 0.5 },
    center: { minHeight: 160, alignItems: 'center', justifyContent: 'center', gap: 10, padding: 20, borderWidth: 1, borderColor: theme.colors.border, borderRadius: 16 },
    heading: { color: theme.colors.text, fontSize: 17, fontWeight: '800' },
    noticeError: { padding: 13, gap: 7, borderWidth: 1, borderColor: theme.colors.danger, borderRadius: 12 },
    errorText: { color: theme.colors.danger, fontSize: 13 }, noticeSuccess: { padding: 13, borderRadius: 12, backgroundColor: theme.colors.success + '16' },
    successText: { color: theme.colors.success, fontSize: 13, lineHeight: 19 }, link: { color: theme.colors.primary, fontSize: 13, fontWeight: '800' },
    footnote: { color: theme.colors.muted, fontSize: 12, lineHeight: 18 }, back: { paddingVertical: 8 },
  });
}
