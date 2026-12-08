import { FlatList, Pressable, StyleSheet, Text, View } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { colors, fonts } from '../theme';
import Logo from './Logo';
import { IconButton } from './ui';

function timeAgo(iso) {
  const minutes = Math.round((Date.now() - new Date(iso).getTime()) / 60000);
  if (minutes < 1) return 'à l\'instant';
  if (minutes < 60) return `il y a ${minutes} min`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `il y a ${hours} h`;
  if (hours < 48) return 'hier';
  return new Date(iso).toLocaleDateString('fr-FR', { day: '2-digit', month: '2-digit' });
}

export default function Sidebar({ user, conversations, activeId, onOpen, onNew, onRename, onDelete, onSignOut, topInset = 0 }) {
  return (
    <View style={[styles.container, { paddingTop: topInset + 18 }]}>
      <View style={styles.brand}>
        <Logo size={34} />
        <Text style={styles.name}>Badil</Text>
      </View>

      <Pressable onPress={onNew} style={({ pressed }) => [styles.newButton, pressed && { opacity: 0.8 }]}>
        <Ionicons name="add" size={20} color={colors.ink} />
        <Text style={styles.newText}>Nouvelle discussion</Text>
      </Pressable>

      <Text style={styles.heading}>Historique</Text>
      <FlatList
        data={conversations}
        keyExtractor={(c) => String(c.id)}
        style={styles.list}
        ListEmptyComponent={<Text style={styles.empty}>Aucune discussion pour l'instant.</Text>}
        renderItem={({ item }) => {
          const active = item.id === activeId;
          return (
            <Pressable onPress={() => onOpen(item.id)}
              style={({ pressed }) => [styles.item, active && styles.itemActive, pressed && !active && styles.itemPressed]}>
              <View style={{ flex: 1 }}>
                <Text style={[styles.itemTitle, active && { color: colors.mint }]} numberOfLines={1}>{item.title}</Text>
                <Text style={styles.itemTime}>{timeAgo(item.updated_at)}</Text>
              </View>
              <IconButton name="create-outline" size={17} color={colors.muted} label="Renommer"
                onPress={() => onRename(item)} style={styles.itemIcon} />
              <IconButton name="trash-outline" size={17} color={colors.muted} label="Supprimer"
                onPress={() => onDelete(item)} style={styles.itemIcon} />
            </Pressable>
          );
        }}
      />

      <View style={styles.footer}>
        <View style={styles.avatar}><Text style={styles.avatarText}>{user.name.slice(0, 1).toUpperCase()}</Text></View>
        <View style={{ flex: 1 }}>
          <Text style={styles.userName} numberOfLines={1}>{user.name}</Text>
          <Text style={styles.userEmail} numberOfLines={1}>{user.email}</Text>
        </View>
        <IconButton name="log-out-outline" color={colors.muted} label="Se déconnecter" onPress={onSignOut} />
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, paddingHorizontal: 14, paddingBottom: 14 },
  brand: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingHorizontal: 6, marginBottom: 18 },
  name: { color: colors.text, fontFamily: fonts.heavy, fontSize: 22, letterSpacing: -0.5 },
  newButton: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 6, height: 46,
    borderRadius: 14, backgroundColor: colors.mint },
  newText: { color: colors.ink, fontFamily: fonts.bold, fontSize: 15 },
  heading: { color: colors.faint, fontFamily: fonts.bold, fontSize: 11.5, letterSpacing: 1, textTransform: 'uppercase',
    marginTop: 22, marginBottom: 8, paddingHorizontal: 6 },
  list: { flex: 1 },
  empty: { color: colors.faint, fontFamily: fonts.medium, fontSize: 13.5, paddingHorizontal: 6 },
  item: { flexDirection: 'row', alignItems: 'center', borderRadius: 12, paddingLeft: 12, paddingVertical: 6, marginBottom: 2 },
  itemActive: { backgroundColor: 'rgba(94, 234, 212, 0.1)' },
  itemPressed: { backgroundColor: colors.glassLight },
  itemTitle: { color: colors.text, fontFamily: fonts.semi, fontSize: 14 },
  itemTime: { color: colors.faint, fontFamily: fonts.medium, fontSize: 11.5, marginTop: 2 },
  itemIcon: { width: 34, height: 34 },
  footer: { flexDirection: 'row', alignItems: 'center', gap: 10, borderTopWidth: 1, borderTopColor: colors.border,
    paddingTop: 12, marginTop: 8 },
  avatar: { width: 36, height: 36, borderRadius: 18, backgroundColor: `${colors.amber}33`, alignItems: 'center',
    justifyContent: 'center' },
  avatarText: { color: colors.amber, fontFamily: fonts.bold, fontSize: 15 },
  userName: { color: colors.text, fontFamily: fonts.semi, fontSize: 14 },
  userEmail: { color: colors.faint, fontFamily: fonts.medium, fontSize: 12 },
});
