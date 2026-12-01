import { useCallback, useEffect, useMemo, useState } from 'react';
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';
import { useLocalSearchParams, useRouter } from 'expo-router';
import * as DocumentPicker from 'expo-document-picker';
import * as FileSystem from 'expo-file-system/legacy';

import { AdaptiveHeader, ResponsiveContainer, ResponsiveScaffold } from '@/components/layout';
import { useFinanceReconciliationApi } from '@/lib/features/accounts/financeReconciliationApi';
import { useFinanceAccountsApi, type FinanceCurrency } from '@/lib/features/accounts/accountApi';
import { formatMinorAmount, parseMajorAmount } from '@/lib/features/accounts/currency';
import type { FinanceCSVPreview, FinanceReconciliationCandidate, FinanceStatementImport, FinanceStatementLine } from '@/lib/features/accounts/financeReconciliationApi';
import { useTheme } from '@/lib/theme';

const money = (amount: number, currency: FinanceCurrency) => formatMinorAmount(amount, currency);
const todayIso = () => new Date().toISOString();
const createImportAttemptKey = () => 'finance-csv-' + Date.now().toString(36) + '-' + Math.random().toString(36).slice(2, 12);

export default function FinanceReconciliationScreen() {
  const params = useLocalSearchParams<{ accountId: string }>();
  const accountId = Array.isArray(params.accountId) ? params.accountId[0] : params.accountId;
  const router = useRouter();
  const { theme } = useTheme();
  const styles = useMemo(() => createStyles(theme), [theme]);
  const { listAccounts } = useFinanceAccountsApi();
  const [currency, setCurrency] = useState<FinanceCurrency>('IDR');
  const { getReconciliation, importStatement, previewCsv, importCsv, previewOfx, importOfx, cancelImport, autoMatch, manualMatch } = useFinanceReconciliationApi(accountId ?? '');
  const [lines, setLines] = useState<FinanceStatementLine[]>([]);
  const [imports, setImports] = useState<FinanceStatementImport[]>([]);
  const [cancelReason, setCancelReason] = useState('Imported in error; cancelling before reconciliation.');
  const [cancellingImportId, setCancellingImportId] = useState<string | null>(null);
  const [candidates, setCandidates] = useState<FinanceReconciliationCandidate[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [matching, setMatching] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [sourceName, setSourceName] = useState('Bank statement');
  const [externalId, setExternalId] = useState('');
  const [transactionDate, setTransactionDate] = useState(todayIso().slice(0, 16));
  const [direction, setDirection] = useState<'income' | 'expense'>('expense');
  const [amount, setAmount] = useState('');
  const [reference, setReference] = useState('');
  const [description, setDescription] = useState('');
  const [selectedLine, setSelectedLine] = useState<string | null>(null);
  const [reason, setReason] = useState('Verified against the original bank statement.');
  const [csvSource, setCsvSource] = useState('Bank CSV');
  const [csvText, setCsvText] = useState('');
  const [csvImportKey, setCsvImportKey] = useState(createImportAttemptKey);
  const [dateColumn, setDateColumn] = useState('Tanggal');
  const [amountColumn, setAmountColumn] = useState('Nominal');
  const [directionColumn, setDirectionColumn] = useState('Jenis');
  const [debitColumn, setDebitColumn] = useState('Debit');
  const [creditColumn, setCreditColumn] = useState('Kredit');
  const [csvMode, setCsvMode] = useState<'single' | 'split'>('single');
  const [openingBalance, setOpeningBalance] = useState('');
  const [closingBalance, setClosingBalance] = useState('');
  const [descriptionColumn, setDescriptionColumn] = useState('Keterangan');
  const [referenceColumn, setReferenceColumn] = useState('Referensi');
  const [externalIdColumn, setExternalIdColumn] = useState('ID Transaksi');
  const [dateFormat, setDateFormat] = useState('');
  const [decimalSeparator, setDecimalSeparator] = useState('');
  const [thousandsSeparator, setThousandsSeparator] = useState('');
  const [csvPreview, setCsvPreview] = useState<FinanceCSVPreview | null>(null);
  const [csvBusy, setCsvBusy] = useState(false);
  const [ofxText, setOfxText] = useState('');
  const [ofxSource, setOfxSource] = useState('Bank OFX');
  const [ofxImportKey, setOfxImportKey] = useState(createImportAttemptKey);
  const [ofxPreview, setOfxPreview] = useState<FinanceCSVPreview | null>(null);
  const [ofxBusy, setOfxBusy] = useState(false);

  const refresh = useCallback(async () => {
    if (!accountId) return;
    setLoading(true);
    setError(null);
    try {
      const [result, accounts] = await Promise.all([getReconciliation(), listAccounts()]);
      const account = accounts.find((item) => item.id === accountId);
      if (account) setCurrency(account.currency);
      setImports(result.imports);
      setLines(result.lines);
      setCandidates(result.candidate_transactions);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Unable to load reconciliation data.');
    } finally {
      setLoading(false);
    }
  }, [accountId, getReconciliation, listAccounts]);

  useEffect(() => { void refresh(); }, [refresh]);

  const csvMapping = () => ({
    date: dateColumn.trim(),
    amount: csvMode === 'single' ? amountColumn.trim() : '',
    direction: csvMode === 'single' ? directionColumn.trim() : '',
    debit_amount: csvMode === 'split' ? debitColumn.trim() : '',
    credit_amount: csvMode === 'split' ? creditColumn.trim() : '',
    opening_balance: openingBalance.trim(),
    closing_balance: closingBalance.trim(),
    description: descriptionColumn.trim(),
    reference: referenceColumn.trim(),
    external_id: externalIdColumn.trim(),
    date_format: dateFormat.trim(),
    decimal_separator: decimalSeparator,
    thousands_separator: thousandsSeparator,
  });

  const pickCsvFile = async () => {
    setError(null);
    try {
      const result = await DocumentPicker.getDocumentAsync({
        type: ['text/csv', 'text/comma-separated-values', 'application/vnd.ms-excel'],
        copyToCacheDirectory: true,
        multiple: false,
      });
      if (result.canceled || !result.assets.length) return;
      const asset = result.assets[0];
      const info = await FileSystem.getInfoAsync(asset.uri);
      const size = asset.size ?? (info.exists && 'size' in info ? info.size : undefined);
      if (typeof size === 'number' && size > 2 * 1024 * 1024) {
        setError('CSV file exceeds the 2 MB limit.');
        return;
      }
      const content = await FileSystem.readAsStringAsync(asset.uri, {
        encoding: FileSystem.EncodingType.UTF8,
      });
      if (!content.trim()) {
        setError('The selected CSV file is empty.');
        return;
      }
      setCsvText(content);
      setCsvSource(asset.name.slice(0, asset.name.lastIndexOf('.')) || 'Bank CSV');
      setCsvPreview(null); setCsvImportKey(createImportAttemptKey());
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Unable to read the selected CSV file.');
    }
  };

  const pickOfxFile = async () => {
    setError(null);
    try {
      const result = await DocumentPicker.getDocumentAsync({
        type: '*/*',
        copyToCacheDirectory: true,
        multiple: false,
      });
      if (result.canceled || !result.assets.length) return;
      const asset = result.assets[0];
      if (!/\\.(ofx|qfx)$/i.test(asset.name)) {
        setError('Choose a bank statement file with an .ofx or .qfx extension.');
        return;
      }
      const info = await FileSystem.getInfoAsync(asset.uri);
      const size = asset.size ?? (info.exists && 'size' in info ? info.size : undefined);
      if (typeof size === 'number' && size > 2 * 1024 * 1024) {
        setError('OFX/QFX file exceeds the 2 MB limit.');
        return;
      }
      const content = await FileSystem.readAsStringAsync(asset.uri, {
        encoding: FileSystem.EncodingType.UTF8,
      });
      if (!content.trim()) {
        setError('The selected OFX/QFX file is empty.');
        return;
      }
      setOfxText(content);
      setOfxSource(asset.name.slice(0, asset.name.lastIndexOf('.')) || 'Bank OFX');
      setOfxPreview(null);
      setOfxImportKey(createImportAttemptKey());
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Unable to read the OFX/QFX file.');
    }
  };

  const runOfxPreview = async () => {
    if (!ofxText.trim()) {
      setError('Choose an OFX/QFX file first.');
      return;
    }
    setOfxBusy(true);
    setError(null);
    try {
      setOfxPreview(await previewOfx(ofxText));
    } catch (cause) {
      setOfxPreview(null);
      setError(cause instanceof Error ? cause.message : 'OFX/QFX preview failed.');
    } finally {
      setOfxBusy(false);
    }
  };

  const confirmOfxImport = async () => {
    if (!ofxPreview?.can_import) return;
    setOfxBusy(true);
    setError(null);
    try {
      const result = await importOfx({
        source_name: ofxSource.trim() || 'Bank OFX',
        ofx_text: ofxText,
        idempotency_key: ofxImportKey,
      });
      setError((result.replayed ? 'Recovered previous OFX import: ' : 'OFX imported: ')
        + result.imported_count + ' rows; ' + result.duplicate_count + ' duplicates detected.');
      setOfxPreview(null);
      setOfxText('');
      setOfxImportKey(createImportAttemptKey());
      await refresh();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'OFX/QFX import failed.');
    } finally {
      setOfxBusy(false);
    }
  };

  const runCsvPreview = async () => {
    if (!csvText.trim()) {
      setError('Paste CSV content including its header row.');
      return;
    }
    setCsvBusy(true);
    setError(null);
    try {
      const result = await previewCsv(csvText, csvMapping());
      setCsvPreview(result);
    } catch (cause) {
      setCsvPreview(null); setCsvImportKey(createImportAttemptKey());
      setError(cause instanceof Error ? cause.message : 'CSV preview failed.');
    } finally {
      setCsvBusy(false);
    }
  };

  const confirmCsvImport = async () => {
    if (!csvPreview?.can_import) return;
    setCsvBusy(true);
    setError(null);
    try {
      const result = await importCsv({
        source_name: csvSource.trim() || 'Bank CSV',
        csv_text: csvText,
        mapping: csvMapping(),
        idempotency_key: csvImportKey,
      });
      setError((result.replayed ? 'Recovered previous import: ' : 'CSV imported: ')
        + result.imported_count + ' rows; ' + result.duplicate_count + ' duplicates detected.');
      setCsvPreview(null); setCsvImportKey(createImportAttemptKey());
      setCsvText('');
      await refresh();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'CSV import failed.');
    } finally {
      setCsvBusy(false);
    }
  };

  const submitImport = async () => {
    const amountValue = parseMajorAmount(amount, currency);
    if (!sourceName.trim() || amountValue === null) {
      setError('Enter a source name and a valid positive amount in ' + currency + '.');
      return;
    }
    setSaving(true);
    setError(null);
    try {
      await importStatement({
        source_name: sourceName.trim(),
        lines: [{
          external_id: externalId.trim(),
          transaction_date: new Date(transactionDate).toISOString(),
          direction,
          amount_minor: amountValue,
          currency,
          reference: reference.trim(),
          description: description.trim(),
        }],
      });
      setAmount('');
      setExternalId('');
      setReference('');
      setDescription('');
      await refresh();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Unable to import statement line.');
    } finally {
      setSaving(false);
    }
  };

  const cancelBatch = async (batch: FinanceStatementImport) => {
    if (!cancelReason.trim()) {
      setError('Enter a reason before cancelling an import batch.');
      return;
    }
    setCancellingImportId(batch.id);
    setError(null);
    try {
      const result = await cancelImport(batch.id, cancelReason.trim());
      setError(result.already_cancelled
        ? 'This import batch was already cancelled.'
        : 'Import batch cancelled. ' + result.cancelled_count + ' statement rows moved to ignored with audit events.');
      await refresh();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Unable to cancel this import batch.');
    } finally {
      setCancellingImportId(null);
    }
  };

  const runAutoMatch = async () => {
    setMatching(true);
    setError(null);
    try {
      const result = await autoMatch();
      await refresh();
      setError('Auto-match result: ' + result.matched + ' matched, ' + result.unmatched + ' unmatched, ' + result.ambiguous + ' ambiguous.');
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Automatic matching failed.');
    } finally {
      setMatching(false);
    }
  };

  const runManualMatch = async (transaction: FinanceReconciliationCandidate) => {
    if (!selectedLine) return;
    setMatching(true);
    setError(null);
    try {
      await manualMatch(selectedLine, transaction.id, reason);
      setSelectedLine(null);
      await refresh();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Manual matching failed.');
    } finally {
      setMatching(false);
    }
  };

  const pending = lines.filter((line) => line.status === 'pending');
  const matched = lines.filter((line) => line.status === 'matched');
  const duplicates = lines.filter((line) => line.status === 'duplicate');

  return (
    <ResponsiveScaffold>
      <ResponsiveContainer maxWidth={1000}>
        <ScrollView contentContainerStyle={styles.content}>
          <AdaptiveHeader title="Bank reconciliation" subtitle="Compare imported statement entries with posted Nexora transactions." />
          <Pressable onPress={() => router.back()} style={styles.back}><Text style={styles.action}>Back to ledger</Text></Pressable>
          {error ? <View style={styles.notice}><Text style={styles.noticeText}>{error}</Text></View> : null}
          <View style={styles.summary}>
            <Metric label="Pending" value={String(pending.length)} />
            <Metric label="Matched" value={String(matched.length)} />
            <Metric label="Duplicates" value={String(duplicates.length)} />
          </View>
          <View style={styles.section}>
            <Text style={styles.heading}>Import bank CSV</Text>
            <Text style={styles.muted}>Paste CSV text with a header row or select a generic debit/credit layout. Maximum 2 MB and 5,000 rows. Opening/closing balance validation is optional.</Text>
            <Field label="Bank / source name" value={csvSource} onChangeText={(value) => { setCsvSource(value); setCsvImportKey(createImportAttemptKey()); }} placeholder="Bank CSV" styles={styles} />
            <Pressable disabled={csvBusy} onPress={() => void pickCsvFile()} style={styles.secondary}>
              <Text style={styles.action}>Choose CSV file from device</Text>
            </Pressable>
            <Text style={styles.muted}>CSV file is read locally for preview; it is sent to the API only when preview/import is requested.</Text>
            <Text style={styles.label}>CSV content</Text>
            <TextInput multiline value={csvText} onChangeText={(value) => { setCsvText(value); setCsvPreview(null); setCsvImportKey(createImportAttemptKey()); }} placeholder="Tanggal,Nominal,Jenis,Keterangan,Referensi\n29/11/2026,125000,Debit,Pembelian,REF-01" textAlignVertical="top" style={styles.csvInput} />
            <Text style={styles.heading}>Import format</Text>
            <View style={styles.row}>
              <Choice active={csvMode === 'single'} label="Amount + direction" onPress={() => { setCsvMode('single'); setCsvPreview(null); setCsvImportKey(createImportAttemptKey()); }} styles={styles} />
              <Choice active={csvMode === 'split'} label="Separate debit / credit" onPress={() => { setCsvMode('split'); setCsvPreview(null); setCsvImportKey(createImportAttemptKey()); }} styles={styles} />
            </View>
            <Text style={styles.muted}>Choose a generic column layout. These are editable mappings, not verified bank-specific formats.</Text>
            <View style={styles.row}>
              <Pressable onPress={() => { setCsvMode('single'); setDateColumn('Tanggal'); setAmountColumn('Nominal'); setDirectionColumn('Jenis'); setDescriptionColumn('Keterangan'); setReferenceColumn('Referensi'); setCsvPreview(null); setCsvImportKey(createImportAttemptKey()); }} style={styles.secondary}><Text style={styles.action}>Generic amount / type</Text></Pressable>
              <Pressable onPress={() => { setCsvMode('split'); setDateColumn('Tanggal'); setDebitColumn('Debit'); setCreditColumn('Kredit'); setDescriptionColumn('Keterangan'); setReferenceColumn('Referensi'); setCsvPreview(null); setCsvImportKey(createImportAttemptKey()); }} style={styles.secondary}><Text style={styles.action}>Generic debit / credit</Text></Pressable>
            </View>
            <Text style={styles.heading}>Column mapping</Text>
            <Field label="Date column (required)" value={dateColumn} onChangeText={setDateColumn} placeholder="Tanggal" styles={styles} />
            {csvMode === 'single' ? <>
              <Field label="Amount column (required)" value={amountColumn} onChangeText={setAmountColumn} placeholder="Nominal" styles={styles} />
              <Field label="Direction column (required)" value={directionColumn} onChangeText={setDirectionColumn} placeholder="Jenis" styles={styles} />
            </> : <>
              <Field label="Debit / expense column" value={debitColumn} onChangeText={setDebitColumn} placeholder="Debit" styles={styles} />
              <Field label="Credit / income column" value={creditColumn} onChangeText={setCreditColumn} placeholder="Kredit" styles={styles} />
            </>}
            <Field label="Description column (optional)" value={descriptionColumn} onChangeText={setDescriptionColumn} placeholder="Keterangan" styles={styles} />
            <Field label="Reference column (optional)" value={referenceColumn} onChangeText={setReferenceColumn} placeholder="Referensi" styles={styles} />
            <Field label="External ID column (optional)" value={externalIdColumn} onChangeText={setExternalIdColumn} placeholder="ID Transaksi" styles={styles} />
            <Field label="Date format (optional)" value={dateFormat} onChangeText={setDateFormat} placeholder="%d/%m/%Y" styles={styles} />
            <Field label="Decimal separator (optional)" value={decimalSeparator} onChangeText={setDecimalSeparator} placeholder=", or ." styles={styles} />
            <Field label="Thousands separator (optional)" value={thousandsSeparator} onChangeText={setThousandsSeparator} placeholder=". or ," styles={styles} />
            <Text style={styles.heading}>Statement balance validation (optional)</Text>
            <Text style={styles.muted}>Enter both balances to check: opening balance + credits − debits = closing balance. A mismatch blocks import.</Text>
            <Field label={'Opening balance (' + currency + ')'} value={openingBalance} onChangeText={(value) => { setOpeningBalance(value); setCsvPreview(null); setCsvImportKey(createImportAttemptKey()); }} placeholder="1000000" keyboardType="numeric" styles={styles} />
            <Field label={'Closing balance (' + currency + ')'} value={closingBalance} onChangeText={(value) => { setClosingBalance(value); setCsvPreview(null); setCsvImportKey(createImportAttemptKey()); }} placeholder="925000" keyboardType="numeric" styles={styles} />
            <Pressable disabled={csvBusy} onPress={() => void runCsvPreview()} style={styles.secondary}>{csvBusy ? <ActivityIndicator color={theme.colors.primary} /> : <Text style={styles.action}>Preview CSV</Text>}</Pressable>
            {csvPreview ? (
              <View style={styles.candidates}>
                <Text style={styles.heading}>Import preview</Text>
                <Text style={styles.muted}>{csvPreview.valid_count} valid · {csvPreview.error_count} invalid · {csvPreview.row_count} total rows</Text>
                <Text style={styles.muted}>Debit: {money(csvPreview.debit_total_minor, currency)} · Credit: {money(csvPreview.credit_total_minor, currency)} · Net: {money(csvPreview.net_movement_minor, currency)}</Text>
                {csvPreview.balance_check ? <Text style={csvPreview.balance_check.is_balanced ? styles.good : styles.bad}>{csvPreview.balance_check.is_balanced ? 'Statement balances reconcile.' : 'Balance mismatch: ' + money(csvPreview.balance_check.difference_minor, currency)}</Text> : null}
                {csvPreview.preview.map((row, index) => <View key={index} style={styles.candidate}><Text style={styles.lineTitle}>{row.description || row.reference || row.direction}</Text><Text style={styles.muted}>{new Date(row.transaction_date).toLocaleString('id-ID')} · {row.direction} · {money(row.amount_minor, currency)}</Text></View>)}
                {csvPreview.errors.map((item) => <Text key={item.row} style={styles.bad}>Row {item.row}: {item.message}</Text>)}
                <Pressable disabled={csvBusy || !csvPreview.can_import} onPress={() => void confirmCsvImport()} style={[styles.primary, !csvPreview.can_import && { opacity: 0.45 }]}>{csvBusy ? <ActivityIndicator color="#fff" /> : <Text style={styles.primaryText}>Confirm and import {csvPreview.valid_count} rows</Text>}</Pressable>
              </View>
            ) : null}
          </View>
          <View style={styles.section}>
            <Text style={styles.heading}>Import OFX / QFX bank statement</Text>
            <Text style={styles.muted}>Import a downloaded OFX/QFX statement. The file is read locally and sent only for preview/import. Statement currency must match this account ({currency}); file limit is 2 MB and 5,000 transactions.</Text>
            <Field label="Bank / source name" value={ofxSource} onChangeText={(value) => { setOfxSource(value); setOfxImportKey(createImportAttemptKey()); }} placeholder="Bank OFX" styles={styles} />
            <Pressable disabled={ofxBusy} onPress={() => void pickOfxFile()} style={styles.secondary}>
              <Text style={styles.action}>Choose .ofx / .qfx file</Text>
            </Pressable>
            <Text style={styles.muted}>{ofxText ? 'Statement file loaded. Preview before importing.' : 'No OFX/QFX file selected.'}</Text>
            <Pressable disabled={ofxBusy || !ofxText} onPress={() => void runOfxPreview()} style={styles.secondary}>
              {ofxBusy ? <ActivityIndicator color={theme.colors.primary} /> : <Text style={styles.action}>Preview OFX / QFX</Text>}
            </Pressable>
            {ofxPreview ? (
              <View style={styles.candidates}>
                <Text style={styles.heading}>OFX / QFX preview</Text>
                <Text style={styles.muted}>{ofxPreview.valid_count} valid · {ofxPreview.error_count} invalid · {ofxPreview.row_count} total transactions</Text>
                <Text style={styles.muted}>Debit: {money(ofxPreview.debit_total_minor, currency)} · Credit: {money(ofxPreview.credit_total_minor, currency)} · Net: {money(ofxPreview.net_movement_minor, currency)}</Text>
                {ofxPreview.preview.map((row, index) => <View key={index} style={styles.candidate}><Text style={styles.lineTitle}>{row.description || row.reference || row.direction}</Text><Text style={styles.muted}>{new Date(row.transaction_date).toLocaleString('id-ID')} · {row.direction} · {money(row.amount_minor, currency)}</Text></View>)}
                {ofxPreview.errors.map((item) => <Text key={item.row} style={styles.bad}>Transaction {item.row}: {item.message}</Text>)}
                <Pressable disabled={ofxBusy || !ofxPreview.can_import} onPress={() => void confirmOfxImport()} style={[styles.primary, !ofxPreview.can_import && { opacity: 0.45 }]}>
                  {ofxBusy ? <ActivityIndicator color="#fff" /> : <Text style={styles.primaryText}>Confirm and import {ofxPreview.valid_count} transactions</Text>}
                </Pressable>
              </View>
            ) : null}
          </View>
          <View style={styles.section}>
            <Text style={styles.heading}>Add statement entry</Text>
            <Text style={styles.muted}>Initial input supports normalized statement rows. CSV/OFX bank-file parsing is a later adapter; this form does not connect directly to a bank.</Text>
            <Field label="Source / bank" value={sourceName} onChangeText={setSourceName} placeholder="Bank or e-wallet name" styles={styles} />
            <Field label="External transaction ID" value={externalId} onChangeText={setExternalId} placeholder="Optional bank transaction ID" styles={styles} />
            <Field label="Transaction date" value={transactionDate} onChangeText={setTransactionDate} placeholder="YYYY-MM-DDTHH:mm" styles={styles} />
            <Text style={styles.label}>Direction</Text>
            <View style={styles.row}>
              <Choice active={direction === 'expense'} label="Expense / debit" onPress={() => setDirection('expense')} styles={styles} />
              <Choice active={direction === 'income'} label="Income / credit" onPress={() => setDirection('income')} styles={styles} />
            </View>
            <Field label={'Amount (' + currency + ')'} value={amount} onChangeText={setAmount} placeholder="250000" keyboardType="numeric" styles={styles} />
            <Field label="Bank reference" value={reference} onChangeText={setReference} placeholder="Optional reference" styles={styles} />
            <Field label="Description" value={description} onChangeText={setDescription} placeholder="Statement description" styles={styles} />
            <Pressable disabled={saving} onPress={() => void submitImport()} style={styles.primary}>{saving ? <ActivityIndicator color="#fff" /> : <Text style={styles.primaryText}>Import statement row</Text>}</Pressable>
          </View>
          <View style={styles.section}>
            <Text style={styles.heading}>Import history</Text>
            <Text style={styles.muted}>Review recent statement batches. Only imported or reconciling batches without matched rows can be cancelled.</Text>
            <Field label="Cancellation reason (required)" value={cancelReason} onChangeText={setCancelReason} placeholder="Explain why this batch is being cancelled" styles={styles} />
            {imports.length === 0 ? <Text style={styles.muted}>No import batches yet.</Text> : imports.map((batch) => (
              <View key={batch.id} style={styles.lineCard}>
                <View style={styles.headerRow}>
                  <Text style={styles.lineTitle}>{batch.source_name}</Text>
                  <Text style={batch.status === 'cancelled' ? styles.bad : batch.status === 'completed' ? styles.good : styles.pending}>{batch.status}</Text>
                </View>
                <Text style={styles.muted}>{batch.imported_count} rows · {new Date(batch.created_at).toLocaleString('id-ID')}</Text>
                {batch.status === 'imported' || batch.status === 'reconciling' ? (
                  <Pressable disabled={cancellingImportId !== null || !cancelReason.trim()} onPress={() => void cancelBatch(batch)} style={styles.secondary}>
                    {cancellingImportId === batch.id ? <ActivityIndicator color={theme.colors.primary} /> : <Text style={styles.action}>Cancel import batch</Text>}
                  </Pressable>
                ) : null}
              </View>
            ))}
          </View>
          <View style={styles.section}>
            <View style={styles.headerRow}><Text style={styles.heading}>Reconciliation queue</Text><Pressable disabled={matching || pending.length === 0} onPress={() => void runAutoMatch()} style={styles.secondary}>{matching ? <ActivityIndicator color={theme.colors.primary} /> : <Text style={styles.action}>Auto-match</Text>}</Pressable></View>
            {loading ? <ActivityIndicator color={theme.colors.primary} /> : lines.length === 0 ? <Text style={styles.muted}>No statement rows imported yet.</Text> : lines.map((line) => (
              <View key={line.id} style={styles.lineCard}>
                <View style={styles.headerRow}>
                  <Text style={styles.lineTitle}>{line.description || line.reference || 'Statement transaction'}</Text>
                  <Text style={line.status === 'matched' ? styles.good : line.status === 'duplicate' ? styles.bad : styles.pending}>{line.status}</Text>
                </View>
                <Text style={styles.muted}>{new Date(line.transaction_date).toLocaleString('id-ID')} · {line.direction}</Text>
                <Text style={styles.amount}>{money(line.amount_minor, currency)}</Text>
                {line.status === 'pending' ? <Pressable onPress={() => setSelectedLine(selectedLine === line.id ? null : line.id)} style={styles.secondary}><Text style={styles.action}>{selectedLine === line.id ? 'Close manual match' : 'Match manually'}</Text></Pressable> : null}
                {selectedLine === line.id ? (
                  <View style={styles.candidates}>
                    <Text style={styles.label}>Select the corresponding internal transaction</Text>
                    <Field label="Audit reason" value={reason} onChangeText={setReason} placeholder="Reason for manual match" styles={styles} />
                    {candidates.filter((item) => item.direction === line.direction && item.amount_minor === line.amount_minor && item.currency === line.currency).map((item) => (
                      <Pressable key={item.id} disabled={matching} onPress={() => void runManualMatch(item)} style={styles.candidate}>
                        <Text style={styles.lineTitle}>{item.description || 'Internal transaction'}</Text>
                        <Text style={styles.muted}>{new Date(item.occurred_at).toLocaleString('id-ID')} · {item.reference || 'No reference'}</Text>
                        <Text style={styles.amount}>{money(item.amount_minor, currency)}</Text>
                      </Pressable>
                    ))}
                    {candidates.filter((item) => item.direction === line.direction && item.amount_minor === line.amount_minor && item.currency === line.currency).length === 0 ? <Text style={styles.muted}>No exact amount and direction candidate is available.</Text> : null}
                  </View>
                ) : null}
              </View>
            ))}
          </View>
          <Text style={styles.footnote}>A match records a link and audit event. It does not create, edit, or post a financial transaction or journal.</Text>
        </ScrollView>
      </ResponsiveContainer>
    </ResponsiveScaffold>
  );
}

