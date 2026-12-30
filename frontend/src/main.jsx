import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import './index.css';
import App from './App.jsx';
import InstallButton from './components/InstallButton.jsx';
import OfflineNotice from './components/OfflineNotice.jsx';
import ErrorBoundary from './components/ErrorBoundary.jsx';

if ('serviceWorker' in navigator) {
  navigator.serviceWorker.register('/sw.js').catch(() => {});
}

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <ErrorBoundary>
      <App />
      <InstallButton />
      <OfflineNotice />
    </ErrorBoundary>
  </StrictMode>
);
