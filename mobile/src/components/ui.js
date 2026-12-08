import { useState } from 'react';
import { ActivityIndicator, Pressable, StyleSheet, Text, TextInput, View } from 'react-native';
import { BlurView } from 'expo-blur';
import { LinearGradient } from 'expo-linear-gradient';
import { Ionicons } from '@expo/vector-icons';
import { colors, fonts, noOutline } from '../theme';

export function Glass({ style, children, intensity = 40 }) {
  return (
    <BlurView intensity={intensity} tint="dark" style={[styles.glass, style]}>
      {children}
    </BlurView>
  );
}

export function Field({ icon, label, secure, style, ...input }) {
  const [hidden, setHidden] = useState(true);
  const [focused, setFocused] = useState(false);
  return (
    <View style={style}>
      {label ? <Text style={styles.label}>{label}</Text> : null}
      <View style={[styles.field, focused && styles.fieldFocused]}>
        {icon ? <Ionicons name={icon} size={18} color={focused ? colors.mint : colors.muted} /> : null}
        <TextInput placeholderTextColor={colors.faint} style={[styles.input, noOutline]} secureTextEntry={secure && hidden}
          onFocus={() => setFocused(true)} onBlur={() => setFocused(false)} autoCorrect={false} {...input} />
        {secure ? (
          <Pressable onPress={() => setHidden(!hidden)} hitSlop={10} accessibilityLabel="Afficher le mot de passe">
            <Ionicons name={hidden ? 'eye-outline' : 'eye-off-outline'} size={18} color={colors.muted} />
          </Pressable>
        ) : null}
      </View>
    </View>
  );
}

export function PrimaryButton({ title, onPress, busy, disabled, style }) {
  return (
    <Pressable onPress={onPress} disabled={busy || disabled}
      style={({ pressed }) => [style, { opacity: disabled ? 0.5 : pressed ? 0.85 : 1 }]}>
      <LinearGradient colors={[colors.mint, '#2DD4BF', colors.mintDeep]} start={{ x: 0, y: 0 }} end={{ x: 1, y: 1 }}
        style={styles.primary}>
        {busy ? <ActivityIndicator color={colors.ink} /> : <Text style={styles.primaryText}>{title}</Text>}
      </LinearGradient>
    </Pressable>
  );
}

export function LinkButton({ title, onPress, style, color = colors.mint }) {
  return (
    <Pressable onPress={onPress} hitSlop={8} style={({ pressed }) => [style, { opacity: pressed ? 0.6 : 1 }]}>
      <Text style={[styles.link, { color }]}>{title}</Text>
    </Pressable>
  );
}

export function IconButton({ name, onPress, size = 20, color = colors.text, label, style }) {
  return (
    <Pressable onPress={onPress} hitSlop={8} accessibilityLabel={label}
      style={({ pressed }) => [styles.iconButton, style, pressed && { backgroundColor: colors.glassLight }]}>
      <Ionicons name={name} size={size} color={color} />
    </Pressable>
  );
}

export function Notice({ kind = 'info', children, style }) {
  const tone = kind === 'error' ? colors.danger : kind === 'warning' ? colors.amber : colors.mint;
  const icon = kind === 'error' ? 'alert-circle-outline' : kind === 'warning' ? 'warning-outline' : 'information-circle-outline';
  return (
    <View style={[styles.notice, { borderColor: `${tone}55`, backgroundColor: `${tone}14` }, style]}>
      <Ionicons name={icon} size={17} color={tone} style={{ marginTop: 1 }} />
      <Text style={styles.noticeText}>{children}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  glass: {
    backgroundColor: 'rgba(6, 30, 36, 0.55)',
    borderColor: 'rgba(148, 230, 214, 0.22)',
    borderWidth: 1,
    borderRadius: 24,
    overflow: 'hidden',
  },
  label: { color: colors.muted, fontFamily: fonts.semi, fontSize: 12, marginBottom: 6, letterSpacing: 0.4 },
  field: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
    borderWidth: 1,
    borderColor: colors.border,
    backgroundColor: 'rgba(0, 0, 0, 0.22)',
    borderRadius: 14,
    paddingHorizontal: 14,
    height: 50,
  },
  fieldFocused: { borderColor: `${colors.mint}99`, backgroundColor: 'rgba(94, 234, 212, 0.05)' },
  input: { flex: 1, color: colors.text, fontFamily: fonts.medium, fontSize: 15, height: '100%' },
  primary: { height: 52, borderRadius: 14, alignItems: 'center', justifyContent: 'center' },
  primaryText: { color: colors.ink, fontFamily: fonts.bold, fontSize: 16, letterSpacing: 0.2 },
  link: { fontFamily: fonts.semi, fontSize: 14 },
  iconButton: { width: 40, height: 40, borderRadius: 12, alignItems: 'center', justifyContent: 'center' },
  notice: { flexDirection: 'row', gap: 10, borderWidth: 1, borderRadius: 14, padding: 12 },
  noticeText: { flex: 1, color: colors.text, fontFamily: fonts.medium, fontSize: 13.5, lineHeight: 20 },
});
