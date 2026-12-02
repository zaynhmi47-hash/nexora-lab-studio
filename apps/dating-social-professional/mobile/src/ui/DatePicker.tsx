import { useEffect, useMemo, useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { datingColors, datingRadii } from './tokens';

type DatePickerProps = {
  value: string;
  onChange: (value: string) => void;
  label?: string;
};

const weekdays = ['Min', 'Sen', 'Sel', 'Rab', 'Kam', 'Jum', 'Sab'];

function formatDate(value: Date): string {
  const year = value.getFullYear();
  const month = String(value.getMonth() + 1).padStart(2, '0');
  const day = String(value.getDate()).padStart(2, '0');
  return `${year}-${month}-${day}`;
}

function parseDate(value: string): Date | null {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return null;
  const [year, month, day] = value.split('-').map(Number);
  if (year < 1000 || year > 9999 || month < 1 || month > 12 || day < 1 || day > 31) return null;\n  const parsed = new Date(year, month - 1, day, 12);
  if (parsed.getFullYear() !== year || parsed.getMonth() !== month - 1 || parsed.getDate() !== day) return null;
  return parsed;
}

export function DatePicker({ value, onChange, label = 'Pilih tanggal' }: DatePickerProps) {
  const today = formatDate(new Date());
  const selectedDate = parseDate(value);
  const [visibleMonth, setVisibleMonth] = useState(() => {
    const initial = selectedDate ?? new Date();
    return new Date(initial.getFullYear(), initial.getMonth(), 1);
  });
  useEffect(() => {\n    if (selectedDate) setVisibleMonth(new Date(selectedDate.getFullYear(), selectedDate.getMonth(), 1));\n  }, [value]);\n  const year = visibleMonth.getFullYear();
  const month = visibleMonth.getMonth();
  const monthLabel = visibleMonth.toLocaleDateString('id-ID', { month: 'long', year: 'numeric' });
  const calendarCells = useMemo(() => {
    const firstWeekday = new Date(year, month, 1).getDay();
    const daysInMonth = new Date(year, month + 1, 0).getDate();
    return [
      ...Array.from({ length: firstWeekday }, () => null),
      ...Array.from({ length: daysInMonth }, (_, index) => index + 1),
    ];
  }, [month, year]);

  const moveMonth = (amount: number) => {
    setVisibleMonth(new Date(year, month + amount, 1));
  };

  return (
    <View style={styles.container} accessibilityLabel={label}>
      <View style={styles.selectedRow}>
        <Ionicons name="calendar-outline" size={17} color={datingColors.primary} />
        <Text style={styles.selectedText}>
          {selectedDate
            ? selectedDate.toLocaleDateString('id-ID', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' })
            : 'Belum ada tanggal dipilih'}
        </Text>
      </View>
      <View style={styles.monthRow}>
        <Pressable
          accessibilityRole="button"
          accessibilityLabel="Bulan sebelumnya"
          onPress={() => moveMonth(-1)}
          style={styles.monthButton}
        >
          <Ionicons name="chevron-back" size={18} color={datingColors.text} />
        </Pressable>
        <Text style={styles.monthLabel}>{monthLabel}</Text>
        <Pressable
          accessibilityRole="button"
          accessibilityLabel="Bulan berikutnya"
          onPress={() => moveMonth(1)}
          style={styles.monthButton}
        >
          <Ionicons name="chevron-forward" size={18} color={datingColors.text} />
        </Pressable>
      </View>
      <View style={styles.grid}>
        {weekdays.map((day) => (
          <View key={day} style={styles.cell}>
            <Text style={styles.weekday}>{day}</Text>
          </View>
        ))}
        {calendarCells.map((day, index) => {
          if (day === null) return <View key={`empty-${index}`} style={styles.cell} />;
          const dateValue = formatDate(new Date(year, month, day, 12));
          const isSelected = value === dateValue;
          const isDisabled = dateValue < today;
          return (
            <View key={dateValue} style={styles.cell}>
              <Pressable
                accessibilityRole="button"
                accessibilityLabel={new Date(year, month, day, 12).toLocaleDateString('id-ID', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' })}
                accessibilityState={{ selected: isSelected, disabled: isDisabled }}
                disabled={isDisabled}
                onPress={() => onChange(dateValue)}
                style={[styles.dayButton, isSelected && styles.daySelected, isDisabled && styles.dayDisabled]}
              >
                <Text style={[styles.dayText, isSelected && styles.daySelectedText, isDisabled && styles.dayDisabledText]}>
                  {day}
                </Text>
              </Pressable>
            </View>
          );
        })}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { gap: 12 },
  selectedRow: { minHeight: 38, flexDirection: 'row', alignItems: 'center', gap: 8 },
  selectedText: { flex: 1, color: datingColors.text, fontSize: 12, fontWeight: '800' },
  monthRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  monthButton: { width: 36, height: 36, borderRadius: datingRadii.pill, backgroundColor: datingColors.surfaceMuted, alignItems: 'center', justifyContent: 'center' },
  monthLabel: { color: datingColors.text, fontSize: 13, fontWeight: '900', textTransform: 'capitalize' },
  grid: { flexDirection: 'row', flexWrap: 'wrap' },
  cell: { width: '14.2857%', minHeight: 40, alignItems: 'center', justifyContent: 'center' },
  weekday: { color: datingColors.textSecondary, fontSize: 10, fontWeight: '800' },
  dayButton: { width: 34, height: 34, borderRadius: datingRadii.pill, alignItems: 'center', justifyContent: 'center' },
  daySelected: { backgroundColor: datingColors.primary },
  dayDisabled: { opacity: 0.35 },
  dayText: { color: datingColors.text, fontSize: 12, fontWeight: '700' },
  daySelectedText: { color: datingColors.white, fontWeight: '900' },
  dayDisabledText: { color: datingColors.textSecondary },
});
