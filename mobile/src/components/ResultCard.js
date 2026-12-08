import { useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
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
const SOURCE_NAMES = { 'CNAM reimbursed-medicines list': 'CNAM', 'BDPM (ANSM)': 'BDPM' };

function followUp(type, suggestion, route) {
  if (type === 'cheaper') return `${suggestion} moins cher`;
  if (type === 'leaflet') return `${suggestion} : ${route?.question || 'notice'}`;
  if (type === 'lookup') return `C'est quoi ${suggestion} ?`;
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

function Sources({ citations, disclaimer }) {
  const seen = new Map();
  for (const c of citations || []) {
    const name = SOURCE_NAMES[c.source] || c.source;
    if (!seen.has(name)) seen.set(name, c.date);
  }
  if (!seen.size && !disclaimer) return null;
  const list = [...seen].map(([name, date]) => (date ? `${name} (${date})` : name)).join(' · ');
  return (
    <View style={styles.sources}>
      {seen.size ? <Text style={styles.sourcesText}>Sources : {list}</Text> : null}
      {disclaimer ? <Text style={styles.sourcesText}>{disclaimer}</Text> : null}
    </View>
  );
}

function Row({ title, detail, aside, asideColor = colors.text, tint }) {
  return (
    <View style={styles.row}>
      {tint ? <View style={[styles.rowDot, { backgroundColor: tint }]} /> : null}
      <View style={{ flex: 1 }}>
        <Text style={styles.rowTitle}>{title}</Text>
        {detail ? <Text style={styles.rowDetail}>{detail}</Text> : null}
      </View>
      {aside ? <Text style={[styles.rowAside, { color: asideColor }]}>{aside}</Text> : null}
    </View>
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
            <Row key={m.pct_code} title={m.brand_name} tint={colors.mint}
              detail={[m.active_ingredient, m.matched_indication && `« ${m.matched_indication.slice(0, 110)}… »`]
                .filter(Boolean).join('\n')}
              aside={m.public_price_dt != null ? `${m.public_price_dt} DT` : null} />
          ))}
        </Section>
      ) : null}
      {r.parapharmacy?.length ? (
        <Section title="Parapharmacie · non vérifié">
          {r.parapharmacy_note ? <Text style={[styles.small, { marginBottom: 6 }]}>{r.parapharmacy_note}</Text> : null}
          {r.parapharmacy.map((p) => (
            <Row key={p.url} title={p.name} tint={colors.amber} detail={p.availability}
              aside={p.price_dt != null ? `${p.price_dt} DT` : null} />
          ))}
        </Section>
      ) : null}
      <Sources citations={r.citations} disclaimer={r.disclaimer} />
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

const CARDS = { substitute: SubstituteCard, cheaper: CheaperCard, symptom: SymptomCard, leaflet: LeafletCard, lookup: LookupCard };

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
  return Card ? <View style={styles.card}><Card r={result} /></View> : null;
}

const styles = StyleSheet.create({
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
  sources: { marginTop: 12, gap: 4 },
  sourcesText: { color: colors.faint, fontFamily: fonts.medium, fontSize: 11.5, lineHeight: 16 },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginTop: 12 },
  chip: { borderWidth: 1, borderColor: `${colors.mint}66`, borderRadius: 999, paddingHorizontal: 14, paddingVertical: 8 },
  chipText: { color: colors.mint, fontFamily: fonts.semi, fontSize: 13.5 },
});
