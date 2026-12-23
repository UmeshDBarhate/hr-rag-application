export default function Topbar({ activeTab, onChangeTab, isHr }) {
  return (
    <header className="topbar">
      <button
        type="button"
        className={`nav-link ${activeTab === 'chat' ? 'active' : ''}`}
        onClick={() => onChangeTab('chat')}
      >
        Chat
      </button>

      {isHr && (
        <>
          <button
            type="button"
            className={`nav-link ${activeTab === 'docs' ? 'active' : ''}`}
            onClick={() => onChangeTab('docs')}
          >
            Documents (HR)
          </button>
          <button
            type="button"
            className={`nav-link ${activeTab === 'users' ? 'active' : ''}`}
            onClick={() => onChangeTab('users')}
          >
            Users &amp; Depts (HR)
          </button>
        </>
      )}
    </header>
  );
}