function Field({ label, value, onChangeText, placeholder, keyboardType = 'default', styles }: {
  label: string; value: string; onChangeText: (value: string) => void; placeholder: string;
  keyboardType?: 'default' | 'numeric'; styles: ReturnType<typeof createStyles>;
}) {
  return <View style={styles.field}><Text style={styles.label}>{label}</Text><TextInput value={value} onChangeText={onChangeText} placeholder={placeholder} keyboardType={keyboardType} style={styles.input} /></View>;
}

function Choice({ active, label, onPress, styles }: { active: boolean; label: string; onPress: () => void; styles: ReturnType<typeof createStyles> }) {
  return <Pressable onPress={onPress} style={[styles.choice, active && styles.choiceActive]}><Text style={active ? styles.action : styles.label}>{label}</Text></Pressable>;
}

function Metric({ label, value }: { label: string; value: string }) {
  return <View style={{ alignItems: 'center', flex: 1 }}><Text style={{ fontSize: 22, fontWeight: '900' }}>{value}</Text><Text style={{ fontSize: 12 }}>{label}</Text></View>;
}

function createStyles(theme: ReturnType<typeof useTheme>['theme']) {
  return StyleSheet.create({
    content: { paddingTop: 20, paddingBottom: 40, gap: 16 },
    back: { alignSelf: 'flex-start', paddingVertical: 8 },
    action: { color: theme.colors.primary, fontWeight: '800' },
    section: { padding: 16, gap: 12, borderWidth: 1, borderColor: theme.colors.border, borderRadius: 16, backgroundColor: theme.colors.surface },
    heading: { color: theme.colors.text, fontSize: 18, fontWeight: '900' },
    muted: { color: theme.colors.muted, fontSize: 12, lineHeight: 18 },
    label: { color: theme.colors.textSecondary, fontSize: 12, fontWeight: '700' },
    field: { gap: 6 },
    csvInput: { minHeight: 150, maxHeight: 280, borderWidth: 1, borderColor: theme.colors.border, borderRadius: 10, padding: 12, color: theme.colors.text, backgroundColor: theme.colors.background },
    input: { borderWidth: 1, borderColor: theme.colors.border, borderRadius: 10, paddingHorizontal: 12, paddingVertical: 10, color: theme.colors.text, backgroundColor: theme.colors.background },
    row: { flexDirection: 'row', gap: 8 },
    choice: { flex: 1, borderWidth: 1, borderColor: theme.colors.border, borderRadius: 10, padding: 10, alignItems: 'center' },
    choiceActive: { borderColor: theme.colors.primary, backgroundColor: theme.colors.primary + '14' },
    primary: { minHeight: 44, borderRadius: 11, backgroundColor: theme.colors.primary, alignItems: 'center', justifyContent: 'center', paddingHorizontal: 16 },
    primaryText: { color: '#fff', fontWeight: '800' },
    secondary: { alignSelf: 'flex-start', borderWidth: 1, borderColor: theme.colors.border, borderRadius: 10, paddingHorizontal: 12, paddingVertical: 8 },
    summary: { flexDirection: 'row', borderWidth: 1, borderColor: theme.colors.border, borderRadius: 14, padding: 14, backgroundColor: theme.colors.surface },
    headerRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 8 },
    lineCard: { borderWidth: 1, borderColor: theme.colors.border, borderRadius: 12, padding: 12, gap: 8 },
    lineTitle: { color: theme.colors.text, fontSize: 14, fontWeight: '800', flex: 1 },
    amount: { color: theme.colors.text, fontSize: 15, fontWeight: '900' },
    good: { color: theme.colors.success, fontSize: 11, fontWeight: '900' },
    bad: { color: theme.colors.danger, fontSize: 11, fontWeight: '900' },
    pending: { color: theme.colors.primary, fontSize: 11, fontWeight: '900' },
    candidates: { gap: 10, paddingTop: 8 },
    candidate: { borderWidth: 1, borderColor: theme.colors.border, borderRadius: 10, padding: 10, gap: 4 },
    notice: { borderWidth: 1, borderColor: theme.colors.border, borderRadius: 10, padding: 12, backgroundColor: theme.colors.surface },
    noticeText: { color: theme.colors.text, fontSize: 12 },
    footnote: { color: theme.colors.muted, fontSize: 11, lineHeight: 17 },
  });
}
