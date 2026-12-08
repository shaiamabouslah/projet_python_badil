import AsyncStorage from '@react-native-async-storage/async-storage';

const TOKEN_KEY = 'badil.token';
const profileKey = (userId) => `badil.profile.${userId}`;

export const EMPTY_PROFILE = { pregnant: false, breastfeeding: false, age_years: null, allergies: [] };

export const loadToken = () => AsyncStorage.getItem(TOKEN_KEY);
export const saveToken = (token) => AsyncStorage.setItem(TOKEN_KEY, token);
export const clearToken = () => AsyncStorage.removeItem(TOKEN_KEY);

export async function loadProfile(userId) {
  const raw = await AsyncStorage.getItem(profileKey(userId));
  return raw ? { ...EMPTY_PROFILE, ...JSON.parse(raw) } : EMPTY_PROFILE;
}

export const saveProfile = (userId, profile) => AsyncStorage.setItem(profileKey(userId), JSON.stringify(profile));

export function profileActive(profile) {
  return profile.pregnant || profile.breastfeeding || profile.age_years != null || profile.allergies.length > 0;
}
