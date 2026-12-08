import { useEffect, useState } from 'react';
import { KeyboardAvoidingView, Modal, Platform, Pressable, StyleSheet, Text, View } from 'react-native';
import { colors, fonts } from '../theme';
import { Field, Glass, LinkButton, PrimaryButton } from './ui';

function Dialog({ visible, onClose, children }) {
  return (
    <Modal visible={visible} transparent animationType="fade" onRequestClose={onClose}>
      <KeyboardAvoidingView style={styles.backdrop} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
        <Pressable style={StyleSheet.absoluteFill} onPress={onClose} />
        <Glass style={styles.card}>{children}</Glass>
      </KeyboardAvoidingView>
    </Modal>
  );
}

export function PromptDialog({ visible, title, initial, maxLength, onSubmit, onClose }) {
  const [value, setValue] = useState(initial || '');
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (visible) setValue(initial || '');
  }, [visible, initial]);
  const submit = async () => {
    if (!value.trim()) return;
    setBusy(true);
    try {
      await onSubmit(value.trim());
    } finally {
      setBusy(false);
    }
  };
  return (
    <Dialog visible={visible} onClose={onClose}>
      <Text style={styles.title}>{title}</Text>
      <Field value={value} onChangeText={setValue} maxLength={maxLength} autoFocus onSubmitEditing={submit}
        style={{ marginTop: 14 }} />
      <View style={styles.actions}>
        <LinkButton title="Annuler" onPress={onClose} color={colors.muted} />
        <PrimaryButton title="Enregistrer" onPress={submit} busy={busy} disabled={!value.trim()} style={styles.action} />
      </View>
    </Dialog>
  );
}

export function ConfirmDialog({ visible, title, message, confirm, onConfirm, onClose }) {
  const [busy, setBusy] = useState(false);
  const run = async () => {
    setBusy(true);
    try {
      await onConfirm();
    } finally {
      setBusy(false);
    }
  };
  return (
    <Dialog visible={visible} onClose={onClose}>
      <Text style={styles.title}>{title}</Text>
      {message ? <Text style={styles.message}>{message}</Text> : null}
      <View style={styles.actions}>
        <LinkButton title="Annuler" onPress={onClose} color={colors.muted} />
        <Pressable onPress={run} disabled={busy} style={({ pressed }) => [styles.danger, pressed && { opacity: 0.8 }]}>
          <Text style={styles.dangerText}>{busy ? '…' : confirm}</Text>
        </Pressable>
      </View>
    </Dialog>
  );
}

const styles = StyleSheet.create({
  backdrop: { flex: 1, backgroundColor: 'rgba(1, 10, 13, 0.7)', justifyContent: 'center', padding: 20 },
  card: { padding: 22, width: '100%', maxWidth: 420, alignSelf: 'center', backgroundColor: '#072A30' },
  title: { color: colors.text, fontFamily: fonts.bold, fontSize: 18 },
  message: { color: colors.muted, fontFamily: fonts.medium, fontSize: 14, lineHeight: 21, marginTop: 8 },
  actions: { flexDirection: 'row', justifyContent: 'flex-end', alignItems: 'center', gap: 18, marginTop: 22 },
  action: { minWidth: 140 },
  danger: { backgroundColor: `${colors.danger}22`, borderColor: `${colors.danger}88`, borderWidth: 1, borderRadius: 14,
    height: 48, paddingHorizontal: 20, alignItems: 'center', justifyContent: 'center' },
  dangerText: { color: colors.danger, fontFamily: fonts.bold, fontSize: 15 },
});
