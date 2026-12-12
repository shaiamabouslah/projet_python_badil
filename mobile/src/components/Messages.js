import { useEffect, useRef, useState } from 'react';
import { Animated, Easing, StyleSheet, Text, View } from 'react-native';
import { LinearGradient } from 'expo-linear-gradient';
import { colors, fonts, nativeDriver } from '../theme';
import Logo from './Logo';
import ResultCard from './ResultCard';

function useAppear() {
  const value = useRef(new Animated.Value(0)).current;
  useEffect(() => {
    Animated.timing(value, { toValue: 1, duration: 260, easing: Easing.out(Easing.cubic), useNativeDriver: nativeDriver }).start();
  }, [value]);
  return { opacity: value, transform: [{ translateY: value.interpolate({ inputRange: [0, 1], outputRange: [10, 0] }) }] };
}

const REVEAL_TICK = 30;
const REVEAL_TICKS = 55;

function useReveal(text, active) {
  const parts = useRef(text.split(/(\s+)/)).current;
  const [shown, setShown] = useState(active ? 0 : parts.length);
  useEffect(() => {
    if (!active) return undefined;
    const step = Math.max(2, Math.ceil(parts.length / REVEAL_TICKS));
    const timer = setInterval(() => {
      setShown((n) => {
        if (n + step >= parts.length) clearInterval(timer);
        return Math.min(parts.length, n + step);
      });
    }, REVEAL_TICK);
    return () => clearInterval(timer);
  }, [active, parts]);
  return { text: parts.slice(0, shown).join(''), done: shown >= parts.length };
}

function FadeIn({ children }) {
  const appear = useAppear();
  return <Animated.View style={appear}>{children}</Animated.View>;
}

export function MessageBubble({ message, onSuggest }) {
  const appear = useAppear();
  const reveal = useReveal(message.content, message.role === 'assistant' && message.fresh);
  if (message.role === 'user') {
    return (
      <Animated.View style={[styles.userRow, appear]}>
        <LinearGradient colors={['#1E9E90', '#137A72']} start={{ x: 0, y: 0 }} end={{ x: 1, y: 1 }}
          style={[styles.userBubble, message.pending && { opacity: 0.75 }]}>
          <Text style={styles.userText}>{message.content}</Text>
        </LinearGradient>
      </Animated.View>
    );
  }
  return (
    <Animated.View style={[styles.assistantRow, appear]}>
      <View style={styles.avatar}><Logo size={22} /></View>
      <View style={styles.assistantBubble}>
        <Text style={styles.assistantText}>{reveal.text}</Text>
        {reveal.done ? (
          message.fresh ? <FadeIn><ResultCard payload={message.payload} onSuggest={onSuggest} /></FadeIn>
            : <ResultCard payload={message.payload} onSuggest={onSuggest} />
        ) : null}
      </View>
    </Animated.View>
  );
}

function Dot({ delay }) {
  const value = useRef(new Animated.Value(0)).current;
  useEffect(() => {
    const animation = Animated.loop(Animated.sequence([
      Animated.delay(delay),
      Animated.timing(value, { toValue: 1, duration: 320, useNativeDriver: nativeDriver }),
      Animated.timing(value, { toValue: 0, duration: 320, useNativeDriver: nativeDriver }),
      Animated.delay(480 - delay),
    ]));
    animation.start();
    return () => animation.stop();
  }, [value, delay]);
  return (
    <Animated.View style={[styles.dot, {
      opacity: value.interpolate({ inputRange: [0, 1], outputRange: [0.3, 1] }),
      transform: [{ translateY: value.interpolate({ inputRange: [0, 1], outputRange: [0, -4] }) }],
    }]} />
  );
}

export function Typing() {
  const appear = useAppear();
  return (
    <Animated.View style={[styles.assistantRow, appear]}>
      <View style={styles.avatar}><Logo size={22} /></View>
      <View style={[styles.assistantBubble, styles.typing]}>
        <Dot delay={0} />
        <Dot delay={160} />
        <Dot delay={320} />
        <Text style={styles.typingText}>Badil vérifie…</Text>
      </View>
    </Animated.View>
  );
}

const styles = StyleSheet.create({
  userRow: { alignItems: 'flex-end', marginBottom: 14 },
  userBubble: { maxWidth: '82%', borderRadius: 20, borderBottomRightRadius: 6, paddingHorizontal: 16, paddingVertical: 11 },
  userText: { color: '#F2FFFC', fontFamily: fonts.medium, fontSize: 15, lineHeight: 22 },
  assistantRow: { flexDirection: 'row', alignItems: 'flex-start', gap: 10, marginBottom: 16 },
  avatar: { width: 34, height: 34, borderRadius: 17, backgroundColor: colors.glass, borderWidth: 1,
    borderColor: colors.border, alignItems: 'center', justifyContent: 'center', marginTop: 2 },
  assistantBubble: { flexShrink: 1, maxWidth: 680, backgroundColor: colors.glass, borderColor: colors.border, borderWidth: 1,
    borderRadius: 20, borderTopLeftRadius: 6, paddingHorizontal: 16, paddingVertical: 13 },
  assistantText: { color: colors.text, fontFamily: fonts.regular, fontSize: 15, lineHeight: 23 },
  typing: { flexDirection: 'row', alignItems: 'center', gap: 5 },
  dot: { width: 7, height: 7, borderRadius: 4, backgroundColor: colors.mint },
  typingText: { color: colors.muted, fontFamily: fonts.medium, fontSize: 13, marginLeft: 8 },
});
