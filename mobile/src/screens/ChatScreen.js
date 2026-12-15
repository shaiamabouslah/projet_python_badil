import { useCallback, useEffect, useRef, useState } from 'react';
import {
  ActivityIndicator, Animated, KeyboardAvoidingView, Platform, Pressable, ScrollView, StyleSheet, Text, TextInput,
  useWindowDimensions, View,
} from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { api } from '../api';
import { ConfirmDialog, PromptDialog } from '../components/Dialogs';
import Logo from '../components/Logo';
import { MessageBubble, Typing } from '../components/Messages';
import MicButton from '../components/MicButton';
import PharmacySheet from '../components/PharmacySheet';
import ProfileSheet from '../components/ProfileSheet';
import Sidebar from '../components/Sidebar';
import { IconButton, Notice } from '../components/ui';
import { EMPTY_PROFILE, loadProfile, profileActive, saveProfile } from '../storage';
import { colors, fonts, nativeDriver, noOutline } from '../theme';

const WIDE = 900;
const DRAWER_WIDTH = 310;
const MAX_MESSAGE = 1000;
const MAX_TITLE = 80;
const HEALTH_POLL_MS = 2000;
const EXAMPLES = [
  { icon: 'swap-horizontal', text: 'Aprovel 150 est en rupture' },
  { icon: 'pricetag-outline', text: 'Doliprane 1000 moins cher' },
  { icon: 'thermometer-outline', text: 'J\'ai mal à la gorge' },
  { icon: 'document-text-outline', text: 'Amlor 5 et pamplemousse ?' },
];

function EmptyState({ name, onPick }) {
  return (
    <View style={styles.empty}>
      <Logo size={60} />
      <Text style={styles.hello}>Bonjour {name}</Text>
      <Text style={styles.helloSub}>
        Un médicament introuvable, trop cher, une question sur la notice ? Écrivez en français ou en arabe.
      </Text>
      <View style={styles.examples}>
        {EXAMPLES.map((e) => (
          <Pressable key={e.text} onPress={() => onPick(e.text)}
            style={({ pressed }) => [styles.example, pressed && { borderColor: `${colors.mint}88` }]}>
            <Ionicons name={e.icon} size={18} color={colors.mint} />
            <Text style={styles.exampleText}>{e.text}</Text>
          </Pressable>
        ))}
      </View>
    </View>
  );
}

