import { useState } from 'react';
import { askQuestion } from '../api/client';

export default function ChatPanel({
  messages,
  sessionId,
  onMessagesUpdate,
  onSessionCreated,
}) {
  const [question, setQuestion] = useState('');
  const [sending, setSending] = useState(false);
  const [error, setError] = useState('');

  const handleSend = async (e) => {
    e.preventDefault();
    const trimmed = question.trim();
    if (!trimmed || sending) return;

    setError('');
    setQuestion('');
    const optimisticUser = { id: `tmp-${Date.now()}`, role: 'user', content: trimmed, sources: [] };
    onMessagesUpdate([...messages, optimisticUser]);
    setSending(true);

    try {
      const res = await askQuestion(trimmed, sessionId);
      const assistantMsg = {
        id: `ai-${Date.now()}`,
        role: 'assistant',
        content: res.answer,
        sources: res.sources || [],
      };
      onMessagesUpdate([...messages, optimisticUser, assistantMsg]);
      if (!sessionId && res.session_id) {
        onSessionCreated(res.session_id);
      }
    } catch (err) {
      setError(err.message || 'Failed to get response');
      onMessagesUpdate(messages);
      setQuestion(trimmed);
    } finally {
      setSending(false);
    }
  };

  return (
    <>
      <div className="chat-body">
        {error && <div className="alert alert-error">{error}</div>}

        {messages.length === 0 ? (
          <div className="empty-state">
            <h2>Ask about HR Policies or Attendance</h2>
            <p>Answers are grounded in your accessible HR documents with version citations.</p>
          </div>
        ) : (
          messages.map((msg) =>
            msg.role === 'user' ? (
              <div key={msg.id} className="msg-user">
                {msg.content}
              </div>
            ) : (
              <div key={msg.id} className="msg-ai">
                <div className="msg-ai-label">HR Assistant</div>
                <div>{msg.content}</div>
                {msg.sources && msg.sources.length > 0 && (
                  <div className="citations">
                    {msg.sources.map((src, idx) => (
                      <span key={idx} className="citation-chip">
                        {src.source} · v{src.version || 1}
                        {src.locator ? ` · ${src.locator}` : ''}
                      </span>
                    ))}
                  </div>
                )}
              </div>
            )
          )
        )}

        {sending && (
          <div className="msg-ai">
            <div className="msg-ai-label">HR Assistant</div>
            <div style={{ color: 'var(--text-muted)' }}>Searching HR documents...</div>
          </div>
        )}
      </div>

      <form className="chat-composer" onSubmit={handleSend}>
        <div className="composer-inner">
          <input
            className="input"
            type="text"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder={sessionId ? 'Ask a follow-up question...' : 'Ask an HR or attendance question...'}
            disabled={sending}
          />
          <button className="btn btn-primary" type="submit" disabled={sending || !question.trim()}>
            {sending ? 'Sending...' : 'Send'}
          </button>
        </div>
      </form>
    </>
  );
}
