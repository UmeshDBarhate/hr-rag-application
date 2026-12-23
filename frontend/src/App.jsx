import { useEffect, useState } from 'react';
import { fetchChatDetail, fetchChats } from './api/client';
import ChatPanel from './components/ChatPanel';
import DocumentsPanel from './components/DocumentsPanel';
import Sidebar from './components/Sidebar';
import Topbar from './components/Topbar';
import UsersPanel from './components/UsersPanel';
import { useAuth } from './context/AuthContext';
import LoginPage from './pages/LoginPage';

export default function App() {
  const { user, loading } = useAuth();
  const [activeTab, setActiveTab] = useState('chat');
  const [chats, setChats] = useState([]);
  const [activeSessionId, setActiveSessionId] = useState(null);
  const [messages, setMessages] = useState([]);

  const refreshChats = async () => {
    try {
      const data = await fetchChats();
      setChats(data);
    } catch {
      setChats([]);
    }
  };

  useEffect(() => {
    if (user) {
      setActiveTab('chat');
      setActiveSessionId(null);
      setMessages([]);
      refreshChats();
    }
  }, [user]);

  if (loading) {
    return (
      <div className="login-wrap">
        <div style={{ color: 'var(--text-muted)' }}>Loading portal...</div>
      </div>
    );
  }

  if (!user) {
    return <LoginPage />;
  }

  const isHr = user.role === 'hr';

  const handleNewChat = () => {
    setActiveTab('chat');
    setActiveSessionId(null);
    setMessages([]);
  };

  const handleSelectChat = async (sessionId) => {
    setActiveTab('chat');
    setActiveSessionId(sessionId);
    try {
      const detail = await fetchChatDetail(sessionId);
      setMessages(detail.messages || []);
    } catch {
      setMessages([]);
    }
  };

  const handleSessionCreated = (newSessionId) => {
    setActiveSessionId(newSessionId);
    refreshChats();
  };

  return (
    <div className="app-shell">
      <Sidebar
        chats={chats}
        activeSessionId={activeSessionId}
        onNewChat={handleNewChat}
        onSelectChat={handleSelectChat}
      />

      <div className="main-col">
        <Topbar activeTab={activeTab} onChangeTab={setActiveTab} isHr={isHr} />

        {activeTab === 'chat' && (
          <ChatPanel
            messages={messages}
            sessionId={activeSessionId}
            onMessagesUpdate={setMessages}
            onSessionCreated={handleSessionCreated}
          />
        )}

        {activeTab === 'docs' && isHr && <DocumentsPanel />}
        {activeTab === 'users' && isHr && <UsersPanel />}
      </div>
    </div>
  );
}
