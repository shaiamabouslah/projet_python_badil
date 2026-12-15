import { useState } from 'react';
import { Linking, Platform, Pressable, StyleSheet, Text, View } from 'react-native';
import * as Location from 'expo-location';
import { Ionicons } from '@expo/vector-icons';
import { colors, fonts, tierColors } from '../theme';

const TIER_LABELS = {
  green: 'Équivalent strict',
  yellow: 'Même principe actif',
  orange: 'Autre principe actif',
  red: 'Non recommandé',
};
const VALIDATION_LABELS = {
  pharmacist: 'À faire valider par le pharmacien',
  doctor: 'À faire valider par le médecin',
};
const MAX_SOURCES = 8;

function followUp(type, suggestion, route) {
  if (type === 'cheaper') return `${suggestion} moins cher`;
  if (type === 'leaflet') return `${suggestion} : ${route?.question || 'notice'}`;
  if (type === 'lookup') return `C'est quoi ${suggestion} ?`;
  if (type === 'range') return `Quels sont les types de ${suggestion} ?`;
  if (type === 'compare') return `C'est quoi ${suggestion} ?`;
  return `${suggestion} est en rupture`;
}

function Pill({ color, icon, children }) {
  return (
    <View style={[styles.pill, { borderColor: `${color}66`, backgroundColor: `${color}1A` }]}>
      {icon ? <Ionicons name={icon} size={13} color={color} /> : <View style={[styles.dot, { backgroundColor: color }]} />}
      <Text style={[styles.pillText, { color }]}>{children}</Text>
    </View>
  );
}

function Section({ title, children }) {
  return (
    <View style={styles.section}>
      <Text style={styles.sectionTitle}>{title}</Text>
      {children}
    </View>
  );
}

function Expandable({ label, children }) {
  const [open, setOpen] = useState(false);
  return (
    <View style={styles.section}>
      <Pressable onPress={() => setOpen(!open)} style={styles.expander} hitSlop={6}>
        <Text style={styles.expanderText}>{label}</Text>
        <Ionicons name={open ? 'chevron-up' : 'chevron-down'} size={15} color={colors.mint} />
      </Pressable>
      {open ? <View style={{ marginTop: 8 }}>{children}</View> : null}
    </View>
  );
}

function LongText({ text, lines = 6 }) {
  const [open, setOpen] = useState(false);
  const long = text.length > 320;
  return (
    <View>
      <Text style={styles.body} numberOfLines={open || !long ? undefined : lines}>{text}</Text>
      {long ? (
        <Pressable onPress={() => setOpen(!open)} hitSlop={6}>
          <Text style={styles.more}>{open ? 'Réduire' : 'Lire la suite'}</Text>
        </Pressable>
      ) : null}
    </View>
  );
}

function Bullet({ icon, color, children }) {
  return (
    <View style={styles.bullet}>
      <Ionicons name={icon} size={15} color={color} style={{ marginTop: 2 }} />
      <Text style={styles.bulletText}>{children}</Text>
    </View>
  );
}

function sourceIcon(name) {
  if (/notice/i.test(name)) return 'document-text-outline';
  if (/dawi/i.test(name)) return 'storefront-outline';
  if (/CNAM/i.test(name)) return 'shield-checkmark-outline';
  return 'link-outline';
}

