import { useEffect, useRef, useState } from 'react';
import { MapPin, Navigation } from 'lucide-react';

const MAPS_KEY = import.meta.env.VITE_GOOGLE_MAPS_API_KEY || '';

const DeliveryMap = ({ pickup, destination, actualGps, estimatedRoute }) => {
  const mapRef = useRef(null);
  const [mapError, setMapError] = useState('');

  useEffect(() => {
    if (!MAPS_KEY || !mapRef.current || !pickup?.latitude || !destination?.latitude) return;

    const initMap = () => {
      if (!window.google?.maps) return;
      const center = actualGps?.available
        ? { lat: actualGps.latitude, lng: actualGps.longitude }
        : { lat: pickup.latitude, lng: pickup.longitude };

      const map = new window.google.maps.Map(mapRef.current, { zoom: 8, center });
      const bounds = new window.google.maps.LatLngBounds();

      const addMarker = (pos, title, label) => {
        const m = new window.google.maps.Marker({ position: pos, map, title, label });
        const iw = new window.google.maps.InfoWindow({ content: `<strong>${title}</strong>` });
        m.addListener('click', () => iw.open(map, m));
        bounds.extend(pos);
      };

      addMarker({ lat: pickup.latitude, lng: pickup.longitude }, `Farmer Pickup: ${pickup.address || ''}`, 'F');
      addMarker({ lat: destination.latitude, lng: destination.longitude }, `Buyer Destination: ${destination.address || ''}`, 'B');
      if (actualGps?.available) {
        addMarker({ lat: actualGps.latitude, lng: actualGps.longitude }, `Transporter GPS (${actualGps.updatedAt})`, 'T');
      }
      map.fitBounds(bounds);
    };

    if (window.google?.maps) {
      initMap();
      return;
    }

    const existing = document.getElementById('gmaps-sdk');
    if (existing) {
      existing.addEventListener('load', initMap);
      return;
    }

    const script = document.createElement('script');
    script.id = 'gmaps-sdk';
    script.src = `https://maps.googleapis.com/maps/api/js?key=${MAPS_KEY}&libraries=places`;
    script.async = true;
    script.onload = initMap;
    script.onerror = () => setMapError('Failed to load Google Maps JavaScript API.');
    document.head.appendChild(script);
  }, [pickup, destination, actualGps]);

  return (
    <div style={{ border: '1px solid #e5e7eb', borderRadius: '0.75rem', padding: '1rem', background: '#fff' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.75rem', flexWrap: 'wrap', gap: '0.5rem' }}>
        <strong style={{ display: 'inline-flex', alignItems: 'center', gap: '0.4rem' }}>
          <Navigation size={16} /> Delivery Route & Tracking
        </strong>
        {estimatedRoute && (
          <span style={{ fontSize: '0.85rem', color: '#4b5563' }}>
            {estimatedRoute.distanceKm} km · {estimatedRoute.durationText} ({estimatedRoute.mode === 'google_routes_api' ? 'Google Routes' : 'Estimated Fallback'})
          </span>
        )}
      </div>

      {MAPS_KEY && !mapError ? (
        <div ref={mapRef} style={{ width: '100%', height: '260px', borderRadius: '0.5rem', background: '#f3f4f6' }} />
      ) : (
        <div style={{ padding: '1rem', borderRadius: '0.5rem', background: '#f9fafb', fontSize: '0.85rem', color: '#374151' }}>
          <p style={{ margin: '0 0 0.5rem 0', display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
            <MapPin size={14} /> {mapError || 'Interactive Google Map requires VITE_GOOGLE_MAPS_API_KEY in frontend .env.'}
          </p>
          {pickup?.latitude != null && (
            <p style={{ margin: '0.2rem 0' }}><strong>Pickup:</strong> {pickup.address} ({pickup.latitude}, {pickup.longitude})</p>
          )}
          {destination?.latitude != null && (
            <p style={{ margin: '0.2rem 0' }}><strong>Destination:</strong> {destination.address} ({destination.latitude}, {destination.longitude})</p>
          )}
          <p style={{ margin: '0.2rem 0' }}>
            <strong>Actual Transporter GPS:</strong>{' '}
            {actualGps?.available
              ? `${actualGps.latitude}, ${actualGps.longitude} (Updated: ${new Date(actualGps.updatedAt).toLocaleString()})`
              : 'No live GPS signal received yet'}
          </p>
        </div>
      )}
    </div>
  );
};

export default DeliveryMap;
