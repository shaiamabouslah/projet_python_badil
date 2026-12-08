import Svg, { G, Path } from 'react-native-svg';
import { colors } from '../theme';

export default function Logo({ size = 56 }) {
  return (
    <Svg width={size} height={size} viewBox="0 0 56 56">
      <Path d="M6.4 20.1 A23 23 0 0 1 39.5 8.1" stroke={colors.mint} strokeWidth={2.5} strokeLinecap="round"
        fill="none" strokeOpacity={0.85} />
      <Path d="M43 10.1 L41 5.5 L38 10.7 Z" fill={colors.mint} fillOpacity={0.85} />
      <Path d="M49.6 35.9 A23 23 0 0 1 16.5 47.9" stroke={colors.amber} strokeWidth={2.5} strokeLinecap="round"
        fill="none" strokeOpacity={0.85} />
      <Path d="M13 45.9 L15 50.5 L18 45.3 Z" fill={colors.amber} fillOpacity={0.85} />
      <G transform="rotate(-35 28 28)">
        <Path d="M18 20 H28 V36 H18 A8 8 0 0 1 18 20 Z" fill={colors.mint} />
        <Path d="M28 20 H38 A8 8 0 0 1 38 36 H28 Z" fill={colors.amber} />
      </G>
    </Svg>
  );
}
