import { useEffect } from 'react';
import { Navigate, Route, Routes, useLocation } from 'react-router-dom';
import { useApp } from './context/AppState.jsx';
import BottomNav from './components/BottomNav.jsx';
import Login from './pages/Login.jsx';
import Register from './pages/Register.jsx';
import Home from './pages/Home.jsx';
import Win from './pages/Win.jsx';
import Trend from './pages/Trend.jsx';
import Orders from './pages/Orders.jsx';
import Search from './pages/Search.jsx';
import Promotion from './pages/Promotion.jsx';
import RedEnvelope, { AddRedEnvelope } from './pages/RedEnvelope.jsx';
import LuckDraw from './pages/LuckDraw.jsx';
import Complaints, { AddComplaint } from './pages/Complaints.jsx';
import Security from './pages/Security.jsx';
import About from './pages/About.jsx';
import My from './pages/My.jsx';
import Inbox from './pages/Inbox.jsx';
import NoticePopup from './components/NoticePopup.jsx';

function Guard({ children }) {
  const { user } = useApp();
  return user ? children : <Navigate to="/login" replace />;
}
function ScrollTop() {
  const { pathname } = useLocation();
  useEffect(() => { window.scrollTo(0, 0); }, [pathname]);
  return null;
}
const NO_NAV = ['/login', '/register', '/forgot', '/trend'];

export default function App() {
  const { pathname } = useLocation();
  return (
    <div className="app">
      <ScrollTop />
      <main className="content">
        <Routes>
          <Route path="/login" element={<Login />} />
          <Route path="/register" element={<Register />} />
          <Route path="/forgot" element={<Register mode="forgot" />} />
          <Route path="/" element={<Home />} />
          <Route path="/win" element={<Guard><Win /></Guard>} />
          <Route path="/trend" element={<Guard><Trend /></Guard>} />
          <Route path="/orders" element={<Guard><Orders /></Guard>} />
          <Route path="/search" element={<Search />} />
          <Route path="/promotion" element={<Guard><Promotion /></Guard>} />
          <Route path="/redenvelope" element={<Guard><RedEnvelope /></Guard>} />
          <Route path="/addredenvelope" element={<Guard><AddRedEnvelope /></Guard>} />
          <Route path="/luckdraw" element={<Guard><LuckDraw /></Guard>} />
          <Route path="/complaints" element={<Guard><Complaints /></Guard>} />
          <Route path="/addcomplaints" element={<Guard><AddComplaint /></Guard>} />
          <Route path="/security" element={<Guard><Security /></Guard>} />
          <Route path="/about" element={<About />} />
          <Route path="/my" element={<Guard><My /></Guard>} />
          <Route path="/inbox" element={<Guard><Inbox /></Guard>} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </main>
      {!NO_NAV.includes(pathname) && <BottomNav />}
      <NoticePopup />
    </div>
  );
}
