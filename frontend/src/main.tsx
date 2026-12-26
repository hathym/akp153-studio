import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import '@fontsource-variable/bricolage-grotesque';
import '@fontsource-variable/dm-sans';
import '@mercuryui/ui/tokens.css';
import '@mercuryui/ui/styles.css';
import './styles/studio.css';
import { MotionProvider, ThemeProvider, Toaster } from '@mercuryui/ui';
import { App } from './App';

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <ThemeProvider
      defaultTheme="dark"
      defaultAccent="tangerine"
      defaultDensity="compact"
      defaultExpression="expressive"
    >
      <MotionProvider mode="system">
        <Toaster>
          <App />
        </Toaster>
      </MotionProvider>
    </ThemeProvider>
  </StrictMode>,
);
