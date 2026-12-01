import { useCallback, useEffect, useMemo, useState } from 'react';
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';
import { useLocalSearchParams, useRouter } from 'expo-router';

import { AdaptiveHeader, ResponsiveContainer, ResponsiveScaffold } from '@/components/layout';
import { useFinanceAccountsApi, type FinanceCurrency } from '@/lib/features/accounts/accountApi';
import { useFinanceExchangeRatesApi, type FinanceExchangeRate } from '@/lib/features/accounts/financeExchangeRatesApi';
import { useTheme } from '@/lib/theme';

const CURRENCIES: FinanceCurrency[] = [
  'IDR', 'USD', 'EUR', 'GBP', 'JPY', 'SGD', 'AUD', 'CAD', 'CHF', 'CNY',
  'INR', 'KRW', 'THB', 'MYR', 'PHP', 'VND', 'AED', 'SAR', 'NZD', 'HKD',
  'KWD', 'BHD', 'OMR',
];

export default function AccountExchangeRatesScreen() {
  const params = useLocalSearchParams<{ accountId: string }>();
  const accountId = Array.isArray(params.accountId) ? params.accountId[0] : params.accountId;
  const router = useRouter();
  const { theme } = useTheme();
  const styles = useMemo(() => createStyles(theme), [theme]);
  const { listAccounts } = useFinanceAccountsApi();
  const { listRates, createRate } = useFinanceExchangeRatesApi(accountId ?? '');
  const [accountName, setAccountName] = useState('Finance account');
  const [accountCurrency, setAccountCurrency] = useState<FinanceCurrency>('IDR');
  const [rates, setRates] = useState<FinanceExchangeRate[]>([]);
  const [baseCurrency, setBaseCurrency] = useState<FinanceCurrency>('USD');
  const [quoteCurrency, setQuoteCurrency] = useState<FinanceCurrency>('IDR');
  const [rateValue, setRateValue] = useState('');
  const [source, setSource] = useState('Manual quote');
  const [reference, setReference] = useState('');
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    if (!accountId) return;
    setLoading(true);
    setError(null);
    try {
      const [accounts, snapshots] = await Promise.all([listAccounts(), listRates()]);
      const account = accounts.find((item) => item.id === accountId);
      if (!account) throw new Error('Finance account was not found or is not accessible.');
      setAccountName(account.name);
      setAccountCurrency(account.currency);
      setQuoteCurrency(account.currency);
      setRates(snapshots);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Unable to load exchange rates.');
    } finally {
      setLoading(false);
    }
  }, [accountId, listAccounts, listRates]);

  useEffect(() => { void refresh(); }, [refresh]);

  const submit = async () => {
    const parsedRate = Number(rateValue.trim());
    if (!CURRENCIES.includes(baseCurrency) || !CURRENCIES.includes(quoteCurrency)) {
      setError('Choose supported ISO currency codes.');
      return;
    }
    if (baseCurrency === quoteCurrency) {
      setError('Base and quote currencies must be different.');
      return;
    }
    if (!rateValue.trim() || !Number.isFinite(parsedRate) || parsedRate <= 0 || !/^\\d+(?:\\.\\d{1,12})?$/.test(rateValue.trim())) {
      setError('Enter a positive exchange rate with up to 12 decimal places.');
      return;
    }
    if (!source.trim()) {
      setError('Rate source is required for audit history.');
      return;
    }
    setSaving(true);
    setError(null);
    setNotice(null);
    try {
      await createRate({
        baseCurrency,
        quoteCurrency,
        rate: rateValue.trim(),
        observedAt: new Date().toISOString(),
        source: source.trim(),
        reference: reference.trim(),
      });
      setRateValue('');
      setReference('');
      setNotice('Exchange-rate snapshot recorded. Existing snapshots remain unchanged.');
      await refresh();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Unable to record exchange rate.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <ResponsiveScaffold>
      <ResponsiveContainer maxWidth={900}>
        <ScrollView contentContainerStyle={styles.content} keyboardShouldPersistTaps="handled">
          <AdaptiveHeader title="Exchange rates" subtitle={accountName + ' · account-scoped snapshots'} />
          <Pressable onPress={() => router.back()} style={styles.back}>
            <Text style={styles.action}>Back to account</Text>
          </Pressable>
          <View style={styles.info}>
            <Text style={styles.infoTitle}>Historical quote records</Text>
            <Text style={styles.muted}>
              Rates are stored for this account only. The quote timestamp is the time you record it.
              This screen does not fetch live market prices or enable currency conversion on transactions.
            </Text>
            <Text style={styles.muted}>Account currency: {accountCurrency}</Text>
          </View>
          {error ? <View style={styles.error}><Text style={styles.errorText}>{error}</Text><Pressable onPress={() => void refresh()}><Text style={styles.action}>Retry</Text></Pressable></View> : null}
          {notice ? <View style={styles.notice}><Text style={styles.noticeText}>{notice}</Text></View> : null}
          <View style={styles.form}>
            <Text style={styles.sectionTitle}>Record a quote</Text>
            <Text style={styles.label}>Base currency</Text>
            <TextInput value={baseCurrency} onChangeText={(value) => setBaseCurrency(value.trim().toUpperCase() as FinanceCurrency)} autoCapitalize="characters" maxLength={3} style={styles.input} placeholder="USD" placeholderTextColor={theme.colors.muted} />
            <Text style={styles.hint}>Supported: {CURRENCIES.join(', ')}</Text>
            <Text style={styles.label}>Quote currency</Text>
            <TextInput value={quoteCurrency} onChangeText={(value) => setQuoteCurrency(value.trim().toUpperCase() as FinanceCurrency)} autoCapitalize="characters" maxLength={3} style={styles.input} placeholder="IDR" placeholderTextColor={theme.colors.muted} />
            <Text style={styles.label}>Rate (1 base unit = quote units)</Text>
            <TextInput value={rateValue} onChangeText={setRateValue} keyboardType="decimal-pad" style={styles.input} placeholder="15875.250000" placeholderTextColor={theme.colors.muted} />
            <Text style={styles.label}>Source</Text>
            <TextInput value={source} onChangeText={setSource} style={styles.input} placeholder="Bank statement / treasury quote" placeholderTextColor={theme.colors.muted} />
            <Text style={styles.label}>Reference (optional)</Text>
            <TextInput value={reference} onChangeText={setReference} style={styles.input} placeholder="Document or quote reference" placeholderTextColor={theme.colors.muted} />
            <Text style={styles.hint}>Recorded at: {new Date().toLocaleString()}</Text>
            <Pressable disabled={saving} onPress={() => void submit()} style={[styles.submit, saving && styles.disabled]}>
              {saving ? <ActivityIndicator color="#FFFFFF" /> : <Text style={styles.submitText}>Save immutable snapshot</Text>}
            </Pressable>
          </View>
          <View style={styles.history}>
            <Text style={styles.sectionTitle}>Rate history</Text>
            {loading ? <View style={styles.loading}><ActivityIndicator color={theme.colors.primary} /></View> : rates.length === 0 ? (
              <Text style={styles.muted}>No exchange-rate snapshots recorded for this account.</Text>
            ) : rates.map((item) => (
              <View key={item.id} style={styles.rateRow}>
                <View style={styles.rateCopy}>
                  <Text style={styles.ratePair}>1 {item.base_currency} = {item.rate} {item.quote_currency}</Text>
                  <Text style={styles.muted}>{item.source}{item.reference ? ' · ' + item.reference : ''}</Text>
                  <Text style={styles.hint}>{new Date(item.observed_at).toLocaleString()}</Text>
                </View>
              </View>
            ))}
          </View>
        </ScrollView>
      </ResponsiveContainer>
    </ResponsiveScaffold>
  );
}

