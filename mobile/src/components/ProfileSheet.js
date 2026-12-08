import { useEffect, useState } from 'react';
import { KeyboardAvoidingView, Modal, Platform, Pressable, ScrollView, StyleSheet, Switch, Text, View } from 'react-native';
import { colors, fonts } from '../theme';
import { EMPTY_PROFILE } from '../storage';
import { Field, Glass, LinkButton, Notice, PrimaryButton } from './ui';

function Toggle({ label, value, onChange }) {
  return (
    <View style={styles.toggle}>
      <Text style={styles.toggleLabel}>{label}</Text>
      <Switch value={value} onValueChange={onChange} trackColor={{ false: '#24474A', true: colors.mintDeep }}
        thumbColor={value ? colors.mint : '#C9DAD8'} />
    </View>
  );
}

export default function ProfileSheet({ visible, profile, onSave, onClose }) {
  const [draft, setDraft] = useState({ ...profile, age: '', allergyText: '' });
  const [error, setError] = useState(null);

  useEffect(() => {
    if (visible) {
      setDraft({ ...profile, age: profile.age_years == null ? '' : String(profile.age_years),
        allergyText: profile.allergies.join(', ') });
      setError(null);
    }
  }, [visible, profile]);

  const save = () => {
    const age = draft.age.trim();
    if (age && !/^\d{1,3}$/.test(age)) return setError('L\'âge doit être un nombre.');
    if (age && Number(age) > 120) return setError('Âge invalide.');
    onSave({
      pregnant: draft.pregnant,
      breastfeeding: draft.breastfeeding,
      age_years: age ? Number(age) : null,
      allergies: draft.allergyText.split(',').map((a) => a.trim()).filter(Boolean),
    });
  };

  return (
    <Modal visible={visible} transparent animationType="slide" onRequestClose={onClose}>
      <KeyboardAvoidingView style={styles.backdrop} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
        <Pressable style={StyleSheet.absoluteFill} onPress={onClose} />
        <Glass style={styles.sheet}>
          <ScrollView keyboardShouldPersistTaps="handled">
            <View style={styles.handle} />
            <Text style={styles.title}>Profil patient</Text>
            <Text style={styles.subtitle}>
              Facultatif. Ces informations restent sur cet appareil et sont envoyées avec vos questions pour écarter
              les substituts déconseillés.
            </Text>
            <Toggle label="Enceinte" value={draft.pregnant} onChange={(v) => setDraft({ ...draft, pregnant: v })} />
            <Toggle label="Allaitement" value={draft.breastfeeding}
              onChange={(v) => setDraft({ ...draft, breastfeeding: v })} />
            <Field icon="calendar-outline" label="Âge (années)" value={draft.age} keyboardType="number-pad"
              maxLength={3} onChangeText={(v) => setDraft({ ...draft, age: v })} placeholder="Non renseigné"
              style={styles.gap} />
            <Field icon="alert-circle-outline" label="Allergies (séparées par des virgules)" value={draft.allergyText}
              onChangeText={(v) => setDraft({ ...draft, allergyText: v })} placeholder="pénicilline, aspirine"
              style={styles.gap} />
            {error ? <Notice kind="error" style={styles.gap}>{error}</Notice> : null}
            <PrimaryButton title="Enregistrer" onPress={save} style={{ marginTop: 22 }} />
            <LinkButton title="Effacer le profil" color={colors.muted} style={styles.clear}
              onPress={() => onSave(EMPTY_PROFILE)} />
          </ScrollView>
        </Glass>
      </KeyboardAvoidingView>
    </Modal>
  );
}

const styles = StyleSheet.create({
  backdrop: { flex: 1, backgroundColor: 'rgba(1, 10, 13, 0.6)', justifyContent: 'flex-end' },
  sheet: { backgroundColor: '#072A30', borderBottomLeftRadius: 0, borderBottomRightRadius: 0, padding: 22,
    paddingBottom: 30, width: '100%', maxWidth: 560, alignSelf: 'center', maxHeight: '90%' },
  handle: { width: 42, height: 4, borderRadius: 2, backgroundColor: colors.border, alignSelf: 'center', marginBottom: 16 },
  title: { color: colors.text, fontFamily: fonts.bold, fontSize: 20 },
  subtitle: { color: colors.muted, fontFamily: fonts.medium, fontSize: 13.5, lineHeight: 20, marginTop: 6, marginBottom: 8 },
  toggle: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingVertical: 12,
    borderBottomWidth: 1, borderBottomColor: 'rgba(255,255,255,0.06)' },
  toggleLabel: { color: colors.text, fontFamily: fonts.semi, fontSize: 15 },
  gap: { marginTop: 14 },
  clear: { alignSelf: 'center', marginTop: 16 },
});
