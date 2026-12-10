import React from 'react';
import ReactDOM from 'react-dom/client';
import { HashRouter as BrowserRouter, Route, Routes } from 'react-router-dom';
import App from './App.jsx';
import AdminApp from './admin/AdminApp.jsx';
import { AppProvider } from './context/AppState.jsx';
import './styles.css';

// #/admin is mounted outside the player AppProvider: the admin panel has its own state (src/admin/).
ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <BrowserRouter>
      <Routes>
        <Route path="/admin/*" element={<AdminApp />} />
        <Route path="*" element={<AppProvider><App /></AppProvider>} />
      </Routes>
    </BrowserRouter>
  </React.StrictMode>
);
