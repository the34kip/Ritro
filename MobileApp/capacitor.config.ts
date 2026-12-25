import type { CapacitorConfig } from '@capacitor/cli';

const config: CapacitorConfig = {
  appId: 'ir.ritrohub.mobile',
  appName: 'Ritro',
  webDir: 'www',
  server: {
    url: 'https://ritrohub.ir/m',
    cleartext: false
  },
  android: {
    allowMixedContent: false
  }
};

export default config;
