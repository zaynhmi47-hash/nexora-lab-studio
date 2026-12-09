import AsyncStorage from "@react-native-async-storage/async-storage";
import * as Notifications from "expo-notifications";
import { Platform } from "react-native";
import { disableOfficePushToken, registerOfficePushToken } from "@/lib/api";

const DEVICE_ID_KEY = "nexora.office.push-device-id";

async function getStableDeviceId() {
  const existing = await AsyncStorage.getItem(DEVICE_ID_KEY);
  if (existing) return existing;
  const randomPart = Array.from({ length: 4 }, () =>
    Math.floor(Math.random() * 0x100000000).toString(16).padStart(8, "0"),
  ).join("");
  const value = `office-${randomPart}`;
  await AsyncStorage.setItem(DEVICE_ID_KEY, value);
  return value;
}

export async function enableOfficePushNotifications() {
  if (Platform.OS !== "android") {
    throw new Error("Registrasi token native FCM saat ini hanya diaktifkan untuk Android. Dukungan iOS memerlukan konfigurasi APNs/FCM dan pengujian native tersendiri.");
  }
  await Notifications.setNotificationChannelAsync("security-incidents", {
    name: "Security incidents",
    importance: Notifications.AndroidImportance.HIGH,
    vibrationPattern: [0, 250, 250, 250],
  });
  let permission = await Notifications.getPermissionsAsync();
  if (!permission.granted) permission = await Notifications.requestPermissionsAsync();
  if (!permission.granted) throw new Error("Izin notifikasi belum diberikan.");

  const tokenResult = await Notifications.getDevicePushTokenAsync();
  const pushToken = String(tokenResult.data ?? "").trim();
  if (!pushToken) throw new Error("Firebase tidak mengembalikan token perangkat.");
  const deviceId = await getStableDeviceId();
  await registerOfficePushToken({
    device_id: deviceId,
    push_token: pushToken,
    platform: "android",
    display_name: "Nexora Office · Android",
  });
  return { deviceId };
}

export async function disableOfficePushNotifications() {
  const deviceId = await AsyncStorage.getItem(DEVICE_ID_KEY);
  if (!deviceId) return;
  await disableOfficePushToken(deviceId);
}