function Sources({ citations, disclaimer }) {
  const seen = new Map();
  for (const c of citations || []) {
    const key = `${c.source}|${c.label || c.note || ''}`;
    if (!seen.has(key)) seen.set(key, c);
  }
  const list = [...seen.values()].slice(0, MAX_SOURCES);
  if (!list.length && !disclaimer) return null;
  return (
    <View style={styles.sources}>
      {list.length ? <Text style={styles.sectionTitle}>Sources</Text> : null}
      <View style={styles.sourceChips}>
        {list.map((c) => (
          <Pressable key={`${c.source}${c.label || c.note}`} disabled={!c.url} onPress={() => Linking.openURL(c.url)}
            accessibilityRole={c.url ? 'link' : 'text'} accessibilityLabel={[c.source, c.note, c.date].filter(Boolean).join(', ')}
            style={({ pressed, hovered }) => [styles.sourceChip, c.url && styles.sourceChipLink,
              (pressed || hovered) && c.url && { backgroundColor: `${colors.mint}22` }]}>
            <Ionicons name={sourceIcon(c.source)} size={14} color={colors.mint} />
            <Text style={styles.sourceChipText} numberOfLines={1}>
              {c.label ? `${c.source} · ${c.label}` : c.source}
              {c.date ? <Text style={styles.sourceDate}>{`  ${c.date}`}</Text> : null}
            </Text>
            {c.url ? <Ionicons name="open-outline" size={13} color={colors.mint} /> : null}
          </Pressable>
        ))}
      </View>
      {list.some((c) => c.url) ? <Text style={styles.sourcesText}>Touchez une source pour ouvrir la page d'origine.</Text> : null}
      {disclaimer ? <Text style={styles.sourcesText}>{disclaimer}</Text> : null}
    </View>
  );
}

function Row({ title, detail, aside, asideColor = colors.text, tint, url }) {
  const Wrapper = url ? Pressable : View;
  const link = url ? {
    onPress: () => Linking.openURL(url), accessibilityRole: 'link',
    style: ({ pressed }) => [styles.row, pressed && { opacity: 0.7 }],
  } : { style: styles.row };
  return (
    <Wrapper {...link}>
      {tint ? <View style={[styles.rowDot, { backgroundColor: tint }]} /> : null}
      <View style={{ flex: 1 }}>
        <Text style={styles.rowTitle}>{title}</Text>
        {detail ? <Text style={styles.rowDetail}>{detail}</Text> : null}
      </View>
      {aside ? <Text style={[styles.rowAside, { color: asideColor }]}>{aside}</Text> : null}
      {url ? <Ionicons name="open-outline" size={14} color={colors.muted} style={{ marginTop: 3 }} /> : null}
    </Wrapper>
  );
}

function SubstituteCard({ r }) {
  if (r.decision === 'not_needed') {
    return (
      <View>
        <View style={styles.pills}><Pill color={colors.mint} icon="checkmark-circle">Non signalé en rupture</Pill></View>
        <Sources citations={r.citations} />
      </View>
    );
  }
  const tier = tierColors[r.tier] || colors.muted;
  return (
    <View>
      {r.substitute ? (
        <View style={styles.swap}>
          <Text style={styles.swapFrom} numberOfLines={2}>{r.medicine}</Text>
          <Ionicons name="arrow-forward" size={18} color={tier} />
          <Text style={[styles.swapTo, { color: tier }]} numberOfLines={2}>{r.substitute}</Text>
        </View>
      ) : null}
      <View style={styles.pills}>
        {r.tier ? <Pill color={tier}>{TIER_LABELS[r.tier]}</Pill> : null}
        {r.requires_validation ? (
          <Pill color={r.requires_validation === 'doctor' ? colors.amber : colors.mint}
            icon={r.requires_validation === 'doctor' ? 'medkit-outline' : 'storefront-outline'}>
            {VALIDATION_LABELS[r.requires_validation]}
          </Pill>
        ) : null}
      </View>
      {r.excluded_for_patient?.length ? (
        <Section title="Exclus pour votre profil">
          <Text style={styles.body}>{r.excluded_for_patient.join(', ')}</Text>
        </Section>
      ) : null}
      {r.evidence_for?.length || r.evidence_against?.length ? (
        <Expandable label="Pourquoi ce choix ?">
          {(r.evidence_for || []).map((e) => <Bullet key={e} icon="checkmark-circle" color={tierColors.green}>{e}</Bullet>)}
          {(r.evidence_against || []).map((e) => <Bullet key={e} icon="alert-circle" color={colors.amber}>{e}</Bullet>)}
        </Expandable>
      ) : null}
      {r.alternatives?.length ? (
        <Section title="Autres options">
          {r.alternatives.map((a) => (
            <Row key={a.brand_name} title={a.brand_name} tint={tierColors[a.tier]}
              detail={[TIER_LABELS[a.tier], a.requires_validation && VALIDATION_LABELS[a.requires_validation].toLowerCase()]
                .filter(Boolean).join(' · ')}
              aside={a.out_of_stock ? 'signalé en rupture' : null} asideColor={colors.danger} />
          ))}
        </Section>
      ) : null}
      <Sources citations={r.citations} disclaimer={r.disclaimer} />
    </View>
  );
}

function CheaperCard({ r }) {
  return (
    <View>
      {r.public_price_dt != null ? (
        <View style={styles.pills}><Pill color={colors.muted} icon="pricetag-outline">{`${r.medicine} : ${r.public_price_dt} DT`}</Pill></View>
      ) : null}
      {r.alternatives?.length ? (
        <Section title="Équivalents moins chers">
          {r.alternatives.map((a) => (
            <Row key={a.brand_name} title={a.brand_name} detail={a.saving} tint={tierColors.green}
              aside={`${a.public_price_dt} DT`} asideColor={tierColors.green} />
          ))}
        </Section>
      ) : null}
      {r.note ? <Text style={styles.small}>{r.note}</Text> : null}
      <Sources citations={r.citations} />
    </View>
  );
}

function SymptomCard({ r }) {
  return (
    <View>
      {r.medicines?.length ? (
        <Section title="Médicaments remboursés">
          {r.medicines.map((m) => (
            <Row key={m.pct_code} title={m.brand_name}
              tint={m.out_of_stock ? colors.danger : m.needs_doctor ? colors.amber : colors.mint}
              detail={[m.needs_doctor && 'Sur ordonnance · avis du médecin', m.active_ingredient.toLowerCase(),
                m.matched_indication && `« ${m.matched_indication.slice(0, 120).trim()}… »`,
                m.out_of_stock && 'signalé en rupture'].filter(Boolean).join('\n')}
              aside={m.public_price_dt != null ? `${m.public_price_dt} DT` : null} />
          ))}
        </Section>
      ) : null}
      {r.status === 'over_budget' && r.cheapest ? (
        <Section title="Le moins cher trouvé">
          <Row title={r.cheapest.brand_name} tint={colors.amber} detail={r.cheapest.active_ingredient.toLowerCase()}
            aside={r.cheapest.public_price_dt != null ? `${r.cheapest.public_price_dt} DT` : null} />
        </Section>
      ) : null}
      {r.parapharmacy?.length ? (
        <Section title="Sans ordonnance · parapharmacie">
          <View style={[styles.pills, { marginBottom: 6 }]}>
            <Pill color={colors.amber} icon="information-circle-outline">Non remboursé · non vérifié</Pill>
          </View>
          <Text style={[styles.small, { marginTop: 0, marginBottom: 4 }]}>
            Produits en vente libre sur tunisiepara.com. Leur description vient du vendeur : demandez conseil au pharmacien,
            surtout pour un enfant, une grossesse ou avec un autre traitement.
          </Text>
          {r.parapharmacy.map((p) => (
            <Row key={p.url} title={p.name} tint={colors.amber} detail={p.availability} url={p.url}
              aside={p.price_dt != null ? `${p.price_dt} DT` : null} />
          ))}
        </Section>
      ) : null}
      <Sources citations={r.citations} disclaimer={r.disclaimer} />
    </View>
  );
}

function ProductCard({ r }) {
  const products = r.products || (r.cheapest ? [r.cheapest] : []);
  return (
    <View>
      <Section title={r.status === 'over_budget' ? 'Le moins cher trouvé' : 'Où acheter · tunisiepara.com'}>
        <View style={[styles.pills, { marginBottom: 6 }]}>
          <Pill color={colors.amber} icon="information-circle-outline">Produit de soin · non remboursé</Pill>
        </View>
        {products.map((p) => (
          <Row key={p.url} title={p.name} tint={p.in_stock ? colors.mint : colors.danger} detail={p.availability}
            url={p.url} aside={p.price_dt != null ? `${p.price_dt} DT` : null} />
        ))}
        <Text style={styles.small}>Touchez un produit pour ouvrir sa page et l'acheter. Prix et stock relevés à la date indiquée.</Text>
      </Section>
      <Sources citations={r.citations} />
    </View>
  );
}

function LeafletCard({ r }) {
  if (r.status === 'no_leaflet') return null;
  return (
    <View>
      {r.text ? <Section title={r.section}><LongText text={r.text} lines={8} /></Section> : null}
      {r.passages?.length ? (
        <Section title="Extraits de la notice officielle">
          {r.passages.slice(0, 3).map((p, i) => (
            <View key={i} style={styles.quote}>
              {p.section ? <Text style={styles.quoteLabel}>{p.section}</Text> : null}
              <LongText text={p.text} lines={4} />
            </View>
          ))}
        </Section>
      ) : null}
      {r.scope ? <Text style={styles.small}>{r.scope}</Text> : null}
      <Sources citations={r.citations} />
    </View>
  );
}

function LookupCard({ r }) {
  const m = r.medicine;
  const facts = [
    ['Principe actif', m.active_ingredient],
    ['Dosage', m.dose],
    ['Forme', m.form],
    ['Laboratoire', m.laboratory],
    ['Prix public', m.public_price_dt != null && `${m.public_price_dt} DT`],
    ['Tarif de référence CNAM', m.cnam_reference_tariff_dt != null && `${m.cnam_reference_tariff_dt} DT`],
    ['Accord préalable CNAM', m.cnam_prior_authorization ? 'Oui' : 'Non'],
  ].filter(([, value]) => value);
  return (
    <View>
      <View style={styles.facts}>
        {facts.map(([label, value]) => (
          <View key={label} style={styles.fact}>
            <Text style={styles.factLabel}>{label}</Text>
            <Text style={styles.factValue}>{value}</Text>
          </View>
        ))}
      </View>
      {m.indication ? <Section title="Indication"><LongText text={m.indication} lines={4} /></Section> : null}
      <Sources citations={r.citations} />
    </View>
  );
}

const SWAP_LABELS = {
  green: 'Interchangeables',
  yellow: 'Échange avec avis du pharmacien',
  orange: 'Échange avec avis du médecin',
};

function packLabel(m) {
  if (!m.pack_amount) return null;
  return !m.pack_unit || m.pack_unit === 'unit' ? `boîte de ${m.pack_amount}` : `${m.pack_amount} ${m.pack_unit}`;
}

function details(m) {
  return [m.dose, m.form, packLabel(m)].filter(Boolean).join(' · ');
}

function RangeCard({ r }) {
  const main = r.presentations?.[0]?.active_ingredient;
  return (
    <View>
      <View style={styles.pills}>
        <Pill color={colors.mint} icon="layers-outline">{`${r.total} présentation${r.total > 1 ? 's' : ''}`}</Pill>
        {r.ingredients?.length > 1 ? <Pill color={colors.amber} icon="alert-circle-outline">Molécules différentes</Pill> : null}
      </View>
      <Section title="Présentations">
        {r.presentations.map((p) => (
          <Row key={p.pct_code} title={p.brand_name}
            tint={p.out_of_stock ? colors.danger : p.active_ingredient === main ? colors.mint : colors.amber}
            detail={[details(p), p.active_ingredient !== main && p.active_ingredient.toLowerCase(),
              p.out_of_stock && 'signalé en rupture'].filter(Boolean).join('\n')}
            aside={p.public_price_dt != null ? `${p.public_price_dt} DT` : null} />
        ))}
      </Section>
      <Sources citations={r.citations} />
    </View>
  );
}

function CompareCard({ r }) {
  const [a, b] = r.medicines;
  const rows = [
    ['Principe actif', a.active_ingredient, b.active_ingredient, r.same_ingredient],
    ['Dosage', a.dose, b.dose, r.same_dose],
    ['Forme', a.form, b.form, r.same_form],
    ['Boîte', packLabel(a), packLabel(b)],
    ['Prix public', a.public_price_dt != null && `${a.public_price_dt} DT`, b.public_price_dt != null && `${b.public_price_dt} DT`],
    ['Laboratoire', a.laboratory, b.laboratory],
  ].filter(([, x, y]) => x || y);
  const tier = r.tier ? tierColors[r.tier] : null;
  return (
    <View>
      <View style={styles.pills}>
        <Pill color={r.same_ingredient ? colors.mint : colors.amber}
          icon={r.same_ingredient ? 'checkmark-circle' : 'swap-horizontal'}>
          {r.same_ingredient ? 'Même molécule' : 'Molécules différentes'}
        </Pill>
        {tier && SWAP_LABELS[r.tier] ? <Pill color={tier}>{SWAP_LABELS[r.tier]}</Pill> : null}
      </View>
      <View style={styles.compareHead}>
        <Text style={[styles.compareName, r.cheaper === a.brand_name && { color: tierColors.green }]} numberOfLines={3}>{a.brand_name}</Text>
        <Text style={[styles.compareName, r.cheaper === b.brand_name && { color: tierColors.green }]} numberOfLines={3}>{b.brand_name}</Text>
      </View>
      {rows.map(([label, x, y, same]) => (
        <View key={label} style={styles.compareRow}>
          <View style={styles.compareLabelRow}>
            <Text style={styles.factLabel}>{label}</Text>
            {same === false ? <Ionicons name="alert-circle" size={13} color={colors.amber} /> : null}
          </View>
          <View style={styles.compareValues}>
            <Text style={[styles.compareValue, !x && styles.compareMissing]}>{x || 'non précisé'}</Text>
            <Text style={[styles.compareValue, !y && styles.compareMissing]}>{y || 'non précisé'}</Text>
          </View>
        </View>
      ))}
      <Sources citations={r.citations} disclaimer={r.disclaimer} />
    </View>
  );
}

function kmLabel(km) {
  return km >= 1 ? `${String(km).replace('.', ',')} km` : `${Math.round(km * 100) * 10} m`;
}

function Action({ icon, label, onPress, trailing }) {
  return (
    <Pressable onPress={onPress} style={({ pressed }) => [styles.action, pressed && { opacity: 0.7 }]}>
      <Ionicons name={icon} size={16} color={colors.mint} />
      <Text style={styles.actionText}>{label}</Text>
      {trailing ? <Ionicons name={trailing} size={13} color={colors.muted} /> : null}
    </Pressable>
  );
}

function LocateButton({ onSuggest }) {
  const [state, setState] = useState('idle');
  const locate = async () => {
    setState('asking');
    try {
      const { status } = await Location.requestForegroundPermissionsAsync();
      if (status !== 'granted') {
        setState('denied');
        return;
      }
      const { coords } = await Location.getCurrentPositionAsync({ accuracy: Location.Accuracy.Balanced });
      setState('idle');
      onSuggest('Pharmacies les plus proches de ma position', { location: { lat: coords.latitude, lon: coords.longitude } });
    } catch {
      setState('error');
    }
  };
  return (
    <View style={{ marginTop: 10 }}>
      <Action icon="locate-outline" label={state === 'asking' ? 'Localisation…' : 'Partager ma position'} onPress={locate} />
      {state === 'denied' ? <Text style={styles.small}>Accès à la position refusé : autorisez-le, ou écrivez votre ville.</Text> : null}
      {state === 'error' ? <Text style={styles.small}>Position introuvable : réessayez, ou écrivez votre ville.</Text> : null}
    </View>
  );
}

function PharmacyCard({ r, onSuggest }) {
  if (r.status === 'need_location' || r.status === 'unknown_place') return <LocateButton onSuggest={onSuggest} />;
  const list = r.pharmacies || (r.closest ? [r.closest] : []);
  const title = r.origin?.kind === 'place' ? `Pharmacies près de ${r.origin.name}` : 'Pharmacies près de vous';
  return (
    <View>
      <Section title={title}>
        {list.map((p, i) => (
          <Row key={`${p.url}-${i}`} title={p.name} tint={colors.mint} url={p.url} aside={kmLabel(p.distance_km)}
            detail={[p.name_ar, p.address, p.phone && `Tél. ${p.phone}`, p.opening_hours && `Horaires : ${p.opening_hours}`]
              .filter(Boolean).join('\n') || null} />
        ))}
        <Text style={styles.small}>Touchez une pharmacie pour ouvrir l'itinéraire. {r.note}</Text>
      </Section>
      {r.origin?.kind === 'place' ? <LocateButton onSuggest={onSuggest} /> : null}
      <Sources citations={r.citations} />
    </View>
  );
}

function downloadIcs(r) {
  const url = URL.createObjectURL(new Blob([r.ics], { type: 'text/calendar' }));
  const link = document.createElement('a');
  link.href = url;
  link.download = r.ics_name;
  link.click();
  URL.revokeObjectURL(url);
}

function ScheduleCard({ r }) {
  if (r.status !== 'ready') return null;
  return (
    <View>
      <Section title="Rappels de traitement">
        <Text style={styles.body}>{r.medicine} · {r.summary}</Text>
        <View style={{ gap: 8, marginTop: 10 }}>
          {r.events.map((e) => (
            <Action key={e.time} icon="calendar-outline" trailing="open-outline"
              label={`Ajouter à Google Agenda · ${Number(e.time.slice(0, 2))} h${e.time.slice(3) === '00' ? '' : e.time.slice(3)}`}
              onPress={() => Linking.openURL(e.google_url)} />
          ))}
          {Platform.OS === 'web' ? (
            <Action icon="download-outline" label="Télécharger pour mon agenda (.ics)" onPress={() => downloadIcs(r)} />
          ) : null}
        </View>
        <Text style={styles.small}>{r.disclaimer}</Text>
      </Section>
    </View>
  );
}

const CARDS = {
  substitute: SubstituteCard, cheaper: CheaperCard, symptom: SymptomCard, leaflet: LeafletCard, lookup: LookupCard,
  range: RangeCard, compare: CompareCard, product: ProductCard, pharmacy: PharmacyCard, schedule: ScheduleCard,
};

export default function ResultCard({ payload, onSuggest }) {
  const result = payload?.result;
  if (!result || !Object.keys(result).length) return null;
  if (result.suggestions?.length) {
    return (
      <View style={styles.chips}>
        {result.suggestions.map((s) => (
          <Pressable key={s} onPress={() => onSuggest(followUp(payload.type, s, payload.route))}
            style={({ pressed }) => [styles.chip, pressed && { backgroundColor: `${colors.mint}26` }]}>
            <Text style={styles.chipText}>{s}</Text>
          </Pressable>
        ))}
      </View>
    );
  }
  if (result.status === 'not_found' || result.decision === 'not_found') return null;
  const Card = CARDS[payload.type];
  return Card ? <View style={styles.card}><Card r={result} onSuggest={onSuggest} /></View> : null;
}

const styles = StyleSheet.create({
  action: { flexDirection: 'row', alignItems: 'center', gap: 8, alignSelf: 'flex-start', borderWidth: 1,
    borderColor: `${colors.mint}55`, backgroundColor: `${colors.mint}12`, borderRadius: 999, paddingHorizontal: 14, paddingVertical: 8 },
  actionText: { color: colors.text, fontFamily: fonts.semi, fontSize: 13.5 },
  card: { marginTop: 12, paddingTop: 12, borderTopWidth: 1, borderTopColor: colors.border },
  swap: { flexDirection: 'row', alignItems: 'center', gap: 10, marginBottom: 10, flexWrap: 'wrap' },
  swapFrom: { color: colors.muted, fontFamily: fonts.semi, fontSize: 15, textDecorationLine: 'line-through' },
  swapTo: { fontFamily: fonts.heavy, fontSize: 17 },
  pills: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  pill: { flexDirection: 'row', alignItems: 'center', gap: 6, borderWidth: 1, borderRadius: 999, paddingHorizontal: 10, paddingVertical: 5 },
  pillText: { fontFamily: fonts.semi, fontSize: 12.5 },
  dot: { width: 7, height: 7, borderRadius: 4 },
  section: { marginTop: 14 },
  sectionTitle: { color: colors.muted, fontFamily: fonts.bold, fontSize: 11.5, letterSpacing: 0.8, textTransform: 'uppercase', marginBottom: 6 },
  expander: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  expanderText: { color: colors.mint, fontFamily: fonts.semi, fontSize: 13.5 },
  body: { color: colors.text, fontFamily: fonts.regular, fontSize: 14, lineHeight: 21 },
  more: { color: colors.mint, fontFamily: fonts.semi, fontSize: 13, marginTop: 4 },
  bullet: { flexDirection: 'row', gap: 8, marginBottom: 6 },
  bulletText: { flex: 1, color: colors.text, fontFamily: fonts.regular, fontSize: 13.5, lineHeight: 20 },
  row: { flexDirection: 'row', alignItems: 'flex-start', gap: 10, paddingVertical: 8, borderBottomWidth: 1, borderBottomColor: 'rgba(255,255,255,0.05)' },
  rowDot: { width: 8, height: 8, borderRadius: 4, marginTop: 6 },
  rowTitle: { color: colors.text, fontFamily: fonts.bold, fontSize: 14 },
  rowDetail: { color: colors.muted, fontFamily: fonts.regular, fontSize: 12.5, marginTop: 2, lineHeight: 18 },
  rowAside: { fontFamily: fonts.bold, fontSize: 13.5, marginTop: 1 },
  small: { color: colors.muted, fontFamily: fonts.regular, fontSize: 12, lineHeight: 18, marginTop: 10 },
  quote: { borderLeftWidth: 2, borderLeftColor: `${colors.mint}66`, paddingLeft: 10, marginBottom: 10 },
  quoteLabel: { color: colors.mint, fontFamily: fonts.semi, fontSize: 12, marginBottom: 3 },
  facts: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  fact: { backgroundColor: 'rgba(255,255,255,0.04)', borderRadius: 12, paddingHorizontal: 10, paddingVertical: 8, minWidth: '46%', flexGrow: 1 },
  factLabel: { color: colors.muted, fontFamily: fonts.medium, fontSize: 11.5 },
  factValue: { color: colors.text, fontFamily: fonts.bold, fontSize: 14, marginTop: 2 },
  sourceChips: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginBottom: 6 },
  sourceChip: { flexDirection: 'row', alignItems: 'center', gap: 6, maxWidth: '100%', borderWidth: 1,
    borderColor: colors.border, borderRadius: 999, paddingHorizontal: 11, paddingVertical: 6 },
  sourceChipLink: { borderColor: `${colors.mint}55`, backgroundColor: `${colors.mint}0D` },
  sourceChipText: { flexShrink: 1, color: colors.text, fontFamily: fonts.semi, fontSize: 12.5 },
  sources: { marginTop: 14, paddingTop: 10, borderTopWidth: 1, borderTopColor: 'rgba(255,255,255,0.06)', gap: 2 },
  source: { flexDirection: 'row', alignItems: 'flex-start', gap: 8, paddingVertical: 6, paddingHorizontal: 4, borderRadius: 10 },
  sourceIndex: { color: colors.faint, fontFamily: fonts.bold, fontSize: 11.5, width: 12, marginTop: 2 },
  sourceName: { color: colors.text, fontFamily: fonts.semi, fontSize: 12.5 },
  sourceDate: { color: colors.muted, fontFamily: fonts.medium, fontSize: 11.5 },
  sourceNote: { color: colors.muted, fontFamily: fonts.regular, fontSize: 12, lineHeight: 17, marginTop: 1 },
  sourcesText: { color: colors.faint, fontFamily: fonts.medium, fontSize: 11.5, lineHeight: 16 },
  compareHead: { flexDirection: 'row', gap: 12, marginTop: 14, marginBottom: 4 },
  compareName: { flex: 1, color: colors.text, fontFamily: fonts.heavy, fontSize: 14, lineHeight: 19 },
  compareRow: { paddingVertical: 8, borderBottomWidth: 1, borderBottomColor: 'rgba(255,255,255,0.05)' },
  compareLabelRow: { flexDirection: 'row', alignItems: 'center', gap: 5, marginBottom: 3 },
  compareValues: { flexDirection: 'row', gap: 12 },
  compareMissing: { color: colors.faint, fontFamily: fonts.medium },
  compareValue: { flex: 1, color: colors.text, fontFamily: fonts.semi, fontSize: 13.5, lineHeight: 19 },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginTop: 12 },
  chip: { borderWidth: 1, borderColor: `${colors.mint}66`, borderRadius: 999, paddingHorizontal: 14, paddingVertical: 8 },
  chipText: { color: colors.mint, fontFamily: fonts.semi, fontSize: 13.5 },
});
