const API_BASE = "http://127.0.0.1:8000";

function buildTripsUrl(filters) {
  const params = [];
  if (filters.origin) {
    params.push("origin=" + encodeURIComponent(filters.origin));
  }
  if (filters.destination) {
    params.push("destination=" + encodeURIComponent(filters.destination));
  }
  if (filters.maxFare) {
    params.push("max_fare=" + encodeURIComponent(filters.maxFare));
  }
  return params.length > 0
    ? API_BASE + "/trips?" + params.join("&")
    : API_BASE + "/trips";
}

function fetchTrips(filters) {
  const url = buildTripsUrl(filters);
  return fetch(url).then((res) =>
    res.json().then((data) => ({ ok: res.ok, status: res.status, data }))
  );
}

function loginUser(email, password) {
  return fetch(API_BASE + "/auth/login", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ email, password }),
  }).then((res) =>
    res.json().then((data) => ({ ok: res.ok, status: res.status, data }))
  );
}

function holdBooking(tripId, token) {
  return fetch(API_BASE + "/bookings", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: "Bearer " + token,
    },
    body: JSON.stringify({ trip_id: tripId, seats: 1 }),
  }).then((res) =>
    res.json().then((data) => ({ ok: res.ok, status: res.status, data }))
  );
}

function fetchMyBookings(token) {
  return fetch(API_BASE + "/bookings?limit=20", {
    headers: {
      Authorization: "Bearer " + token,
    },
  }).then((res) =>
    res.json().then((data) => ({ ok: res.ok, status: res.status, data }))
  );
}

function payBookingRequest(bookingId, token) {
  return fetch(API_BASE + "/bookings/" + encodeURIComponent(bookingId) + "/pay", {
    method: "POST",
    headers: {
      Authorization: "Bearer " + token,
    },
  }).then((res) =>
    res.json().then((data) => ({ ok: res.ok, status: res.status, data }))
  );
}

function cancelBookingRequest(bookingId, token) {
  return fetch(API_BASE + "/bookings/" + encodeURIComponent(bookingId) + "/cancel", {
    method: "POST",
    headers: {
      Authorization: "Bearer " + token,
    },
  }).then((res) =>
    res.json().then((data) => ({ ok: res.ok, status: res.status, data }))
  );
}

function runAiSearch(queryText) {
  return fetch(API_BASE + "/ai/search", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ query: queryText }),
  }).then((res) =>
    res.json().then((data) => ({ ok: res.ok, status: res.status, data }))
  );
}

function searchAdvisories(queryText) {
  return fetch(
    API_BASE + "/advisories/search?q=" + encodeURIComponent(queryText) + "&top_k=3"
  ).then((res) =>
    res.json().then((data) => ({ ok: res.ok, status: res.status, data }))
  );
}
