import { useCallback, useEffect, useRef, useState } from 'react';
import { ActivityIndicator, FlatList, Linking, Modal, Pressable, StyleSheet, Text, View } from 'react-native';
import * as Location from 'expo-location';
import { Ionicons } from '@expo/vector-icons';
import { api } from '../api';
import { colors, fonts } from '../theme';
import { Glass, Notice, PrimaryButton } from './ui';

const KINDS = [
  { value: 'pharmacie', label: 'Pharmacies', icon: 'medkit-outline' },
  { value: 'parapharmacie', label: 'Parapharmacies', icon: 'leaf-outline' },
];
const NO_PERMISSION = 'Autorisez l\'accès à votre position pour voir les pharmacies proches.';
const NO_POSITION = 'Position introuvable. Activez la localisation et réessayez.';
const RECENT_MS = 5 * 60 * 1000;

async function currentPosition() {
  const { status } = await Location.requestForegroundPermissionsAsync();
  if (status !== 'granted') throw new Error(NO_PERMISSION);
  try {
    const recent = await Location.getLastKnownPositionAsync({ maxAge: RECENT_MS });
    return (recent || await Location.getCurrentPositionAsync({ accuracy: Location.Accuracy.Balanced })).coords;
  } catch {
    throw new Error(NO_POSITION);
  }
}

function formatDistance(km) {
  return km < 1 ? `${Math.round(km * 1000)} m` : `${km.toFixed(1)} km`;
}

function Action({ icon, label, onPress, primary }) {
  return (
    <Pressable onPress={onPress} accessibilityLabel={label}
      style={({ pressed }) => [styles.action, primary && styles.actionPrimary, pressed && { opacity: 0.75 }]}>
      <Ionicons name={icon} size={16} color={primary ? colors.ink : colors.mint} />
      <Text style={[styles.actionText, primary && { color: colors.ink }]}>{label}</Text>
    </Pressable>
  );
}

function PlaceCard({ place }) {
  const details = [place.address || place.city, place.opening_hours].filter(Boolean);
  return (
    <View style={styles.card}>
      <View style={styles.cardTop}>
        <Text style={styles.cardName} numberOfLines={2}>{place.name}</Text>
        <Text style={styles.distance}>{formatDistance(place.distance_km)}</Text>
      </View>
      {details.map((line) => <Text key={line} style={styles.detail} numberOfLines={1}>{line}</Text>)}
      <View style={styles.actions}>
        <Action icon="navigate-outline" label="Itinéraire" primary onPress={() => Linking.openURL(place.maps_url)} />
        {place.phone ? (
          <Action icon="call-outline" label="Appeler" onPress={() => Linking.openURL(`tel:${place.phone.replace(/\s/g, '')}`)} />
        ) : null}
      </View>
    </View>
  );
}

