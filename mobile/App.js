import { useCallback, useEffect, useRef, useState } from 'react';
import { ActivityIndicator, StyleSheet, Text, View } from 'react-native';
import { StatusBar } from 'expo-status-bar';
import { SafeAreaProvider } from 'react-native-safe-area-context';
import {
  Manrope_400Regular, Manrope_500Medium, Manrope_600SemiBold, Manrope_700Bold, Manrope_800ExtraBold, useFonts,
} from '@expo-google-fonts/manrope';
import { api } from './src/api';
import PhotoBackground from './src/components/PhotoBackground';
import { PrimaryButton } from './src/components/ui';
import AuthScreen from './src/screens/AuthScreen';
import ChatScreen from './src/screens/ChatScreen';
import { clearToken, loadToken, saveToken } from './src/storage';
import { colors, fonts } from './src/theme';

export default function App() {
  const [fontsLoaded] = useFonts({
    Manrope_400Regular, Manrope_500Medium, Manrope_600SemiBold, Manrope_700Bold, Manrope_800ExtraBold,
  });
  const [session, setSession] = useState({ status: 'loading' });
  const tokenRef = useRef(null);

  const restore = useCallback(async () => {
    setSession({ status: 'loading' });
    const token = await loadToken();
    if (!token) return setSession({ status: 'auth' });
    try {
      const user = await api.me(token);
      tokenRef.current = token;
      setSession({ status: 'ready', token, user });
    } catch (e) {
      if (e.status === 0) return setSession({ status: 'offline', message: e.message });
      await clearToken();
      setSession({ status: 'auth', notice: 'Session expirée, reconnectez-vous.' });
    }
  }, []);

  useEffect(() => {
    restore();
  }, [restore]);

  const signIn = useCallback(async ({ token, user }) => {
    await saveToken(token);
    tokenRef.current = token;
    setSession({ status: 'ready', token, user });
  }, []);

  const signOut = useCallback(async (notice) => {
    const token = tokenRef.current;
    tokenRef.current = null;
    await clearToken();
    setSession({ status: 'auth', notice: notice || null });
    if (token && !notice) api.logout(token).catch(() => {});
  }, []);

  let screen;
  if (!fontsLoaded || session.status === 'loading') {
    screen = <View style={styles.center}><ActivityIndicator color={colors.mint} size="large" /></View>;
  } else if (session.status === 'offline') {
    screen = (
      <View style={styles.center}>
        <Text style={styles.offline}>{session.message}</Text>
        <PrimaryButton title="Réessayer" onPress={restore} style={styles.retry} />
      </View>
    );
  } else if (session.status === 'auth') {
    screen = <AuthScreen onSignedIn={signIn} notice={session.notice} />;
  } else {
    screen = <ChatScreen token={session.token} user={session.user} onSignOut={signOut} />;
  }

  return (
    <SafeAreaProvider>
      <View style={styles.root}>
        <StatusBar style="light" />
        <PhotoBackground dim={session.status === 'ready' ? 1 : 0} />
        {screen}
      </View>
    </SafeAreaProvider>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: colors.bg0 },
  center: { flex: 1, alignItems: 'center', justifyContent: 'center', padding: 24 },
  offline: { color: colors.text, fontFamily: fonts.medium, fontSize: 15, textAlign: 'center', lineHeight: 22, maxWidth: 360 },
  retry: { marginTop: 20, width: 200 },
});
