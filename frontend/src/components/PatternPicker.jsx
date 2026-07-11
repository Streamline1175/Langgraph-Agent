import { Pressable, StyleSheet, Text, View } from 'react-native';
import { colors } from '../theme';

export default function PatternPicker({ patterns, value, onChange, disabled }) {
  return (
    <View style={styles.wrap}>
      {patterns.map((p) => {
        const active = p.id === value;
        return (
          <Pressable
            key={p.id}
            disabled={disabled}
            onPress={() => onChange(p.id)}
            style={[styles.chip, active && styles.chipActive, disabled && styles.chipDisabled]}
          >
            <Text style={[styles.label, active && styles.labelActive]}>{p.label}</Text>
          </Pressable>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  chip: {
    borderWidth: 1,
    borderColor: colors.border,
    backgroundColor: colors.panel,
    borderRadius: 999,
    paddingHorizontal: 12,
    paddingVertical: 6,
  },
  chipActive: { backgroundColor: colors.accentSoft, borderColor: colors.accent },
  chipDisabled: { opacity: 0.5 },
  label: { color: colors.textDim, fontSize: 12, fontWeight: '600' },
  labelActive: { color: colors.accent },
});