export default function PharmacySheet({ visible, token, onClose }) {
  const [kind, setKind] = useState(KINDS[0].value);
  const [state, setState] = useState({ status: 'locating' });
  const coords = useRef(null);
  const latest = useRef(0);

  const search = useCallback(async (selected) => {
    const id = ++latest.current;
    const show = (next) => id === latest.current && setState(next);
    try {
      if (!coords.current) {
        show({ status: 'locating' });
        coords.current = await currentPosition();
      }
      show({ status: 'loading' });
      const places = await api.pharmacies(token, coords.current.latitude, coords.current.longitude, selected);
      show({ status: 'ready', places });
    } catch (e) {
      show({ status: 'error', message: e.message || NO_POSITION });
    }
  }, [token]);

  useEffect(() => {
    if (visible) search(kind);
    else coords.current = null;
  }, [visible, kind, search]);

  const label = KINDS.find((k) => k.value === kind).label.toLowerCase();
  let body;
  if (state.status === 'error') {
    body = (
      <View style={styles.center}>
        <Notice kind="error">{state.message}</Notice>
        <PrimaryButton title="Réessayer" onPress={() => search(kind)} style={styles.retry} />
      </View>
    );
  } else if (state.status !== 'ready') {
    body = (
      <View style={styles.center}>
        <ActivityIndicator color={colors.mint} size="large" />
        <Text style={styles.wait}>{state.status === 'locating' ? 'Localisation en cours…' : 'Recherche…'}</Text>
      </View>
    );
  } else {
    body = (
      <FlatList data={state.places} keyExtractor={(p) => p.id} renderItem={({ item }) => <PlaceCard place={item} />}
        style={styles.list} contentContainerStyle={{ gap: 10, paddingBottom: 8 }}
        ListEmptyComponent={<Text style={styles.wait}>Aucune {label.slice(0, -1)} à moins de 25 km.</Text>}
        ListFooterComponent={state.places.length ? (
          <Text style={styles.footnote}>Horaires parfois incomplets : appelez avant de vous déplacer.</Text>
        ) : null} />
    );
  }

  return (
    <Modal visible={visible} transparent animationType="slide" onRequestClose={onClose}>
      <View style={styles.backdrop}>
        <Pressable style={StyleSheet.absoluteFill} onPress={onClose} />
        <Glass style={styles.sheet}>
          <View style={styles.handle} />
          <Text style={styles.title}>À proximité</Text>
          <Text style={styles.subtitle}>Autour de votre position · données OpenStreetMap</Text>
          <View style={styles.tabs}>
            {KINDS.map((k) => {
              const on = k.value === kind;
              return (
                <Pressable key={k.value} onPress={() => setKind(k.value)} style={[styles.tab, on && styles.tabOn]}>
                  <Ionicons name={k.icon} size={16} color={on ? colors.ink : colors.muted} />
                  <Text style={[styles.tabText, on && { color: colors.ink }]}>{k.label}</Text>
                </Pressable>
              );
            })}
          </View>
          {body}
        </Glass>
      </View>
    </Modal>
  );
}

const styles = StyleSheet.create({
  backdrop: { flex: 1, backgroundColor: 'rgba(1, 10, 13, 0.6)', justifyContent: 'flex-end' },
  sheet: { backgroundColor: '#072A30', borderBottomLeftRadius: 0, borderBottomRightRadius: 0, padding: 22,
    paddingBottom: 24, width: '100%', maxWidth: 560, alignSelf: 'center', height: '82%' },
  handle: { width: 42, height: 4, borderRadius: 2, backgroundColor: colors.border, alignSelf: 'center', marginBottom: 16 },
  title: { color: colors.text, fontFamily: fonts.bold, fontSize: 20 },
  subtitle: { color: colors.muted, fontFamily: fonts.medium, fontSize: 13, marginTop: 4 },
  tabs: { flexDirection: 'row', gap: 8, marginTop: 16, marginBottom: 14 },
  tab: { flex: 1, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 6, height: 40,
    borderRadius: 12, borderWidth: 1, borderColor: colors.border },
  tabOn: { backgroundColor: colors.mint, borderColor: colors.mint },
  tabText: { color: colors.muted, fontFamily: fonts.semi, fontSize: 14 },
  list: { flex: 1 },
  center: { flex: 1, alignItems: 'center', justifyContent: 'center', gap: 14 },
  wait: { color: colors.muted, fontFamily: fonts.medium, fontSize: 14, textAlign: 'center' },
  retry: { width: 200 },
  card: { backgroundColor: colors.glassLight, borderWidth: 1, borderColor: colors.border, borderRadius: 16, padding: 14 },
  cardTop: { flexDirection: 'row', alignItems: 'flex-start', gap: 10 },
  cardName: { flex: 1, color: colors.text, fontFamily: fonts.bold, fontSize: 15 },
  distance: { color: colors.mint, fontFamily: fonts.bold, fontSize: 14 },
  detail: { color: colors.muted, fontFamily: fonts.medium, fontSize: 13, marginTop: 4 },
  actions: { flexDirection: 'row', gap: 8, marginTop: 12 },
  action: { flexDirection: 'row', alignItems: 'center', gap: 6, height: 34, paddingHorizontal: 12, borderRadius: 10,
    borderWidth: 1, borderColor: `${colors.mint}55` },
  actionPrimary: { backgroundColor: colors.mint, borderColor: colors.mint },
  actionText: { color: colors.mint, fontFamily: fonts.semi, fontSize: 13 },
  footnote: { color: colors.faint, fontFamily: fonts.medium, fontSize: 12, textAlign: 'center', marginTop: 6 },
});
