import { useState, useEffect } from 'react';
import AdminLayout from '../../layouts/AdminLayout';
import Badge from '../../components/common/Badge';
import api from '../../services/api';
import { Search, Users, RefreshCw } from 'lucide-react';
import styles from './UserManagement.module.css';

const roleColor = { farmer: 'primary', buyer: 'default', admin: 'danger', inspector: 'available' };

const UserManagement = () => {
  const [users, setUsers]         = useState([]);
  const [loading, setLoading]     = useState(true);
  const [search, setSearch]       = useState('');
  const [roleFilter, setRoleFilter] = useState('All');

  const fetchUsers = () => {
    setLoading(true);
    api.get('/api/admin/users')
      .then((res) => setUsers(res.data))
      .catch(() => setUsers([]))
      .finally(() => setLoading(false));
  };

  useEffect(() => { fetchUsers(); }, []);

  const toggleStatus = async (user) => {
    const newStatus = user.status === 'active' ? 'inactive' : 'active';
    try {
      await api.put(`/api/admin/users/${user.id}/status`, { status: newStatus });
      fetchUsers();
    } catch {
      alert('Failed to update user status');
    }
  };

  const filtered = users.filter((u) => {
    const matchSearch =
      u.name.toLowerCase().includes(search.toLowerCase()) ||
      u.email.toLowerCase().includes(search.toLowerCase());
    const matchRole = roleFilter === 'All' || u.role === roleFilter.toLowerCase();
    return matchSearch && matchRole;
  });

  return (
    <AdminLayout>
      <div className={styles.page}>
        <div className={styles.pageHead}>
          <div>
            <h1 className={styles.title}>User Management</h1>
            <p className={styles.subtitle}>{users.length} registered users (live)</p>
          </div>
          <button onClick={fetchUsers} style={{ display:'flex', alignItems:'center', gap:6, padding:'8px 16px', borderRadius:8, border:'1px solid #ddd', background:'#fff', cursor:'pointer' }}>
            <RefreshCw size={14} /> Refresh
          </button>
        </div>

        <div className={styles.filters}>
          <div className={styles.searchWrap}>
            <Search size={16} className={styles.searchIcon} />
            <input
              className={styles.searchInput}
              placeholder="Search users..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>
          <div className={styles.tabs}>
            {['All', 'Farmer', 'Buyer', 'Inspector', 'Admin'].map((r) => (
              <button
                key={r}
                className={`${styles.tab} ${roleFilter === r ? styles.activeTab : ''}`}
                onClick={() => setRoleFilter(r)}
              >{r}</button>
            ))}
          </div>
        </div>

        <div className={styles.table}>
          <div className={styles.tableHead}>
            <span>Name</span><span>Email</span><span>Role</span>
            <span>Status</span><span>Location</span><span>Joined</span><span>Action</span>
          </div>
          {loading ? (
            [1,2,3].map((i) => <div key={i} className={styles.skeleton || ''} style={{ height:44, background:'#f0f0f0', margin:'4px 0', borderRadius:6 }} />)
          ) : filtered.length === 0 ? (
            <div className={styles.empty}><Users size={32} /><p>No users found</p></div>
          ) : (
            filtered.map((u) => (
              <div key={u.id} className={styles.tableRow}>
                <div className={styles.userCell}>
                  <div className={styles.avatar}>{u.name[0].toUpperCase()}</div>
                  <span className={styles.userName}>{u.name}</span>
                </div>
                <span className={styles.email}>{u.email}</span>
                <Badge variant={roleColor[u.role] || 'default'}>{u.role}</Badge>
                <Badge variant={u.status === 'active' ? 'available' : 'default'}>{u.status}</Badge>
                <span>{u.location || '—'}</span>
                <span className={styles.date}>
                  {u.createdAt ? new Date(u.createdAt).toLocaleDateString('en-IN') : '—'}
                </span>
                <button
                  onClick={() => toggleStatus(u)}
                  style={{
                    padding:'4px 10px', borderRadius:6, border:'none', cursor:'pointer',
                    background: u.status === 'active' ? '#fee2e2' : '#dcfce7',
                    color: u.status === 'active' ? '#dc2626' : '#16a34a',
                    fontSize:12, fontWeight:600
                  }}
                >
                  {u.status === 'active' ? 'Deactivate' : 'Activate'}
                </button>
              </div>
            ))
          )}
        </div>
      </div>
    </AdminLayout>
  );
};

export default UserManagement;

