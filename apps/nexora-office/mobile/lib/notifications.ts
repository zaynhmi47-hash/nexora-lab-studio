import AsyncStorage from "@react-native-async-storage/async-storage";
import * as Notifications from "expo-notifications";
import { Platform } from "react-native";

Notifications.setNotificationHandler({
  handleNotification: async () => ({
    shouldShowAlert: true,
    shouldPlaySound: true,
    shouldSetBadge: false,
    shouldShowBanner: true,
    shouldShowList: true,
  }),
});
import { disableOfficePushToken, registerOfficePushToken } from "@/lib/api";

const DEVICE_ID_KEY = "nexora.office.push.device-id.v1";
const REGISTERED_KEY = "nexora.office.push.registered.v1";

function createDeviceId() {
  return `office-${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}-${Math.random().toString(36).slice(2)}`;
}

async function getStableDeviceId() {
  const stored = await AsyncStorage.getItem(DEVICE_ID_KEY);
  if (stored) return stored;
  const generated = createDeviceId();
  await AsyncStorage.setItem(DEVICE_ID_KEY, generated);
  return generated;
}

export async function enableOfficePushNotifications() {
  if (Platform.OS !== "android") {
    throw new Error("Registrasi push native saat ini hanya diaktifkan untuk Android. Dukungan APNs iOS memerlukan provider terpisah.");
  }

  await Notifications.setNotificationChannelAsync("security-incidents", {
    name: "Security incidents",
    importance: Notifications.AndroidImportance.HIGH,
    vibrationPattern: [0, 250, 150, 250],
    lightColor: "#244B75",
  });

  let permission = await Notifications.getPermissionsAsync();
  if (!permission.granted) permission = await Notifications.requestPermissionsAsync();
  if (!permission.granted) throw new Error("Izin notifikasi belum diberikan.");

  const nativeToken = await Notifications.getDevicePushTokenAsync();
  if (typeof nativeToken.data !== "string" || nativeToken.data.length < 20) {
    throw new Error("Firebase tidak mengembalikan token perangkat yang valid.");
  }

  const deviceId = await getStableDeviceId();
  await registerOfficePushToken({
    device_id: deviceId,
    push_token: nativeToken.data,
    platform: "android",
    display_name: "Nexora Office Android",
  });
  await AsyncStorage.setItem(REGISTERED_KEY, "true");
  return { deviceId };
}

export async function disableOfficePushNotifications() {
  const deviceId = await AsyncStorage.getItem(DEVICE_ID_KEY);
  if (!deviceId) return;
  await disableOfficePushToken(deviceId);
  await AsyncStorage.removeItem(REGISTERED_KEY);
}

export async function getOfficePushPermissionState() {
  if (Platform.OS !== "android") return "unsupported" as const;
  const permission = await Notifications.getPermissionsAsync();
  const registered = await AsyncStorage.getItem(REGISTERED_KEY);
  return permission.granted && registered === "true" ? "granted" as const : "not_granted" as const;
}
