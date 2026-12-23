import { useAuth } from '../context/AuthContext';

export default function Sidebar({
  chats,
  activeSessionId,
  onNewChat,
  onSelectChat,
}) {
  const { user, logout } = useAuth();

  return (
    <aside className="sidebar">
      <div className="brand-mark">
        <span className="brand-dot">HR</span>
        HR Portal
      </div>

      <button className="btn btn-primary btn-full" type="button" onClick={onNewChat}>
        + New Chat
      </button>

      <div className="sidebar-section">Recent Chats</div>

      <div className="chat-list">
        {chats.length === 0 ? (
          <div style={{ fontSize: '12px', color: 'var(--text-muted)', padding: '4px 6px' }}>
            No conversations yet.
          </div>
        ) : (
          chats.map((c) => (
            <button
              key={c.id}
              type="button"
              className={`chat-item ${activeSessionId === c.id ? 'active' : ''}`}
              onClick={() => onSelectChat(c.id)}
              title={c.title}
            >
              {c.title}
            </button>
          ))
        )}
      </div>

      <div className="sidebar-footer">
        <div style={{ minWidth: 0 }}>
          <div style={{ fontWeight: 600, fontSize: '13px', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
            {user.full_name}
          </div>
          <span className="role-pill">
            {user.role} · {user.employee_id}
          </span>
        </div>
        <button
          type="button"
          className="btn btn-outline"
          style={{ padding: '5px 10px', fontSize: '12px' }}
          onClick={logout}
        >
          Logout
        </button>
      </div>
    </aside>
  );
}