function createStyles(theme: ReturnType<typeof useTheme>['theme']) {
  return StyleSheet.create({
    content: { padding: 20, paddingBottom: 48, gap: 16 },
    back: { alignSelf: 'flex-start', paddingVertical: 6 },
    action: { color: theme.colors.primary, fontWeight: '700' },
    info: { backgroundColor: theme.colors.surface, borderColor: theme.colors.border, borderWidth: 1, borderRadius: 16, padding: 16, gap: 8 },
    infoTitle: { color: theme.colors.text, fontSize: 16, fontWeight: '800' },
    muted: { color: theme.colors.muted, fontSize: 13, lineHeight: 19 },
    hint: { color: theme.colors.muted, fontSize: 11 },
    error: { backgroundColor: theme.colors.surface, borderColor: theme.colors.danger, borderWidth: 1, borderRadius: 12, padding: 12, gap: 8 },
    errorText: { color: theme.colors.danger, fontSize: 13 },
    notice: { backgroundColor: theme.colors.surface, borderColor: theme.colors.success, borderWidth: 1, borderRadius: 12, padding: 12 },
    noticeText: { color: theme.colors.success, fontSize: 13 },
    form: { backgroundColor: theme.colors.surface, borderColor: theme.colors.border, borderWidth: 1, borderRadius: 16, padding: 16, gap: 10 },
    sectionTitle: { color: theme.colors.text, fontSize: 18, fontWeight: '800', marginBottom: 4 },
    label: { color: theme.colors.textSecondary, fontSize: 12, fontWeight: '700' },
    input: { minHeight: 46, borderWidth: 1, borderColor: theme.colors.border, borderRadius: 10, paddingHorizontal: 12, color: theme.colors.text, backgroundColor: theme.colors.background },
    submit: { minHeight: 48, borderRadius: 12, alignItems: 'center', justifyContent: 'center', backgroundColor: theme.colors.primary, marginTop: 8 },
    submitText: { color: '#FFFFFF', fontWeight: '800' },
    disabled: { opacity: 0.6 },
    history: { backgroundColor: theme.colors.surface, borderColor: theme.colors.border, borderWidth: 1, borderRadius: 16, padding: 16, gap: 14 },
    loading: { paddingVertical: 20, alignItems: 'center' },
    rateRow: { borderTopWidth: 1, borderTopColor: theme.colors.border, paddingTop: 12 },
    rateCopy: { gap: 4 },
    ratePair: { color: theme.colors.text, fontSize: 15, fontWeight: '800' },
  });
}
