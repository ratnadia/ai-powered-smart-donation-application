import { useEffect, useRef, useState } from 'react';
import { MapContainer, Marker, TileLayer, useMap, useMapEvents } from 'react-leaflet';
import L from 'leaflet';
import { formatPhotonFeature, reverseGeocode, searchLocations } from '../services/locationService.js';
import 'leaflet/dist/leaflet.css';
import './MapLocationPicker.css';

const INITIAL_MAP_CENTER = [0, 0];
const selectedPin = L.divIcon({
  className: 'pickup-map-pin-icon',
  html: '<span class="pickup-map-pin"><span></span></span>',
  iconSize: [34, 42],
  iconAnchor: [17, 40],
});

function validCoordinates(location) {
  if (location?.latitude === undefined || location?.latitude === null || location.latitude === ''
    || location?.longitude === undefined || location?.longitude === null || location.longitude === '') {
    return false;
  }
  const latitude = Number(location?.latitude);
  const longitude = Number(location?.longitude);
  return Number.isFinite(latitude) && latitude >= -90 && latitude <= 90
    && Number.isFinite(longitude) && longitude >= -180 && longitude <= 180;
}

function MapEvents({ onMapSelect }) {
  useMapEvents({
    click(event) {
      onMapSelect(event.latlng.lat, event.latlng.lng);
    },
  });
  return null;
}

function MapViewport({ location }) {
  const map = useMap();
  useEffect(() => {
    if (location && validCoordinates(location)) {
      map.flyTo([Number(location.latitude), Number(location.longitude)], Math.max(map.getZoom(), 15), {
        duration: 0.45,
      });
    }
  }, [location?.latitude, location?.longitude, map]);
  return null;
}

function MapSizeInvalidator() {
  const map = useMap();
  useEffect(() => {
    const frame = window.requestAnimationFrame(() => map.invalidateSize());
    const timer = window.setTimeout(() => map.invalidateSize(), 120);
    return () => {
      window.cancelAnimationFrame(frame);
      window.clearTimeout(timer);
    };
  }, [map]);
  return null;
}

function initialSelection(location) {
  if (!validCoordinates(location)) return null;
  return {
    latitude: Number(location.latitude),
    longitude: Number(location.longitude),
    full_address: location.full_address || '',
    street_address: location.street_address || '',
    street: location.street || '',
    house_number: location.house_number || '',
    building: location.building || '',
    area: location.area || '',
    landmark: location.landmark || '',
    city: location.city || '',
    state: location.state || '',
    postal_code: location.postal_code || location.pin_code || '',
    district: location.district || '',
    country: location.country || '',
  };
}

function coordinateText(value) {
  return Number(value).toFixed(6);
}

