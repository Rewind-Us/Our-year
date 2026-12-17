import AsyncStorage from '@react-native-async-storage/async-storage';
import * as ImagePicker from 'expo-image-picker';

// 프로필 사진이에요. 서버에 사진 저장 API가 없어서 이 휴대폰에만 기억해요.
const KEY = 'ouryear.profilePhoto';

export async function getProfilePhoto() {
  try {
    return await AsyncStorage.getItem(KEY);
  } catch {
    return null;
  }
}

export async function setProfilePhoto(uri) {
  try {
    if (uri) await AsyncStorage.setItem(KEY, uri);
    else await AsyncStorage.removeItem(KEY);
  } catch {
    // 무시해요.
  }
}

// 앨범에서 사진을 골라 동그랗게 자를 수 있게 정사각형으로 잘라요. 고르지 않으면 null.
export async function pickProfilePhoto() {
  const result = await ImagePicker.launchImageLibraryAsync({
    mediaTypes: ['images'],
    allowsEditing: true,
    aspect: [1, 1],
    quality: 0.7,
  });
  if (result.canceled || !result.assets?.length) return null;
  const uri = result.assets[0].uri;
  await setProfilePhoto(uri);
  return uri;
}
