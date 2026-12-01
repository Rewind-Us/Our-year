import { createNativeStackNavigator } from '@react-navigation/native-stack';
import LinkingDemoApp from '../../demo/LinkingDemoApp';
import DevMenuScreen from '../screens/DevMenuScreen';
import PlaceholderScreen from '../screens/PlaceholderScreen';
import { routes } from './routes';

const Stack = createNativeStackNavigator();

// 헤더는 화면마다 Screen 컴포넌트가 그려서 기본 헤더는 꺼요.
export default function RootNavigator() {
  return (
    <Stack.Navigator initialRouteName="Start" screenOptions={{ headerShown: false }}>
      {routes.map((route) => (
        <Stack.Screen
          key={route.name}
          name={route.name}
          component={route.component || PlaceholderScreen}
          options={{ title: route.title.replace(/\n/g, ' '), presentation: route.presentation || 'card' }}
        />
      ))}
      {__DEV__ ? <Stack.Screen name="DevMenu" component={DevMenuScreen} options={{ presentation: 'modal' }} /> : null}
      {__DEV__ ? (
        <Stack.Screen name="LegacyDemo" component={LinkingDemoApp} options={{ headerShown: true, title: '예전 웹 체험판' }} />
      ) : null}
    </Stack.Navigator>
  );
}
