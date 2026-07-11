import { AppRegistry } from 'react-native';
import App from './App';

// Register + mount through react-native-web's AppRegistry so this entrypoint
// mirrors a real React Native application shell.
AppRegistry.registerComponent('LangGraphAgent', () => App);
AppRegistry.runApplication('LangGraphAgent', {
  rootTag: document.getElementById('root'),
});
