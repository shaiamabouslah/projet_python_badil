import { useEffect, useRef, useState } from 'react';
import { Animated, KeyboardAvoidingView, Platform, ScrollView, StyleSheet, Text, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { api } from '../api';
import Logo from '../components/Logo';
import { Field, Glass, LinkButton, Notice, PrimaryButton } from '../components/ui';
import { colors, fonts, nativeDriver } from '../theme';

const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;
const MIN_PASSWORD = 8;
const DEMO_CODE = 'Si un compte existe pour cette adresse, un code à 6 chiffres a été envoyé. '
  + 'Mode démo : le code s\'affiche dans la console du serveur.';

const MODES = {
  login: { title: 'Connexion', subtitle: 'Retrouvez vos discussions.', action: 'Se connecter' },
  register: { title: 'Créer un compte', subtitle: 'Gratuit, en quelques secondes.', action: 'Créer mon compte' },
  forgot: { title: 'Mot de passe oublié', subtitle: 'Recevez un code de réinitialisation.', action: 'Envoyer le code' },
  reset: { title: 'Nouveau mot de passe', subtitle: 'Saisissez le code reçu.', action: 'Changer le mot de passe' },
};

function validate(mode, form) {
  if (!EMAIL_RE.test(form.email.trim())) return 'Adresse e-mail invalide.';
  if (mode === 'register' && !form.name.trim()) return 'Indiquez votre prénom.';
  if (mode === 'login' && !form.password) return 'Saisissez votre mot de passe.';
  if (mode === 'reset' && !/^\d{6}$/.test(form.code.trim())) return 'Le code contient 6 chiffres.';
  if (mode === 'register' || mode === 'reset') {
    if (form.password.length < MIN_PASSWORD) return `Le mot de passe doit contenir au moins ${MIN_PASSWORD} caractères.`;
    if (form.password !== form.confirm) return 'Les deux mots de passe ne correspondent pas.';
  }
  return null;
}

export default function AuthScreen({ onSignedIn, notice }) {
  const insets = useSafeAreaInsets();
  const [mode, setMode] = useState('login');
  const [form, setForm] = useState({ name: '', email: '', password: '', confirm: '', code: '' });
  const [error, setError] = useState(null);
  const [info, setInfo] = useState(notice || null);
  const [busy, setBusy] = useState(false);
  const appear = useRef(new Animated.Value(0)).current;

  useEffect(() => {
    appear.setValue(0);
    Animated.spring(appear, { toValue: 1, useNativeDriver: nativeDriver, friction: 8, tension: 60 }).start();
  }, [mode, appear]);

  const set = (key) => (value) => setForm((f) => ({ ...f, [key]: value }));

  const switchTo = (next, message = null) => {
    setMode(next);
    setError(null);
    setInfo(message);
  };

  const submit = async () => {
    const problem = validate(mode, form);
    if (problem) return setError(problem);
    setBusy(true);
    setError(null);
    const email = form.email.trim();
    try {
      if (mode === 'login') onSignedIn(await api.login(email, form.password));
      else if (mode === 'register') onSignedIn(await api.register(email, form.name.trim(), form.password));
      else if (mode === 'forgot') {
        await api.forgot(email);
        setForm((f) => ({ ...f, password: '', confirm: '', code: '' }));
        switchTo('reset', DEMO_CODE);
      } else {
        await api.reset(email, form.code.trim(), form.password);
        setForm((f) => ({ ...f, password: '', confirm: '', code: '' }));
        switchTo('login', 'Mot de passe modifié. Vous pouvez vous connecter.');
      }
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };

  const copy = MODES[mode];
  const lift = appear.interpolate({ inputRange: [0, 1], outputRange: [24, 0] });
  const needsPassword = mode !== 'forgot';
  const choosesPassword = mode === 'register' || mode === 'reset';

  return (
    <KeyboardAvoidingView style={styles.flex} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
      <ScrollView contentContainerStyle={[styles.scroll, { paddingTop: insets.top + 32, paddingBottom: insets.bottom + 24 }]}
        keyboardShouldPersistTaps="handled">
        <View style={styles.brand}>
          <Logo size={68} />
          <View style={styles.wordmark}>
            <Text style={styles.name}>Badil</Text>
            <Text style={styles.arabic}>بديل</Text>
          </View>
          <Text style={styles.tagline}>Le bon substitut à votre médicament, vérifié et expliqué.</Text>
        </View>

        <Animated.View style={{ opacity: appear, transform: [{ translateY: lift }] }}>
          <Glass style={styles.card}>
            <Text style={styles.title}>{copy.title}</Text>
            <Text style={styles.subtitle}>{copy.subtitle}</Text>

            {info ? <Notice style={styles.gap}>{info}</Notice> : null}

            {mode === 'register' ? (
              <Field icon="person-outline" label="Prénom" value={form.name} onChangeText={set('name')}
                placeholder="Amel" autoCapitalize="words" style={styles.gap} />
            ) : null}
            <Field icon="mail-outline" label="E-mail" value={form.email} onChangeText={set('email')}
              placeholder="vous@exemple.tn" keyboardType="email-address" autoCapitalize="none"
              autoComplete="email" editable={mode !== 'reset'} onSubmitEditing={mode === 'forgot' ? submit : undefined}
              style={styles.gap} />
            {mode === 'reset' ? (
              <Field icon="keypad-outline" label="Code à 6 chiffres" value={form.code} onChangeText={set('code')}
                placeholder="123456" keyboardType="number-pad" maxLength={6} style={styles.gap} />
            ) : null}
            {needsPassword ? (
              <Field icon="lock-closed-outline" label={mode === 'reset' ? 'Nouveau mot de passe' : 'Mot de passe'}
                value={form.password} onChangeText={set('password')} secure
                placeholder={choosesPassword ? `${MIN_PASSWORD} caractères minimum` : '••••••••'}
                autoCapitalize="none" onSubmitEditing={choosesPassword ? undefined : submit} style={styles.gap} />
            ) : null}
            {choosesPassword ? (
              <Field icon="lock-closed-outline" label="Confirmer le mot de passe" value={form.confirm}
                onChangeText={set('confirm')} secure autoCapitalize="none" onSubmitEditing={submit} style={styles.gap} />
            ) : null}

            {mode === 'login' ? (
              <LinkButton title="Mot de passe oublié ?" onPress={() => switchTo('forgot')} style={styles.forgot} />
            ) : null}

            {error ? <Notice kind="error" style={styles.gap}>{error}</Notice> : null}

            <PrimaryButton title={copy.action} onPress={submit} busy={busy} style={styles.submit} />

            <View style={styles.switchRow}>
              {mode === 'login' ? (
                <>
                  <Text style={styles.switchText}>Pas encore de compte ?</Text>
                  <LinkButton title="Créer un compte" onPress={() => switchTo('register')} />
                </>
              ) : (
                <LinkButton title="Retour à la connexion" onPress={() => switchTo('login')} />
              )}
            </View>
          </Glass>
        </Animated.View>

        <Text style={styles.footer}>
          Badil ne remplace pas l'avis de votre pharmacien ou de votre médecin.
        </Text>
      </ScrollView>
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1 },
  scroll: { flexGrow: 1, justifyContent: 'center', paddingHorizontal: 20, width: '100%', maxWidth: 440, alignSelf: 'center' },
  brand: { alignItems: 'center', marginBottom: 28 },
  wordmark: { flexDirection: 'row', alignItems: 'baseline', gap: 10, marginTop: 14 },
  name: { color: colors.text, fontFamily: fonts.heavy, fontSize: 38, letterSpacing: -1 },
  arabic: { color: colors.amber, fontSize: 26, fontWeight: '700' },
  tagline: { color: colors.muted, fontFamily: fonts.medium, fontSize: 15, textAlign: 'center', marginTop: 6, lineHeight: 22 },
  card: { padding: 22 },
  title: { color: colors.text, fontFamily: fonts.bold, fontSize: 22 },
  subtitle: { color: colors.muted, fontFamily: fonts.medium, fontSize: 14, marginTop: 4, marginBottom: 4 },
  gap: { marginTop: 14 },
  forgot: { alignSelf: 'flex-end', marginTop: 12 },
  submit: { marginTop: 20 },
  switchRow: { flexDirection: 'row', justifyContent: 'center', alignItems: 'center', gap: 6, marginTop: 18, flexWrap: 'wrap' },
  switchText: { color: colors.muted, fontFamily: fonts.medium, fontSize: 14 },
  footer: { color: colors.faint, fontFamily: fonts.medium, fontSize: 12, textAlign: 'center', marginTop: 24 },
});
