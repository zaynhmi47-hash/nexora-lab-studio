import { Stack } from "expo-router";
import { GestureHandlerRootView } from "react-native-gesture-handler";
export default function RootLayout(){return <GestureHandlerRootView style={{flex:1}}><Stack screenOptions={{headerShown:false,animation:"fade",contentStyle:{backgroundColor:"#0B1220"}}}><Stack.Screen name="index"/><Stack.Screen name="(tabs)"/><Stack.Screen name="question-bank"/><Stack.Screen name="question-authoring"/><Stack.Screen name="question-bank-analytics"/><Stack.Screen name="question-curriculum"/><Stack.Screen name="question-bank-workbench"/></Stack></GestureHandlerRootView>;}
