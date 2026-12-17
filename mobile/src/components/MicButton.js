import { useEffect, useRef, useState } from 'react';
import { ActivityIndicator, Animated, Platform, Pressable, StyleSheet, Text, View } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import {
  RecordingPresets, requestRecordingPermissionsAsync, setAudioModeAsync, useAudioRecorder,
} from 'expo-audio';
import { colors, fonts, nativeDriver } from '../theme';

const MAX_SECONDS = 60;
const LANGUAGES = { fr: 'FR', en: 'EN', ar: 'تونسي' };
const NAMES = { fr: 'français', en: 'anglais', ar: 'darija' };
const ORDER = ['fr', 'ar', 'en'];
const DENIED = "L'accès au micro est refusé. Autorisez-le dans les réglages pour dicter votre question.";

function usePulse(active) {
  const value = useRef(new Animated.Value(0)).current;
  useEffect(() => {
    if (!active) {
      value.setValue(0);
      return undefined;
    }
    const loop = Animated.loop(Animated.sequence([
      Animated.timing(value, { toValue: 1, duration: 700, useNativeDriver: nativeDriver }),
      Animated.timing(value, { toValue: 0, duration: 700, useNativeDriver: nativeDriver }),
    ]));
    loop.start();
    return () => loop.stop();
  }, [active, value]);
  return {
    opacity: value.interpolate({ inputRange: [0, 1], outputRange: [0.35, 0] }),
    transform: [{ scale: value.interpolate({ inputRange: [0, 1], outputRange: [1, 1.6] }) }],
  };
}

export default function MicButton({ onTranscribe, onText, onError, disabled }) {
  const recorder = useAudioRecorder(RecordingPresets.HIGH_QUALITY);
  const [language, setLanguage] = useState('fr');
  const [state, setState] = useState('idle');
  const [seconds, setSeconds] = useState(0);
  const timer = useRef(null);
  const pulse = usePulse(state === 'recording');

  useEffect(() => () => clearInterval(timer.current), []);

  const start = async () => {
    onError(null);
    try {
      const permission = await requestRecordingPermissionsAsync();
      if (!permission.granted) {
        onError(DENIED);
        return;
      }
      if (Platform.OS !== 'web') await setAudioModeAsync({ allowsRecording: true, playsInSilentMode: true });
      await recorder.prepareToRecordAsync();
      recorder.record();
      setSeconds(0);
      setState('recording');
      timer.current = setInterval(() => setSeconds((s) => s + 1), 1000);
    } catch {
      onError("Impossible de démarrer le micro sur cet appareil.");
      setState('idle');
    }
  };

  const stop = async () => {
    clearInterval(timer.current);
    setState('working');
    try {
      await recorder.stop();
      if (Platform.OS !== 'web') await setAudioModeAsync({ allowsRecording: false });
      const text = await onTranscribe(recorder.uri, language);
      if (text) onText(text);
    } catch (e) {
      onError(e.message || 'La transcription a échoué, réessayez.');
    } finally {
      setState('idle');
    }
  };

  useEffect(() => {
    if (state === 'recording' && seconds >= MAX_SECONDS) stop();
  }, [seconds, state]);

  const recording = state === 'recording';
  return (
    <View style={styles.row}>
      {recording ? (
        <Text style={styles.timer}>{`0:${String(seconds).padStart(2, '0')}`}</Text>
      ) : (
        <Pressable onPress={() => setLanguage(ORDER[(ORDER.indexOf(language) + 1) % ORDER.length])}
          disabled={state !== 'idle'} accessibilityLabel={`Langue de dictée : ${NAMES[language]}`}
          style={({ pressed }) => [styles.lang, pressed && { opacity: 0.7 }]}>
          <Text style={styles.langText}>{LANGUAGES[language]}</Text>
        </Pressable>
      )}
      <View>
        {recording ? <Animated.View style={[styles.halo, pulse]} /> : null}
        <Pressable onPress={recording ? stop : start} disabled={disabled || state === 'working'}
          accessibilityLabel={recording ? "Arrêter l'enregistrement" : 'Dicter la question'}
          style={({ pressed }) => [styles.mic, recording && styles.micOn, (disabled && !recording) && { opacity: 0.4 },
            pressed && { opacity: 0.75 }]}>
          {state === 'working' ? <ActivityIndicator size="small" color={colors.mint} />
            : <Ionicons name={recording ? 'stop' : 'mic-outline'} size={recording ? 16 : 20}
              color={recording ? '#fff' : colors.mint} />}
        </Pressable>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  row: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  lang: { height: 28, minWidth: 34, borderRadius: 14, borderWidth: 1, borderColor: colors.border, alignItems: 'center',
    justifyContent: 'center', paddingHorizontal: 7 },
  langText: { color: colors.muted, fontFamily: fonts.bold, fontSize: 11.5, letterSpacing: 0.5 },
  timer: { color: colors.danger, fontFamily: fonts.bold, fontSize: 13, minWidth: 34, textAlign: 'center' },
  mic: { width: 40, height: 40, borderRadius: 20, alignItems: 'center', justifyContent: 'center',
    backgroundColor: 'rgba(94, 234, 212, 0.10)' },
  micOn: { backgroundColor: colors.danger },
  halo: { position: 'absolute', top: 0, left: 0, width: 40, height: 40, borderRadius: 20, backgroundColor: colors.danger },
});
