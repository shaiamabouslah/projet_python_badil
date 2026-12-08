import { memo, useEffect, useMemo, useRef } from 'react';
import { Animated, Easing, StyleSheet, useWindowDimensions, View } from 'react-native';
import { LinearGradient } from 'expo-linear-gradient';
import { colors, nativeDriver } from '../theme';

const PORTRAIT = require('../../assets/bg-portrait.jpg');
const LANDSCAPE = require('../../assets/bg-landscape.jpg');
const ZOOM_MS = 38000;
const PARTICLES = 16;
const TINTS = [colors.amber, colors.mint, colors.amber, '#9AF5E4'];

function makeParticles() {
  return Array.from({ length: PARTICLES }, (_, i) => ({
    left: Math.random(),
    size: 6 + Math.random() * 22,
    duration: 16000 + Math.random() * 22000,
    delay: Math.random() * 14000,
    drift: (Math.random() - 0.5) * 60,
    tint: TINTS[i % TINTS.length],
    peak: 0.25 + Math.random() * 0.35,
  }));
}

function Particle({ particle, width, height }) {
  const progress = useRef(new Animated.Value(0)).current;
  useEffect(() => {
    const animation = Animated.loop(Animated.sequence([
      Animated.delay(particle.delay),
      Animated.timing(progress, { toValue: 1, duration: particle.duration, easing: Easing.linear, useNativeDriver: nativeDriver }),
      Animated.timing(progress, { toValue: 0, duration: 0, useNativeDriver: nativeDriver }),
    ]));
    animation.start();
    return () => animation.stop();
  }, [progress, particle]);
  const size = particle.size;
  return (
    <Animated.View style={{
      position: 'absolute',
      left: particle.left * width,
      top: height,
      width: size * 3,
      height: size * 3,
      alignItems: 'center',
      justifyContent: 'center',
      opacity: progress.interpolate({ inputRange: [0, 0.15, 0.8, 1], outputRange: [0, particle.peak, particle.peak, 0] }),
      transform: [
        { translateY: progress.interpolate({ inputRange: [0, 1], outputRange: [0, -height - size * 3] }) },
        { translateX: progress.interpolate({ inputRange: [0, 0.5, 1], outputRange: [0, particle.drift, 0] }) },
      ],
    }}>
      <View style={{ position: 'absolute', width: size * 3, height: size * 3, borderRadius: size * 1.5,
        backgroundColor: particle.tint, opacity: 0.12 }} />
      <View style={{ width: size, height: size, borderRadius: size / 2, backgroundColor: particle.tint, opacity: 0.55 }} />
    </Animated.View>
  );
}

function PhotoBackground({ dim = 0 }) {
  const { width, height } = useWindowDimensions();
  const zoom = useRef(new Animated.Value(0)).current;
  const particles = useMemo(makeParticles, []);

  useEffect(() => {
    const animation = Animated.loop(Animated.sequence([
      Animated.timing(zoom, { toValue: 1, duration: ZOOM_MS, easing: Easing.inOut(Easing.sin), useNativeDriver: nativeDriver }),
      Animated.timing(zoom, { toValue: 0, duration: ZOOM_MS, easing: Easing.inOut(Easing.sin), useNativeDriver: nativeDriver }),
    ]));
    animation.start();
    return () => animation.stop();
  }, [zoom]);

  const source = width > height ? LANDSCAPE : PORTRAIT;
  const transform = [
    { scale: zoom.interpolate({ inputRange: [0, 1], outputRange: [1.04, 1.14] }) },
    { translateX: zoom.interpolate({ inputRange: [0, 1], outputRange: [-8, 10] }) },
  ];

  return (
    <View style={styles.frame} pointerEvents="none">
      <Animated.Image source={source} resizeMode="cover" style={[styles.photo, { width, height, transform }]} />
      <LinearGradient
        colors={['rgba(3,20,26,0.35)', `rgba(3,20,26,${0.45 + dim * 0.35})`, `rgba(3,20,26,${0.8 + dim * 0.15})`]}
        locations={[0, 0.5, 1]} style={StyleSheet.absoluteFill} />
      <View style={[StyleSheet.absoluteFill, { backgroundColor: `rgba(3,20,26,${dim * 0.35})` }]} />
      {particles.map((p, i) => <Particle key={i} particle={p} width={width} height={height} />)}
    </View>
  );
}

const styles = StyleSheet.create({
  frame: { ...StyleSheet.absoluteFillObject, overflow: 'hidden', backgroundColor: colors.bg0 },
  photo: { position: 'absolute', top: 0, left: 0 },
});

export default memo(PhotoBackground);
