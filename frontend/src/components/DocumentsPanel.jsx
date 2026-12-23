import { useEffect, useState } from 'react';
import { fetchDocuments, ingestDocument } from '../api/client';

function formatDate(iso) {
  if (!iso) return '-';
  return new Date(iso).toLocaleString();
}

export default function DocumentsPanel() {
  const [docs, setDocs] = useState([]);
  const [onlyActive, setOnlyActive] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [statusMsg, setStatusMsg] = useState('');

  const [file, setFile] = useState(null);
  const [docKey, setDocKey] = useState('');
  const [docType, setDocType] = useState('policy');
  const [allowedRoles, setAllowedRoles] = useState('hr,manager,employee');
  const [uploading, setUploading] = useState(false);

  const loadDocs = async (activeFilter) => {
    setLoading(true);
    setError('');
    try {
      const data = await fetchDocuments(activeFilter ? true : null);
      setDocs(data);
    } catch (err) {
      setError(err.message || 'Failed to load documents');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadDocs(onlyActive);
  }, [onlyActive]);

  const handleUpload = async (e) => {
    e.preventDefault();
    if (!file) {
      setError('Please select a PDF, DOCX, or Excel file.');
      return;
    }
    setUploading(true);
    setError('');
    setStatusMsg('');

    const formData = new FormData();
    formData.append('file', file);
    formData.append('doc_type', docType);
    formData.append('allowed_roles', allowedRoles);
    if (docKey.trim()) {
      formData.append('doc_key', docKey.trim());
    }

    try {
      const res = await ingestDocument(formData);
      setStatusMsg(
        `Document "${res.doc_key}" (v${res.version}) ${res.status}.`
      );
      setFile(null);
      e.target.reset();
      await loadDocs(onlyActive);
    } catch (err) {
      setError(err.message || 'Upload failed');
    } finally {
      setUploading(false);
    }
  };

  return (
    <div className="panel-wrap">
      <form className="card" onSubmit={handleUpload}>
        <div className="card-title">Upload New or Updated HR Document</div>

        {error && <div className="alert alert-error">{error}</div>}
        {statusMsg && <div className="alert alert-success">{statusMsg}</div>}

        <div className="form-grid">
          <div className="field" style={{ margin: 0 }}>
            <label>Document File (PDF / DOCX / XLSX)</label>
            <input
              className="input"
              type="file"
              accept=".pdf,.docx,.xlsx,.xls"
              onChange={(e) => setFile(e.target.files?.[0] || null)}
            />
          </div>

          <div className="field" style={{ margin: 0 }}>
            <label>Document Key (optional)</label>
            <input
              className="input"
              type="text"
              value={docKey}
              onChange={(e) => setDocKey(e.target.value)}
              placeholder="e.g. leave_policy"
            />
          </div>

          <div className="field" style={{ margin: 0 }}>
            <label>Type</label>
            <select
              className="select"
              value={docType}
              onChange={(e) => setDocType(e.target.value)}
            >
              <option value="policy">policy</option>
              <option value="employee_data">employee_data</option>
            </select>
          </div>

          <div className="field" style={{ margin: 0 }}>
            <label>Allowed Roles</label>
            <input
              className="input"
              type="text"
              value={allowedRoles}
              onChange={(e) => setAllowedRoles(e.target.value)}
            />
          </div>

          <button className="btn btn-primary" type="submit" disabled={uploading}>
            {uploading ? 'Indexing...' : 'Upload & Index'}
          </button>
        </div>
      </form>

      <div className="table-card">
        <div className="table-header">
          <span style={{ fontWeight: 600, fontSize: '15px' }}>Ingested Document History</span>
          <label style={{ fontSize: '12px', color: 'var(--text-muted)', display: 'flex', alignItems: 'center', gap: '6px', cursor: 'pointer' }}>
            <input
              type="checkbox"
              checked={onlyActive}
              onChange={(e) => setOnlyActive(e.target.checked)}
            />
            Show Active Only
          </label>
        </div>

        <table>
          <thead>
            <tr>
              <th>Doc Key</th>
              <th>Filename</th>
              <th>Ver</th>
              <th>Status</th>
              <th>Uploaded By</th>
              <th>Uploaded At</th>
              <th>Replaced On</th>
            </tr>
          </thead>
          <tbody>
            {loading ? (
              <tr>
                <td colSpan={7} style={{ color: 'var(--text-muted)' }}>Loading documents...</td>
              </tr>
            ) : docs.length === 0 ? (
              <tr>
                <td colSpan={7} style={{ color: 'var(--text-muted)' }}>No documents ingested yet.</td>
              </tr>
            ) : (
              docs.map((doc) => (
                <tr key={doc.id}>
                  <td><strong>{doc.doc_key}</strong></td>
                  <td>{doc.filename}</td>
                  <td>v{doc.version}</td>
                  <td>
                    <span className={doc.is_active ? 'badge-active' : 'badge-archived'}>
                      {doc.is_active ? 'Active' : 'Archived'}
                    </span>
                  </td>
                  <td>{doc.uploaded_by_name}</td>
                  <td>{formatDate(doc.created_at)}</td>
                  <td>{formatDate(doc.replaced_at)}</td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