export default function MapLocationPicker({ initialLocation, onClose, onConfirm }) {
  const [selectedLocation, setSelectedLocation] = useState(() => initialSelection(initialLocation));
  const [search, setSearch] = useState(() => (
    initialLocation?.full_address && !validCoordinates(initialLocation)
      ? initialLocation.full_address
      : ''
  ));
  const [suggestions, setSuggestions] = useState([]);
  const [searching, setSearching] = useState(false);
  const [locating, setLocating] = useState(false);
  const [resolving, setResolving] = useState(false);
  const [error, setError] = useState('');
  const [confirming, setConfirming] = useState(false);
  const searchController = useRef(null);
  const reverseController = useRef(null);
  const reverseRequestId = useRef(0);
  const mounted = useRef(false);

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
      reverseRequestId.current += 1;
      searchController.current?.abort();
      reverseController.current?.abort();
    };
  }, []);

  useEffect(() => {
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    const handleKeyDown = (event) => {
      if (event.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => {
      document.body.style.overflow = previousOverflow;
      window.removeEventListener('keydown', handleKeyDown);
    };
  }, [onClose]);

  useEffect(() => {
    const controller = new AbortController();
    searchController.current?.abort();
    searchController.current = controller;
    const query = search.trim();
    setSuggestions([]);
    if (query.length < 3) {
      setSearching(false);
      return () => controller.abort();
    }
    setSearching(true);
    const timer = window.setTimeout(() => {
      searchLocations(query, { signal: controller.signal })
        .then((results) => {
          if (!controller.signal.aborted) setSuggestions(results);
        })
        .catch((requestError) => {
          if (requestError.name !== 'AbortError') setError(requestError.message);
        })
        .finally(() => {
          if (!controller.signal.aborted) setSearching(false);
        });
    }, 350);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [search]);

  async function resolveCoordinates(latitude, longitude) {
    reverseController.current?.abort();
    const controller = new AbortController();
    reverseController.current = controller;
    const requestId = ++reverseRequestId.current;
    setSearch('');
    setSuggestions([]);
    setSelectedLocation({
      latitude: Number(latitude),
      longitude: Number(longitude),
      full_address: '',
      street_address: '',
      street: '',
      house_number: '',
      building: '',
      area: '',
      landmark: '',
      city: '',
      state: '',
      postal_code: '',
      district: '',
      country: '',
    });
    setError('');
    setResolving(true);
    try {
      const location = await reverseGeocode(latitude, longitude, { signal: controller.signal });
      if (requestId === reverseRequestId.current) setSelectedLocation(location);
    } catch (requestError) {
      if (requestError.name !== 'AbortError' && requestId === reverseRequestId.current) {
        setError(requestError.message);
      }
    } finally {
      if (requestId === reverseRequestId.current) setResolving(false);
    }
  }

  function chooseSuggestion(suggestion) {
    reverseController.current?.abort();
    reverseRequestId.current += 1;
    setSelectedLocation(suggestion);
    setSearch('');
    setSuggestions([]);
    setError('');
    setResolving(false);
  }

  function useCurrentLocation() {
    if (!navigator.geolocation) {
      setError('Location access is not available in this browser.');
      return;
    }
    setError('');
    setLocating(true);
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => {
        if (!mounted.current) return;
        setLocating(false);
        resolveCoordinates(coords.latitude, coords.longitude);
      },
      (locationError) => {
        if (!mounted.current) return;
        setLocating(false);
        if (locationError.code === locationError.PERMISSION_DENIED) {
          setError('Location permission was denied. Allow location access in your browser or select a point on the map.');
        } else if (locationError.code === locationError.TIMEOUT) {
          setError('Your current location could not be determined in time. Please try again or select a point on the map.');
        } else {
          setError('Your current location is unavailable. Please try again or select a point on the map.');
        }
      },
      { enableHighAccuracy: true, timeout: 12000, maximumAge: 60000 },
    );
  }

  async function confirmLocation() {
    if (!selectedLocation || !validCoordinates(selectedLocation) || resolving || confirming) return;
    setConfirming(true);
    setError('');
    try {
      await onConfirm({
        ...selectedLocation,
        latitude: coordinateText(selectedLocation.latitude),
        longitude: coordinateText(selectedLocation.longitude),
      });
      if (mounted.current) onClose();
    } catch (confirmError) {
      if (mounted.current) {
        setError(confirmError.message || 'The selected location could not be applied. Please try again.');
      }
    } finally {
      if (mounted.current) setConfirming(false);
    }
  }

  const mapCenter = selectedLocation
    ? [Number(selectedLocation.latitude), Number(selectedLocation.longitude)]
    : INITIAL_MAP_CENTER;

  return <div className="pickup-map-overlay" role="presentation" onMouseDown={(event) => {
    if (event.target === event.currentTarget) onClose();
  }}>
    <section className="pickup-map-modal" role="dialog" aria-modal="true" aria-labelledby="pickup-map-title">
      <header className="pickup-map-header">
        <span className="pickup-map-header-icon" aria-hidden="true">⌖</span>
        <div>
          <h2 id="pickup-map-title">Choose Pickup Location on Map</h2>
          <p>Search for an area or drag the marker to pinpoint the exact pickup location.</p>
        </div>
        <button className="pickup-map-close" type="button" onClick={onClose} aria-label="Close location picker">×</button>
      </header>

      <div className="pickup-map-canvas">
        <div className="pickup-map-search">
          <label className="pickup-map-search-field">
            <span aria-hidden="true">⌕</span>
            <input
              type="search"
              value={search}
              onChange={(event) => {
                setSearch(event.target.value);
                setError('');
              }}
              onFocus={() => setError('')}
              placeholder="Search area, landmark, street, or city..."
              aria-label="Search for a pickup location"
              aria-controls="pickup-map-suggestions"
              aria-expanded={suggestions.length > 0}
            />
            {searching && <span className="pickup-map-search-loading" role="status">Searching…</span>}
          </label>
          <button type="button" className="pickup-map-current" onClick={useCurrentLocation} disabled={locating}>
            {locating ? 'Finding location…' : 'Use Current Location'}
          </button>
          {suggestions.length > 0 && <ul id="pickup-map-suggestions" className="pickup-map-suggestions" role="listbox">
            {suggestions.map((suggestion, index) => <li key={`${suggestion.latitude}-${suggestion.longitude}-${index}`}>
              <button type="button" role="option" onClick={() => chooseSuggestion(suggestion)}>
                <strong>{suggestion.full_address || 'Unnamed location'}</strong>
                <small>{[suggestion.city, suggestion.state, suggestion.postal_code, suggestion.country].filter(Boolean).join(', ')}</small>
              </button>
            </li>)}
          </ul>}
          {!searching && search.trim().length >= 3 && !suggestions.length && !error && <p className="pickup-map-no-results">No matching locations found.</p>}
        </div>

        <MapContainer center={mapCenter} zoom={selectedLocation ? 15 : 2} scrollWheelZoom className="pickup-map">
          <TileLayer
            attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
            url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
          />
          <MapSizeInvalidator />
          <MapEvents onMapSelect={resolveCoordinates} />
          <MapViewport location={selectedLocation} />
          {selectedLocation && <Marker
            position={[Number(selectedLocation.latitude), Number(selectedLocation.longitude)]}
            icon={selectedPin}
            draggable
            eventHandlers={{
              dragend(event) {
                const point = event.target.getLatLng();
                resolveCoordinates(point.lat, point.lng);
              },
            }}
            title="Selected pickup location; drag to adjust"
            alt="Selected pickup location"
          />}
        </MapContainer>
      </div>

      <section className="pickup-map-selected" aria-live="polite">
        <div className="pickup-map-selected-heading">
          <span className="pickup-map-pin-dot" aria-hidden="true"></span>
          <h3>SELECTED LOCATION</h3>
          {resolving && <span role="status">Resolving address…</span>}
        </div>
        {selectedLocation ? <>
          <p className="pickup-map-address">
            {selectedLocation.full_address || (resolving ? 'Resolving selected point…' : 'Address details unavailable')}
          </p>
          <div className="pickup-map-address-details">
            <span><b>City</b>{selectedLocation.city || 'Not available'}</span>
            <span><b>State</b>{selectedLocation.state || 'Not available'}</span>
            <span><b>PIN / postal code</b>{selectedLocation.postal_code || 'Not available'}</span>
            <span><b>Latitude</b>{coordinateText(selectedLocation.latitude)}</span>
            <span><b>Longitude</b>{coordinateText(selectedLocation.longitude)}</span>
          </div>
          {!selectedLocation.full_address && !resolving && <p className="pickup-map-address-warning">
            Coordinates are available, but the address could not be resolved. Review the pickup address fields after returning.
          </p>}
        </> : <p className="pickup-map-empty-selection">Search for a place or click the map to select a pickup point.</p>}
      </section>

      {error && <p className="pickup-map-error" role="alert">{error}</p>}

      <footer className="pickup-map-footer">
        <button type="button" className="button-subtle" onClick={onClose} disabled={confirming}>Cancel</button>
        <button type="button" onClick={confirmLocation} disabled={!selectedLocation || !validCoordinates(selectedLocation) || resolving || confirming}>
          {confirming ? 'Applying location…' : 'Confirm Location'}
        </button>
      </footer>
    </section>
  </div>;
}
