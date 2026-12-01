import { useCallback, useEffect, useState } from 'react';
import { useRouter } from 'expo-router';
import { ActivityIndicator, Modal, Pressable, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';

import { AdaptiveHeader, ResponsiveContainer, ResponsiveScaffold } from '@/components/layout';
import { useFinanceAccountsApi, type FinanceAccount, type FinanceAccountOwnership, type FinanceCurrency } from '@/lib/features/accounts/accountApi';
import { useOrganization } from '@/lib/organization';
import { useTheme } from '@/lib/theme';

const currencies: FinanceCurrency[] = ['IDR', 'USD', 'EUR', 'GBP', 'JPY', 'SGD', 'AUD', 'CAD', 'CHF', 'CNY', 'INR', 'KRW', 'THB', 'MYR', 'PHP', 'VND', 'AED', 'SAR', 'NZD', 'HKD', 'KWD', 'BHD', 'OMR'];

const accountTypes = [
  { value: 'cash', label: 'Cash' }, { value: 'bank', label: 'Bank' },
  { value: 'savings', label: 'Savings' }, { value: 'e_wallet', label: 'E-wallet' },
  { value: 'credit_card', label: 'Credit card' }, { value: 'other', label: 'Other' },
] as const;

export default function AccountsScreen() {
  const router = useRouter();
  const { theme } = useTheme();
  const styles = createStyles(theme);
  const { activeOrganization } = useOrganization();
  const { listAccounts, createAccount } = useFinanceAccountsApi();
  const [accounts, setAccounts] = useState<FinanceAccount[]>([]);
  const [ownership, setOwnership] = useState<'all' | FinanceAccountOwnership>('all');
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [modalOpen, setModalOpen] = useState(false);
  const [name, setName] = useState('');
  const [kind, setKind] = useState<FinanceAccountOwnership>('personal');
  const [accountType, setAccountType] = useState<(typeof accountTypes)[number]['value']>('cash');
  const [currency, setCurrency] = useState<FinanceCurrency>('IDR');

  const refresh = useCallback(async () => {
    setLoading(true);
    setError(null);
    try { setAccounts(await listAccounts(ownership === 'all' ? undefined : ownership)); }
    catch (cause) { setError(cause instanceof Error ? cause.message : 'Unable to load accounts.'); }
    finally { setLoading(false); }
  }, [listAccounts, ownership]);

  useEffect(() => { void refresh(); }, [refresh]);

  const save = async () => {
    if (!name.trim()) { setError('Account name is required.'); return; }
    if (kind === 'business' && !activeOrganization) { setError('Select an active business workspace first.'); return; }
    setSaving(true); setError(null);
    try {
      const created = await createAccount({
        ownershipType: kind, name: name.trim(), accountType, currency,
        ...(kind === 'business' && activeOrganization ? { organizationId: activeOrganization.id } : {}),
      });
      setAccounts((current) => [...current, created].sort((a, b) => a.name.localeCompare(b.name)));
      setName(''); setCurrency('IDR'); setModalOpen(false);
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Unable to create account.'); }
    finally { setSaving(false); }
  };

  const labelFor = (value: FinanceAccount['account_type']) => accountTypes.find((item) => item.value === value)?.label ?? 'Other';

  return (
    <ResponsiveScaffold>
      <ResponsiveContainer maxWidth={1100}>
        <ScrollView contentContainerStyle={styles.content}>
          <AdaptiveHeader title="Accounts" subtitle="Separate personal money from business finances." />
          <View style={styles.toolbar}>
            <View style={styles.copy}><Text style={styles.title}>Financial accounts</Text><Text style={styles.muted}>{accounts.length} account{accounts.length === 1 ? '' : 's'}</Text></View>
            <View style={styles.toolbarActions}><Pressable onPress={() => router.push("/(tabs)/transfer" as never)} style={styles.secondary}><Text style={styles.secondaryText}>Transfer</Text></Pressable><Pressable onPress={() => { setError(null); setModalOpen(true); }} style={styles.primary}><Text style={styles.primaryText}>+ Add account</Text></Pressable></View>
          </View>
          <View style={styles.filters}>
            {(['all', 'personal', 'business'] as const).map((item) => (
              <Pressable key={item} onPress={() => setOwnership(item)} style={[styles.filter, ownership === item && styles.filterActive]}>
                <Text style={[styles.filterText, ownership === item && styles.filterTextActive]}>{item === 'all' ? 'All' : item === 'personal' ? 'Personal' : 'Business'}</Text>
              </Pressable>
            ))}
          </View>
          {error ? <View style={styles.error}><Text style={styles.errorText}>{error}</Text><Pressable onPress={() => void refresh()}><Text style={styles.retry}>Retry</Text></Pressable></View> : null}
          {loading ? <View style={styles.empty}><ActivityIndicator color={theme.colors.primary} /><Text style={styles.muted}>Loading accounts…</Text></View> :
            accounts.length === 0 ? <View style={styles.empty}><Text style={styles.title}>No accounts yet</Text><Text style={styles.muted}>Add a personal cash wallet, bank account, e-wallet, or business account.</Text></View> :
            <View style={styles.list}>{accounts.map((item) => (
              <Pressable key={item.id} onPress={() => router.push({ pathname: "/(tabs)/accounts/[accountId]", params: { accountId: item.id } })} style={styles.row}>
                <View style={styles.accountIcon}><Text style={styles.accountIconText}>{item.ownership_type === 'personal' ? 'P' : 'B'}</Text></View>
                <View style={styles.copy}><Text style={styles.accountName}>{item.name}</Text><Text style={styles.muted}>{labelFor(item.account_type)} · {item.currency}</Text></View>
                <View style={[styles.pill, item.ownership_type === 'personal' ? styles.personalPill : styles.businessPill]}><Text style={styles.pillText}>{item.ownership_type}</Text></View>
              </Pressable>
            ))}</View>
          }
          <Text style={styles.footnote}>Open an account to view its transaction history and calculated balance.</Text>
        </ScrollView>
      </ResponsiveContainer>
      <Modal visible={modalOpen} transparent animationType="slide" onRequestClose={() => !saving && setModalOpen(false)}>
        <View style={styles.backdrop}><View style={styles.modal}>
          <Text style={styles.modalTitle}>Create account</Text>
          <Text style={styles.label}>Ownership</Text>
          <View style={styles.filters}>
            {(['personal', 'business'] as const).map((item) => <Pressable key={item} onPress={() => setKind(item)} style={[styles.filter, kind === item && styles.filterActive]}><Text style={[styles.filterText, kind === item && styles.filterTextActive]}>{item}</Text></Pressable>)}
          </View>
          {kind === 'business' ? <Text style={styles.muted}>Workspace: {activeOrganization?.name ?? 'No active workspace selected'}</Text> : null}
          <Text style={styles.label}>Account name</Text>
          <TextInput value={name} onChangeText={setName} placeholder="e.g. Main cash wallet" placeholderTextColor={theme.colors.muted} style={styles.input} />
          <Text style={styles.label}>Account currency</Text>
          <Text style={styles.muted}>This account records and reports in one currency. Cross-currency conversion is not enabled yet.</Text>
          <View style={styles.typeGrid}>{currencies.map((item) => <Pressable key={item} onPress={() => setCurrency(item)} style={[styles.filter, currency === item && styles.filterActive]}><Text style={[styles.filterText, currency === item && styles.filterTextActive]}>{item}</Text></Pressable>)}</View>
          <Text style={styles.label}>Account type</Text>
          <View style={styles.typeGrid}>{accountTypes.map((item) => <Pressable key={item.value} onPress={() => setAccountType(item.value)} style={[styles.filter, accountType === item.value && styles.filterActive]}><Text style={[styles.filterText, accountType === item.value && styles.filterTextActive]}>{item.label}</Text></Pressable>)}</View>
          <View style={styles.actions}>
            <Pressable disabled={saving} onPress={() => setModalOpen(false)} style={styles.cancel}><Text style={styles.cancelText}>Cancel</Text></Pressable>
            <Pressable disabled={saving} onPress={() => void save()} style={styles.primary}>{saving ? <ActivityIndicator color="#fff" /> : <Text style={styles.primaryText}>Save account</Text>}</Pressable>
          </View>
        </View></View>
      </Modal>
    </ResponsiveScaffold>
  );
}

function createStyles(theme: ReturnType<typeof useTheme>['theme']) {
  return StyleSheet.create({
    content: { paddingTop: 20, paddingBottom: 40, gap: 16 },
    toolbar: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 12, padding: 18, borderWidth: 1, borderColor: theme.colors.border, borderRadius: 18, backgroundColor: theme.colors.surface },
    copy: { flex: 1, gap: 4 }, title: { color: theme.colors.text, fontSize: 18, fontWeight: '800' },
    muted: { color: theme.colors.muted, fontSize: 13, lineHeight: 19 },
    primary: { minHeight: 42, paddingHorizontal: 14, borderRadius: 10, alignItems: 'center', justifyContent: 'center', backgroundColor: theme.colors.primary },
    primaryText: { color: '#fff', fontSize: 13, fontWeight: '800' },
    toolbarActions: { flexDirection: 'row', alignItems: 'center', gap: 8 },
    secondary: { minHeight: 42, paddingHorizontal: 13, borderRadius: 10, alignItems: 'center', justifyContent: 'center', borderWidth: 1, borderColor: theme.colors.primary },
    secondaryText: { color: theme.colors.primary, fontSize: 13, fontWeight: '800' },
    filters: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
    filter: { paddingHorizontal: 13, paddingVertical: 9, borderRadius: 10, borderWidth: 1, borderColor: theme.colors.border, backgroundColor: theme.colors.surface },
    filterActive: { borderColor: theme.colors.primary, backgroundColor: theme.colors.primary + '14' },
    filterText: { color: theme.colors.textSecondary, fontSize: 13, fontWeight: '700', textTransform: 'capitalize' },
    filterTextActive: { color: theme.colors.primary },
    list: { paddingHorizontal: 16, borderRadius: 16, borderWidth: 1, borderColor: theme.colors.border, backgroundColor: theme.colors.surface },
    row: { minHeight: 76, flexDirection: 'row', alignItems: 'center', gap: 12, borderBottomWidth: 1, borderBottomColor: theme.colors.border },
    accountIcon: { width: 42, height: 42, borderRadius: 13, backgroundColor: theme.colors.surfaceMuted, alignItems: 'center', justifyContent: 'center' },
    accountIconText: { color: theme.colors.primary, fontSize: 15, fontWeight: '900' },
    accountName: { color: theme.colors.text, fontSize: 15, fontWeight: '800' },
    pill: { borderRadius: 20, paddingHorizontal: 9, paddingVertical: 5 }, personalPill: { backgroundColor: theme.colors.primary + '18' }, businessPill: { backgroundColor: theme.colors.success + '18' },
    pillText: { color: theme.colors.text, fontSize: 11, fontWeight: '800', textTransform: 'capitalize' },
    empty: { minHeight: 150, alignItems: 'center', justifyContent: 'center', gap: 10, padding: 22, borderWidth: 1, borderColor: theme.colors.border, borderRadius: 16, backgroundColor: theme.colors.surface },
    error: { padding: 14, borderRadius: 12, borderWidth: 1, borderColor: theme.colors.danger, gap: 8 }, errorText: { color: theme.colors.danger, fontSize: 13 }, retry: { color: theme.colors.primary, fontWeight: '800' },
    footnote: { color: theme.colors.muted, fontSize: 12, lineHeight: 18 },
    backdrop: { flex: 1, justifyContent: 'flex-end', backgroundColor: 'rgba(0,0,0,0.38)' },
    modal: { padding: 22, gap: 12, borderTopLeftRadius: 22, borderTopRightRadius: 22, backgroundColor: theme.colors.surface },
    modalTitle: { color: theme.colors.text, fontSize: 21, fontWeight: '900' }, label: { color: theme.colors.text, fontSize: 13, fontWeight: '800' },
    input: { minHeight: 46, borderWidth: 1, borderColor: theme.colors.border, borderRadius: 10, paddingHorizontal: 13, color: theme.colors.text, backgroundColor: theme.colors.background },
    typeGrid: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
    actions: { flexDirection: 'row', justifyContent: 'flex-end', gap: 10, marginTop: 8 },
    cancel: { minHeight: 42, paddingHorizontal: 14, justifyContent: 'center', borderWidth: 1, borderColor: theme.colors.border, borderRadius: 10 },
    cancelText: { color: theme.colors.text, fontWeight: '700' },
  });
}
