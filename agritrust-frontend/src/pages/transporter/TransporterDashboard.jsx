import { useEffect, useState } from 'react';
import PublicLayout from '../../layouts/PublicLayout';
import Button from '../../components/common/Button';
import { StatusBadge } from '../../components/common/Badge';
import DeliveryMap from '../../components/maps/DeliveryMap';
import { deliveryService } from '../../services/deliveryService';
import toast from 'react-hot-toast';
import { Truck, Navigation, MapPin } from 'lucide-react';

const STATUS_OPTIONS = [
  'Awaiting Pickup',
  'Picked Up',
  'In Transit',
  'Reached Destination',
  'Delivered',
  'Delivery Failed',
];

const TransporterDashboard = () => {
  const [deliveries, setDeliveries] = useState([]);
  const [selected, setSelected] = useState(null);
  const [tracking, setTracking] = useState(null);
  const [gpsActive, setGpsActive] = useState(false);

  const load = () => {
    deliveryService.listDeliveries()
      .then((rows) => {
        setDeliveries(rows);
        if (rows.length > 0 && !selected) setSelected(rows[0]);
      })
      .catch(() => setDeliveries([]));
  };

  useEffect(() => { load(); }, []);

  useEffect(() => {
    if (!selected) return;
    deliveryService.getTracking(selected.orderId).then(setTracking).catch(() => setTracking(null));
  }, [selected]);

  const handleStatusChange = async (orderId, status) => {
    try {
      const updated = await deliveryService.updateStatus(orderId, status);
      toast.success(`Updated to ${status}`);
      setSelected(updated);
      load();
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Status update failed');
    }
  };

  const handleShareGps = (orderId) => {
    if (!navigator.geolocation) {
      toast.error('Browser geolocation is unavailable; use manual status updates.');
      return;
    }
    navigator.geolocation.getCurrentPosition(
      async (pos) => {
        try {
          await deliveryService.pushGpsLocation(orderId, {
            latitude: pos.coords.latitude,
            longitude: pos.coords.longitude,
            accuracyMeters: pos.coords.accuracy,
            permissionGranted: true,
          });
          setGpsActive(true);
          toast.success('GPS location updated');
          const tr = await deliveryService.getTracking(orderId);
          setTracking(tr);
        } catch (err) {
          toast.error(err.response?.data?.detail || 'GPS update failed');
        }
      },
      () => toast.error('Location permission denied; manual status updates remain available.'),
      { enableHighAccuracy: true }
    );
  };

  return (
    <PublicLayout>
      <div style={{ maxWidth: '1100px', margin: '2rem auto', padding: '0 1rem' }}>
        <h1 style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', marginBottom: '0.25rem' }}>
          <Truck size={24} /> Transporter Dashboard
        </h1>
        <p style={{ color: '#6b7280', marginBottom: '1.5rem' }}>Assigned deliveries, route visualization & GPS sharing</p>

        {deliveries.length === 0 ? (
          <div style={{ padding: '2rem', border: '1px solid #e5e7eb', borderRadius: '0.75rem', background: '#fff' }}>
            No assigned deliveries yet.
          </div>
        ) : (
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1.5fr', gap: '1.25rem' }}>
            <div style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem' }}>
              {deliveries.map((d) => (
                <div
                  key={d.orderId}
                  onClick={() => setSelected(d)}
                  style={{
                    padding: '1rem', borderRadius: '0.75rem', cursor: 'pointer', background: '#fff',
                    border: selected?.orderId === d.orderId ? '2px solid #16a34a' : '1px solid #e5e7eb',
                  }}
                >
                  <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '0.35rem' }}>
                    <strong>{d.orderId}</strong>
                    <StatusBadge status={d.deliveryStatus} />
                  </div>
                  <p style={{ margin: '0.2rem 0', fontSize: '0.85rem', color: '#4b5563' }}>
                    <MapPin size={12} /> {d.pickupAddress} → {d.dropAddress}
                  </p>
                  {d.routeDistanceKm != null && (
                    <p style={{ margin: 0, fontSize: '0.8rem', color: '#6b7280' }}>
                      {d.routeDistanceKm} km · {d.estimatedDurationText}
                    </p>
                  )}
                </div>
              ))}
            </div>

            {selected && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
                <DeliveryMap
                  pickup={tracking?.pickup}
                  destination={tracking?.destination}
                  actualGps={tracking?.actualGps}
                  estimatedRoute={tracking?.estimatedRoute}
                />
                <div style={{ padding: '1rem', border: '1px solid #e5e7eb', borderRadius: '0.75rem', background: '#fff' }}>
                  <div style={{ display: 'flex', gap: '0.75rem', flexWrap: 'wrap', alignItems: 'center' }}>
                    <Button onClick={() => handleShareGps(selected.orderId)} icon={<Navigation size={14} />}>
                      {gpsActive ? 'Refresh GPS Location' : 'Share Live GPS (Permission)'}
                    </Button>
                    <select
                      value={selected.deliveryStatus}
                      onChange={(e) => handleStatusChange(selected.orderId, e.target.value)}
                      style={{ padding: '0.5rem', borderRadius: '0.5rem', border: '1px solid #d1d5db' }}
                    >
                      {STATUS_OPTIONS.map((s) => <option key={s} value={s}>{s}</option>)}
                    </select>
                  </div>
                </div>
              </div>
            )}
          </div>
        )}
      </div>
    </PublicLayout>
  );
};

export default TransporterDashboard;
