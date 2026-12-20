const PHOTON_BASE_URL = import.meta.env.VITE_PHOTON_API_URL || 'https://photon.komoot.io/';

function photonUrl(path, params) {
  const baseUrl = PHOTON_BASE_URL.endsWith('/') ? PHOTON_BASE_URL : `${PHOTON_BASE_URL}/`;
  const url = new URL(path, baseUrl);
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== '') {
      url.searchParams.set(key, String(value));
    }
  });
  return url;
}

function uniqueParts(parts) {
  const seen = new Set();
  return parts.filter((part) => {
    const normalized = part?.trim();
    if (!normalized) return false;
    const key = normalized.toLocaleLowerCase();
    if (seen.has(key)) return false;
    seen.add(key);
    return true;
  }).map((part) => part.trim());
}

export function formatPhotonFeature(feature) {
  const properties = feature?.properties || {};
  const coordinates = feature?.geometry?.coordinates;
  const rawLongitude = coordinates ? coordinates[0] : (feature?.longitude ?? properties?.longitude ?? properties?.lon ?? properties?.lng);
  const rawLatitude = coordinates ? coordinates[1] : (feature?.latitude ?? properties?.latitude ?? properties?.lat);
  const street = properties.street || properties.road || properties.footway || properties.pedestrian || '';
  const houseNumber = properties.housenumber || properties.house_number || properties.houseNumber || properties.street_number || properties.streetNumber || '';
  const name = properties.name || properties.building || '';
  const area = properties.suburb || properties.neighbourhood || properties.locality || properties.area || properties.subdistrict || '';
  const city = properties.city
    || properties.town
    || properties.village
    || properties.municipality
    || properties.county
    || '';
  const district = properties.district || properties.county || properties.administrative_area_level_2 || properties.state_district || properties.city_district || '';
  const state = properties.state || properties.province || properties.administrative_area_level_1 || '';
  const rawPostal = properties.postcode || properties.postal_code || properties.postalCode || properties.pin_code || '';
  const postalCode = String(rawPostal || '').trim().replace(/\s+/g, '');
  const country = properties.country || 'India';

  const streetAddress = uniqueParts([
    houseNumber,
    street || (![city, state, country].includes(name) ? name : ''),
  ]).join(' ') || area || name || '';

  const building = properties.building || (name && name !== street && name !== city && name !== area ? name : '');
  const landmark = properties.landmark || (name && ![street, streetAddress, area, city, building].some((part) => (
    part && part.trim().toLocaleLowerCase() === name.trim().toLocaleLowerCase()
  )) ? name : '');

  const parts = uniqueParts([
    streetAddress,
    area,
    city,
    district,
    state,
    postalCode,
    country,
  ]);

  return {
    latitude: Number(rawLatitude),
    longitude: Number(rawLongitude),
    full_address: uniqueParts([name, ...parts]).join(', '),
    street_address: streetAddress,
    street,
    house_number: houseNumber,
    building,
    area,
    landmark,
    city,
    state,
    postal_code: postalCode,
    pin_code: postalCode,
    district,
    country,
  };
}

async function getPhotonFeatures(url, signal) {
  let response;
  try {
    response = await fetch(url, { signal, headers: { Accept: 'application/json' } });
  } catch (error) {
    if (error.name === 'AbortError') throw error;
    throw new Error('Unable to reach the location search service. Check your connection and try again.');
  }
  if (!response.ok) {
    throw new Error('The location search service is temporarily unavailable. Please try again.');
  }
  const payload = await response.json();
  if (!Array.isArray(payload.features)) {
    throw new Error('The location search service returned an unexpected response.');
  }
  return payload.features.map(formatPhotonFeature).filter((feature) => (
    Number.isFinite(feature.latitude) && Number.isFinite(feature.longitude)
  ));
}

export function searchLocations(query, { signal } = {}) {
  return getPhotonFeatures(photonUrl('api/', { q: query, limit: 6, lang: 'en' }), signal);
}

export async function reverseGeocode(latitude, longitude, { signal } = {}) {
  const features = await getPhotonFeatures(
    photonUrl('reverse', { lat: latitude, lon: longitude, lang: 'en', limit: 1 }),
    signal,
  );
  return features[0] ? {
    ...features[0],
    latitude: Number(latitude),
    longitude: Number(longitude),
  } : {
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
    pin_code: '',
    district: '',
    country: 'India',
  };
}
