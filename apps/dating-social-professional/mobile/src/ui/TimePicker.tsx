import { Pressable, StyleSheet, Text, TextInput, View } from 'react-native';
import { datingColors, datingRadii } from './tokens';

type TimePickerProps = {
  value: string;
  onChange: (value: string) => void;
  label?: string;
};

const suggestedTimes = ['09:00', '10:00', '12:00', '14:00', '16:00', '18:00', '19:00', '20:00'];

export function TimePicker({ value, onChange, label = 'Waktu lokal' }: TimePickerProps) {
  return (
    <View style={styles.container}>
      <TextInput
        accessibilityLabel={label}
        value={value}
        onChangeText={onChange}
        placeholder="HH:MM, contoh 16:30"
        placeholderTextColor={datingColors.textSecondary}
        style={styles.input}
        keyboardType="numbers-and-punctuation"
        autoCapitalize="none"
        autoCorrect={false}
        maxLength={5}
      />
      <Text style={styles.hint}>Pilih waktu yang disarankan atau masukkan waktu 24 jam.</Text>
      <View style={styles.presets}>
        {suggestedTimes.map((time) => (
          <Pressable
            key={time}
            accessibilityRole="button"
            accessibilityState={{ selected: value === time }}
            onPress={() => onChange(time)}
            style={[styles.preset, value === time && styles.presetSelected]}
          >
            <Text style={[styles.presetText, value === time && styles.presetSelectedText]}>{time}</Text>
          </Pressable>
        ))}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { gap: 8 },
  input: { minHeight: 46, borderWidth: 1, borderColor: datingColors.border, borderRadius: datingRadii.md, paddingHorizontal: 12, color: datingColors.text, backgroundColor: datingColors.background, fontSize: 13 },
  hint: { color: datingColors.textSecondary, fontSize: 10, lineHeight: 15 },
  presets: { flexDirection: 'row', flexWrap: 'wrap', gap: 7 },
  preset: { minWidth: 58, minHeight: 34, paddingHorizontal: 10, borderRadius: datingRadii.pill, borderWidth: 1, borderColor: datingColors.border, backgroundColor: datingColors.background, alignItems: 'center', justifyContent: 'center' },
  presetSelected: { borderColor: datingColors.primary, backgroundColor: datingColors.accentSoft },
  presetText: { color: datingColors.textSecondary, fontSize: 11, fontWeight: '800' },
  presetSelectedText: { color: datingColors.primary },
});
