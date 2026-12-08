import { Platform } from 'react-native';

export const colors = {
  bg0: '#03141A',
  bg1: '#062A30',
  bg2: '#0B3A3B',
  mint: '#5EEAD4',
  mintDeep: '#0F9F8F',
  amber: '#F4B860',
  text: '#ECF6F4',
  muted: '#93B5B1',
  faint: '#5F807C',
  glass: 'rgba(6, 30, 36, 0.78)',
  glassLight: 'rgba(255, 255, 255, 0.06)',
  border: 'rgba(148, 230, 214, 0.16)',
  danger: '#F87171',
  ink: '#02262A',
};

export const tierColors = { green: '#34D399', yellow: '#FACC15', orange: '#FB923C', red: '#F87171' };

export const fonts = {
  regular: 'Manrope_400Regular',
  medium: 'Manrope_500Medium',
  semi: 'Manrope_600SemiBold',
  bold: 'Manrope_700Bold',
  heavy: 'Manrope_800ExtraBold',
};

export const noOutline = Platform.OS === 'web' ? { outlineStyle: 'none' } : {};

export const nativeDriver = Platform.OS !== 'web';