export default function ChatScreen({ token, user, onSignOut }) {
  const insets = useSafeAreaInsets();
  const { width } = useWindowDimensions();
  const wide = width >= WIDE;
  const [conversations, setConversations] = useState([]);
  const [activeId, setActiveId] = useState(null);
  const [messages, setMessages] = useState([]);
  const [loadingMessages, setLoadingMessages] = useState(false);
  const [draft, setDraft] = useState('');
  const [sending, setSending] = useState(false);
  const [error, setError] = useState(null);
  const [ready, setReady] = useState(true);
  const [profile, setProfile] = useState(EMPTY_PROFILE);
  const [profileOpen, setProfileOpen] = useState(false);
  const [pharmaciesOpen, setPharmaciesOpen] = useState(false);
  const [renaming, setRenaming] = useState(null);
  const [deleting, setDeleting] = useState(null);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const drawer = useRef(new Animated.Value(0)).current;
  const activeRef = useRef(null);
  const scroller = useRef(null);

  const call = useCallback(async (fn) => {
    try {
      return await fn();
    } catch (e) {
      if (e.status === 401) onSignOut('Session expirée, reconnectez-vous.');
      throw e;
    }
  }, [onSignOut]);

  const select = (id) => {
    activeRef.current = id;
    setActiveId(id);
  };

  const openConversation = useCallback(async (id) => {
    select(id);
    setMessages([]);
    setError(null);
    setDrawerOpen(false);
    setLoadingMessages(true);
    try {
      const history = await call(() => api.messages(token, id));
      if (activeRef.current === id) setMessages(history);
    } catch (e) {
      if (e.status !== 401) setError(e.message);
    } finally {
      if (activeRef.current === id) setLoadingMessages(false);
    }
  }, [call, token]);

  useEffect(() => {
    (async () => {
      try {
        const list = await call(() => api.conversations(token));
        setConversations(list);
        if (list.length) openConversation(list[0].id);
      } catch (e) {
        if (e.status !== 401) setError(e.message);
      }
    })();
    loadProfile(user.id).then(setProfile);
  }, [call, openConversation, token, user.id]);

  useEffect(() => {
    let stopped = false;
    let timer;
    const check = async () => {
      try {
        const health = await api.health();
        if (stopped) return;
        setReady(health.ready);
        if (!health.ready) timer = setTimeout(check, HEALTH_POLL_MS);
      } catch {
        if (!stopped) timer = setTimeout(check, HEALTH_POLL_MS);
      }
    };
    check();
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, []);

  useEffect(() => {
    Animated.timing(drawer, { toValue: drawerOpen ? 1 : 0, duration: 240, useNativeDriver: nativeDriver }).start();
  }, [drawerOpen, drawer]);

  const newConversation = async () => {
    setDrawerOpen(false);
    const current = conversations.find((c) => c.id === activeId);
    if (current && !messages.length && !loadingMessages) return;
    select(null);
    setMessages([]);
    setError(null);
  };

  const send = async (raw, extra = {}) => {
    const text = raw.trim();
    if (!text || sending) return;
    setError(null);
    setSending(true);
    setDraft('');
    const tempId = `pending-${Date.now()}`;
    setMessages((m) => [...m, { id: tempId, role: 'user', content: text, pending: true }]);
    let id = activeId;
    try {
      if (!id) {
        const created = await call(() => api.createConversation(token));
        id = created.id;
        select(id);
        setConversations((list) => [created, ...list]);
      }
      const response = await call(() => api.send(token, id, text, profileActive(profile) ? profile : null, extra.location));
      if (activeRef.current === id) {
        setMessages((m) => [...m.filter((x) => x.id !== tempId), response.user_message, { ...response.assistant_message, fresh: true }]);
      }
      setConversations((list) => [response.conversation, ...list.filter((c) => c.id !== id)]);
    } catch (e) {
      setMessages((m) => m.filter((x) => x.id !== tempId));
      setDraft(text);
      if (e.status !== 401) setError(e.message);
    } finally {
      setSending(false);
    }
  };

  const rename = async (title) => {
    try {
      const updated = await call(() => api.rename(token, renaming.id, title));
      setConversations((list) => list.map((c) => (c.id === updated.id ? updated : c)));
      setRenaming(null);
    } catch (e) {
      if (e.status !== 401) setError(e.message);
      setRenaming(null);
    }
  };

  const remove = async () => {
    const target = deleting;
    try {
      await call(() => api.remove(token, target.id));
      const rest = conversations.filter((c) => c.id !== target.id);
      setConversations(rest);
      if (target.id === activeId) {
        if (rest.length) openConversation(rest[0].id);
        else {
          select(null);
          setMessages([]);
        }
      }
    } catch (e) {
      if (e.status !== 401) setError(e.message);
    } finally {
      setDeleting(null);
    }
  };

  const updateProfile = async (next) => {
    setProfile(next);
    setProfileOpen(false);
    await saveProfile(user.id, next);
  };

  const onKeyPress = (event) => {
    if (Platform.OS === 'web' && event.nativeEvent.key === 'Enter' && !event.nativeEvent.shiftKey) {
      event.preventDefault();
      send(draft);
    }
  };

  const active = conversations.find((c) => c.id === activeId);
  const sidebar = (
    <Sidebar user={user} conversations={conversations} activeId={activeId} onOpen={openConversation}
      onNew={newConversation} onRename={setRenaming} onDelete={setDeleting} onSignOut={() => onSignOut()}
      topInset={wide ? 0 : insets.top} />
  );
  const slide = drawer.interpolate({ inputRange: [0, 1], outputRange: [-DRAWER_WIDTH, 0] });
  const canSend = draft.trim().length > 0 && !sending && ready;

  return (
    <View style={styles.root}>
      {wide ? <View style={styles.sideColumn}>{sidebar}</View> : null}

      <KeyboardAvoidingView style={styles.main} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
        <View style={[styles.header, { paddingTop: insets.top + 8 }]}>
          {!wide ? <IconButton name="menu" label="Discussions" onPress={() => setDrawerOpen(true)} /> : null}
          <Text style={styles.headerTitle} numberOfLines={1}>{active ? active.title : 'Nouvelle discussion'}</Text>
          <IconButton name="location-outline" color={colors.muted} label="Pharmacies proches"
            onPress={() => setPharmaciesOpen(true)} />
          <Pressable onPress={() => setProfileOpen(true)} accessibilityLabel="Profil patient"
            style={({ pressed }) => [styles.profileButton, profileActive(profile) && styles.profileOn, pressed && { opacity: 0.7 }]}>
            <Ionicons name="person-circle-outline" size={20} color={profileActive(profile) ? colors.amber : colors.muted} />
            <Text style={[styles.profileText, profileActive(profile) && { color: colors.amber }]}>
              {profileActive(profile) ? 'Profil actif' : 'Profil'}
            </Text>
          </Pressable>
        </View>

        {!ready ? (
          <View style={styles.banner}>
            <ActivityIndicator size="small" color={colors.mint} />
            <Text style={styles.bannerText}>Le moteur Badil démarre, encore quelques secondes…</Text>
          </View>
        ) : null}

        <ScrollView ref={scroller} style={styles.flex} contentContainerStyle={styles.thread}
          onContentSizeChange={() => scroller.current?.scrollToEnd({ animated: true })}
          keyboardShouldPersistTaps="handled">
          <View style={styles.column}>
            {loadingMessages ? <ActivityIndicator color={colors.mint} style={{ marginTop: 40 }} /> : null}
            {!loadingMessages && !messages.length ? <EmptyState name={user.name} onPick={send} /> : null}
            {messages.map((m) => <MessageBubble key={m.id} message={m} onSuggest={send} />)}
            {sending ? <Typing /> : null}
          </View>
        </ScrollView>

        <View style={[styles.composerWrap, { paddingBottom: Math.max(insets.bottom, 12) }]}>
          <View style={styles.column}>
            {error ? <Notice kind="error" style={{ marginBottom: 10 }}>{error}</Notice> : null}
            <View style={styles.composer}>
              <TextInput value={draft} onChangeText={setDraft} placeholder="Écrivez votre question…"
                placeholderTextColor={colors.faint} multiline maxLength={MAX_MESSAGE} onKeyPress={onKeyPress}
                style={[styles.input, noOutline]} />
              <MicButton disabled={sending || !ready} onError={setError}
                onTranscribe={async (uri, language) => (await call(() => api.transcribe(token, uri, language))).text}
                onText={(text) => setDraft((d) => (d.trim() ? `${d.trim()} ${text}` : text).slice(0, MAX_MESSAGE))} />
              <Pressable onPress={() => send(draft)} disabled={!canSend} accessibilityLabel="Envoyer"
                style={[styles.sendButton, !canSend && styles.sendDisabled]}>
                <Ionicons name="arrow-up" size={20} color={canSend ? colors.ink : colors.faint} />
              </Pressable>
            </View>
            <Text style={styles.disclaimer}>Badil peut se tromper : confirmez toujours avec votre pharmacien.</Text>
          </View>
        </View>
      </KeyboardAvoidingView>

      {!wide ? (
        <View style={StyleSheet.absoluteFill} pointerEvents={drawerOpen ? 'auto' : 'none'}>
          <Animated.View style={[styles.scrim, { opacity: drawer }]}>
            <Pressable style={StyleSheet.absoluteFill} onPress={() => setDrawerOpen(false)} />
          </Animated.View>
          <Animated.View style={[styles.drawer, { transform: [{ translateX: slide }] }]}>{sidebar}</Animated.View>
        </View>
      ) : null}

      <PromptDialog visible={!!renaming} title="Renommer la discussion" initial={renaming?.title} maxLength={MAX_TITLE}
        onSubmit={rename} onClose={() => setRenaming(null)} />
      <ConfirmDialog visible={!!deleting} title="Supprimer la discussion ?" confirm="Supprimer"
        message={deleting ? `« ${deleting.title} » et tous ses messages seront supprimés définitivement.` : null}
        onConfirm={remove} onClose={() => setDeleting(null)} />
      <ProfileSheet visible={profileOpen} profile={profile} onSave={updateProfile} onClose={() => setProfileOpen(false)} />
      <PharmacySheet visible={pharmaciesOpen} token={token} onClose={() => setPharmaciesOpen(false)} />
    </View>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, flexDirection: 'row' },
  flex: { flex: 1 },
  sideColumn: { width: DRAWER_WIDTH, backgroundColor: 'rgba(2, 16, 20, 0.72)', borderRightWidth: 1, borderRightColor: colors.border },
  main: { flex: 1 },
  header: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingHorizontal: 12, paddingBottom: 10,
    borderBottomWidth: 1, borderBottomColor: colors.border, backgroundColor: 'rgba(2, 16, 20, 0.45)' },
  headerTitle: { flex: 1, color: colors.text, fontFamily: fonts.bold, fontSize: 16, paddingHorizontal: 4 },
  profileButton: { flexDirection: 'row', alignItems: 'center', gap: 6, borderWidth: 1, borderColor: colors.border,
    borderRadius: 999, paddingHorizontal: 12, height: 36 },
  profileOn: { borderColor: `${colors.amber}88`, backgroundColor: `${colors.amber}14` },
  profileText: { color: colors.muted, fontFamily: fonts.semi, fontSize: 13 },
  banner: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 10, paddingVertical: 8,
    backgroundColor: 'rgba(94, 234, 212, 0.08)' },
  bannerText: { color: colors.mint, fontFamily: fonts.semi, fontSize: 13 },
  thread: { flexGrow: 1, paddingHorizontal: 14, paddingTop: 18, paddingBottom: 8 },
  column: { width: '100%', maxWidth: 780, alignSelf: 'center' },
  empty: { alignItems: 'center', paddingTop: 36, paddingHorizontal: 8 },
  hello: { color: colors.text, fontFamily: fonts.heavy, fontSize: 28, marginTop: 16, letterSpacing: -0.5 },
  helloSub: { color: colors.muted, fontFamily: fonts.medium, fontSize: 15, lineHeight: 22, textAlign: 'center',
    marginTop: 8, maxWidth: 460 },
  examples: { flexDirection: 'row', flexWrap: 'wrap', gap: 10, marginTop: 26, justifyContent: 'center', maxWidth: 560 },
  example: { flexDirection: 'row', alignItems: 'center', gap: 10, backgroundColor: colors.glass, borderWidth: 1,
    borderColor: colors.border, borderRadius: 16, paddingHorizontal: 14, paddingVertical: 13, minWidth: 240, flexGrow: 1,
    flexBasis: 240 },
  exampleText: { color: colors.text, fontFamily: fonts.semi, fontSize: 14 },
  composerWrap: { paddingHorizontal: 14, paddingTop: 10 },
  composer: { flexDirection: 'row', alignItems: 'flex-end', gap: 6, backgroundColor: colors.glass, borderWidth: 1,
    borderColor: colors.border, borderRadius: 22, paddingLeft: 16, paddingRight: 6, paddingVertical: 6 },
  input: { flex: 1, color: colors.text, fontFamily: fonts.medium, fontSize: 15, maxHeight: 120, minHeight: 40,
    paddingTop: 10, paddingBottom: 10 },
  sendButton: { width: 40, height: 40, borderRadius: 20, backgroundColor: colors.mint, alignItems: 'center',
    justifyContent: 'center' },
  sendDisabled: { backgroundColor: 'rgba(255,255,255,0.06)' },
  disclaimer: { color: colors.faint, fontFamily: fonts.medium, fontSize: 11.5, textAlign: 'center', marginTop: 8 },
  scrim: { ...StyleSheet.absoluteFillObject, backgroundColor: 'rgba(1, 10, 13, 0.6)' },
  drawer: { position: 'absolute', top: 0, bottom: 0, left: 0, width: DRAWER_WIDTH, backgroundColor: '#04191E',
    borderRightWidth: 1, borderRightColor: colors.border },
});
