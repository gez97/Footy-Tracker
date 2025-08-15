\
import React from "react";
import { NavigationContainer } from "@react-navigation/native";
import { createNativeStackNavigator } from "@react-navigation/native-stack";
import Live from "./screens/Live";
import Standings from "./screens/Standings";
import News from "./screens/News";
import { View, Text, TouchableOpacity } from "react-native";

const Stack = createNativeStackNavigator();
function Tabs({ navigation }) {
  const go = (screen) => () => navigation.navigate(screen);
  return (
    <View style={{ flexDirection:"row", borderBottomWidth:1, borderColor:"#eee" }}>
      {["Live","Standings","News"].map((t) => (
        <TouchableOpacity key={t} onPress={go(t)} style={{flex:1, padding:14, alignItems:"center"}}>
          <Text style={{fontWeight:"bold"}}>{t}</Text>
        </TouchableOpacity>
      ))}
    </View>
  );
}

export default function App() {
  return (
    <NavigationContainer>
      <Stack.Navigator>
        <Stack.Screen name="Live" component={Live} options={{ headerTitle: (props) => <Tabs {...props} /> }} />
        <Stack.Screen name="Standings" component={Standings} options={{ headerTitle: (props) => <Tabs {...props} /> }} />
        <Stack.Screen name="News" component={News} options={{ headerTitle: (props) => <Tabs {...props} /> }} />
      </Stack.Navigator>
    </NavigationContainer>
  );
}
