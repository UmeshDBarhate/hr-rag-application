import { useEffect, useState } from 'react';
import {
  createDepartment,
  createUser,
  fetchDepartments,
  fetchUsers,
} from '../api/client';

export default function UsersPanel() {
  const [users, setUsers] = useState([]);
  const [departments, setDepartments] = useState([]);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');

  const [deptCode, setDeptCode] = useState('');
  const [deptName, setDeptName] = useState('');

  const [userForm, setUserForm] = useState({
    employee_id: '',
    full_name: '',
    username: '',
    email: '',
    password: '',
    role: 'employee',
    department_code: 'ENG',
  });

  const loadData = async () => {
    setError('');
    try {
      const [uData, dData] = await Promise.all([fetchUsers(), fetchDepartments()]);
      setUsers(uData);
      setDepartments(dData);
      if (dData.length > 0 && !dData.some((d) => d.code === userForm.department_code)) {
        setUserForm((prev) => ({ ...prev, department_code: dData[0].code }));
      }
    } catch (err) {
      setError(err.message || 'Failed to load directory');
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const handleCreateDept = async (e) => {
    e.preventDefault();
    setError('');
    setSuccess('');
    try {
      await createDepartment({ code: deptCode, name: deptName });
      setSuccess(`Department "${deptCode.toUpperCase()}" created.`);
      setDeptCode('');
      setDeptName('');
      await loadData();
    } catch (err) {
      setError(err.message || 'Failed to create department');
    }
  };

  const handleCreateUser = async (e) => {
    e.preventDefault();
    setError('');
    setSuccess('');
    try {
      await createUser(userForm);
      setSuccess(`User "${userForm.username}" created.`);
      setUserForm((prev) => ({
        ...prev,
        employee_id: '',
        full_name: '',
        username: '',
        email: '',
        password: '',
      }));
      await loadData();
    } catch (err) {
      setError(err.message || 'Failed to create user');
    }
  };

  return (
    <div className="panel-wrap">
      {error && <div className="alert alert-error">{error}</div>}
      {success && <div className="alert alert-success">{success}</div>}

      <form className="card" onSubmit={handleCreateDept}>
        <div className="card-title">Add Department</div>
        <div className="form-grid">
          <div className="field" style={{ margin: 0 }}>
            <label>Code</label>
            <input
              className="input"
              value={deptCode}
              onChange={(e) => setDeptCode(e.target.value)}
              placeholder="e.g. FIN"
              required
            />
          </div>
          <div className="field" style={{ margin: 0 }}>
            <label>Department Name</label>
            <input
              className="input"
              value={deptName}
              onChange={(e) => setDeptName(e.target.value)}
              placeholder="e.g. Finance"
              required
            />
          </div>
          <button className="btn btn-primary" type="submit">Add Department</button>
        </div>
      </form>

      <form className="card" onSubmit={handleCreateUser}>
        <div className="card-title">Add Employee / Manager</div>
        <div className="form-grid">
          <div className="field" style={{ margin: 0 }}>
            <label>Employee ID</label>
            <input
              className="input"
              value={userForm.employee_id}
              onChange={(e) => setUserForm({ ...userForm, employee_id: e.target.value })}
              placeholder="EMP103"
              required
            />
          </div>
          <div className="field" style={{ margin: 0 }}>
            <label>Full Name</label>
            <input
              className="input"
              value={userForm.full_name}
              onChange={(e) => setUserForm({ ...userForm, full_name: e.target.value })}
              placeholder="Amit Joshi"
              required
            />
          </div>
          <div className="field" style={{ margin: 0 }}>
            <label>Username</label>
            <input
              className="input"
              value={userForm.username}
              onChange={(e) => setUserForm({ ...userForm, username: e.target.value })}
              placeholder="emp_amit"
              required
            />
          </div>
          <div className="field" style={{ margin: 0 }}>
            <label>Email</label>
            <input
              className="input"
              type="email"
              value={userForm.email}
              onChange={(e) => setUserForm({ ...userForm, email: e.target.value })}
              placeholder="amit@company.local"
              required
            />
          </div>
          <div className="field" style={{ margin: 0 }}>
            <label>Password</label>
            <input
              className="input"
              type="password"
              value={userForm.password}
              onChange={(e) => setUserForm({ ...userForm, password: e.target.value })}
              placeholder="Min 6 chars"
              required
            />
          </div>
          <div className="field" style={{ margin: 0 }}>
            <label>Role</label>
            <select
              className="select"
              value={userForm.role}
              onChange={(e) => setUserForm({ ...userForm, role: e.target.value })}
            >
              <option value="employee">employee</option>
              <option value="manager">manager</option>
              <option value="hr">hr</option>
            </select>
          </div>
          <div className="field" style={{ margin: 0 }}>
            <label>Department</label>
            <select
              className="select"
              value={userForm.department_code}
              onChange={(e) => setUserForm({ ...userForm, department_code: e.target.value })}
            >
              {departments.map((d) => (
                <option key={d.id} value={d.code}>
                  {d.code} ({d.name})
                </option>
              ))}
            </select>
          </div>
          <button className="btn btn-primary" type="submit">Create User</button>
        </div>
      </form>

      <div className="table-card">
        <div className="table-header">
          <span style={{ fontWeight: 600, fontSize: '15px' }}>Employee Directory</span>
        </div>
        <table>
          <thead>
            <tr>
              <th>Emp ID</th>
              <th>Name</th>
              <th>Username</th>
              <th>Role</th>
              <th>Department</th>
            </tr>
          </thead>
          <tbody>
            {users.map((u) => (
              <tr key={u.id}>
                <td>{u.employee_id}</td>
                <td>{u.full_name}</td>
                <td>{u.username}</td>
                <td><span className="role-pill">{u.role}</span></td>
                <td>{u.department_code}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
