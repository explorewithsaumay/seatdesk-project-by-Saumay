const TOKEN_KEY = "seatdesk_token";

const loginForm = document.getElementById("login-form");
const emailInput = document.getElementById("email");
const passwordInput = document.getElementById("password");
const logoutBtn = document.getElementById("logout-btn");
const searchForm = document.getElementById("search-form");
const originInput = document.getElementById("origin");
const destinationInput = document.getElementById("destination");
const maxFareInput = document.getElementById("max-fare");
const messageEl = document.getElementById("message");
const tripListEl = document.getElementById("trip-list");

const aiSearchForm = document.getElementById("ai-search-form");
const aiQueryInput = document.getElementById("ai-query");
const aiMessageEl = document.getElementById("ai-message");
const aiResultsEl = document.getElementById("ai-results");

const advisoryForm = document.getElementById("advisory-form");
const advisoryQueryInput = document.getElementById("advisory-query");
const advisoryMessageEl = document.getElementById("advisory-message");
const advisoryResultsEl = document.getElementById("advisory-results");

const refreshBookingsBtn = document.getElementById("refresh-bookings-btn");
const bookingsMessageEl = document.getElementById("bookings-message");
const myBookingsListEl = document.getElementById("my-bookings-list");

function setMessage(text) {
  messageEl.textContent = text;
}

function clearElement(el) {
  while (el.firstChild) {
    el.removeChild(el.firstChild);
  }
}

function syncAuthUi() {
  if (localStorage.getItem(TOKEN_KEY)) {
    logoutBtn.classList.remove("hidden");
  } else {
    logoutBtn.classList.add("hidden");
  }
}

function getCurrentFilters() {
  return {
    origin: originInput.value.trim(),
    destination: destinationInput.value.trim(),
    maxFare: maxFareInput.value.trim(),
  };
}

function renderTrips(items) {
  clearElement(tripListEl);

  if (!items || items.length === 0) {
    const emptyEl = document.createElement("p");
    emptyEl.className = "empty";
    emptyEl.textContent = "No trips found";
    tripListEl.appendChild(emptyEl);
    return;
  }

  items.forEach((trip) => {
    const card = document.createElement("article");
    card.className = "trip-card";

    const title = document.createElement("h3");
    title.textContent = trip.origin + " to " + trip.destination;
    card.appendChild(title);

    const operatorEl = document.createElement("p");
    operatorEl.textContent = trip.operator + " - " + trip.bus_type;
    card.appendChild(operatorEl);

    const departureEl = document.createElement("p");
    departureEl.textContent = trip.departure_at;
    card.appendChild(departureEl);

    const fareEl = document.createElement("p");
    fareEl.textContent = "INR " + trip.fare_inr;
    card.appendChild(fareEl);

    const seatsEl = document.createElement("p");
    seatsEl.textContent = trip.seats_left + " seats left";
    card.appendChild(seatsEl);

    const bookBtn = document.createElement("button");
    bookBtn.type = "button";
    bookBtn.className = "book-btn";
    bookBtn.setAttribute("data-trip-id", String(trip.id));
    bookBtn.textContent = "Book 1 seat";
    card.appendChild(bookBtn);

    tripListEl.appendChild(card);
  });
}

function loadTrips(updateMessage) {
  const filters = getCurrentFilters();
  if (filters.maxFare !== "" && !/^[1-9]\d*$/.test(filters.maxFare)) {
    setMessage("Max fare must be a positive whole number");
    return;
  }

  fetchTrips(filters)
    .then((result) => {
      if (!result.ok) {
        if (typeof result.data.detail === "string") {
          setMessage(result.data.detail);
        }
        return;
      }
      renderTrips(result.data.items);
      if (updateMessage) {
        setMessage(result.data.total + " trips found");
      }
    })
    .catch(() => {
      setMessage("Could not reach SeatDesk");
    });
}

function loadMyBookings() {
  const token = localStorage.getItem(TOKEN_KEY);
  if (!token) {
    bookingsMessageEl.textContent = "Please sign in to view your bookings";
    clearElement(myBookingsListEl);
    return;
  }

  fetchMyBookings(token)
    .then((result) => {
      if (!result.ok) {
        bookingsMessageEl.textContent =
          typeof result.data.detail === "string"
            ? result.data.detail
            : "Could not load bookings";
        clearElement(myBookingsListEl);
        return;
      }

      const items = result.data.items || [];
      bookingsMessageEl.textContent = result.data.total + " bookings";
      clearElement(myBookingsListEl);

      if (items.length === 0) {
        const emptyEl = document.createElement("p");
        emptyEl.className = "panel-empty";
        emptyEl.textContent = "No bookings yet";
        myBookingsListEl.appendChild(emptyEl);
        return;
      }

      items.forEach((booking) => {
        const card = document.createElement("div");
        card.className = "booking-card";

        const heading = document.createElement("p");
        const strong = document.createElement("strong");
        strong.textContent = "Booking #" + booking.id + " (" + booking.status + ")";
        heading.appendChild(strong);
        card.appendChild(heading);

        const details = document.createElement("p");
        details.textContent =
          "Trip #" +
          booking.trip_id +
          " | " +
          booking.seats +
          " seat(s) | INR " +
          booking.amount_inr;
        card.appendChild(details);

        if (booking.status === "held" || booking.status === "confirmed") {
          const actions = document.createElement("div");
          actions.className = "booking-actions";

          if (booking.status === "held") {
            const payBtn = document.createElement("button");
            payBtn.type = "button";
            payBtn.className = "pay-btn";
            payBtn.setAttribute("data-booking-id", String(booking.id));
            payBtn.textContent = "Pay";
            actions.appendChild(payBtn);
          }

          const cancelBtn = document.createElement("button");
          cancelBtn.type = "button";
          cancelBtn.className = "cancel-btn";
          cancelBtn.setAttribute("data-booking-id", String(booking.id));
          cancelBtn.textContent = "Cancel";
          actions.appendChild(cancelBtn);

          card.appendChild(actions);
        }

        myBookingsListEl.appendChild(card);
      });
    })
    .catch(() => {
      bookingsMessageEl.textContent = "Could not reach SeatDesk";
    });
}

loginForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const email = emailInput.value.trim();
  const password = passwordInput.value;

  loginUser(email, password)
    .then((result) => {
      if (result.status === 200 && result.data.access_token) {
        localStorage.setItem(TOKEN_KEY, result.data.access_token);
        syncAuthUi();
        setMessage("Logged in as " + email);
      } else if (typeof result.data.detail === "string") {
        setMessage(result.data.detail);
      }
    })
    .catch(() => {
      setMessage("Could not reach SeatDesk");
    });
});

logoutBtn.addEventListener("click", () => {
  localStorage.removeItem(TOKEN_KEY);
  syncAuthUi();
  clearElement(myBookingsListEl);
  bookingsMessageEl.textContent = "";
  setMessage("Signed out");
});

searchForm.addEventListener("submit", (event) => {
  event.preventDefault();
  loadTrips(true);
});

tripListEl.addEventListener("click", (event) => {
  const target = event.target;
  if (!(target instanceof Element) || !target.classList.contains("book-btn")) {
    return;
  }

  const token = localStorage.getItem(TOKEN_KEY);
  if (!token) {
    setMessage("Please log in first");
    return;
  }

  const tripId = Number(target.getAttribute("data-trip-id"));
  holdBooking(tripId, token)
    .then((result) => {
      if (result.status === 201) {
        setMessage(
          "Seat held: booking #" +
            result.data.id +
            ", INR " +
            result.data.amount_inr
        );
        loadTrips(false);
      } else if (typeof result.data.detail === "string") {
        setMessage(result.data.detail);
      }
    })
    .catch(() => {
      setMessage("Could not reach SeatDesk");
    });
});

aiSearchForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const queryText = aiQueryInput.value.trim();
  if (!queryText) {
    aiMessageEl.textContent = "Enter a trip request first";
    return;
  }

  runAiSearch(queryText)
    .then((result) => {
      clearElement(aiResultsEl);
      if (!result.ok) {
        aiMessageEl.textContent =
          typeof result.data.detail === "string"
            ? result.data.detail
            : "Could not understand query";
        return;
      }

      const p = result.data.parsed;
      aiMessageEl.textContent =
        result.data.total +
        " match(es) — parsed: origin=" +
        (p.origin || "any") +
        ", destination=" +
        (p.destination || "any") +
        ", max_fare=" +
        (p.max_fare_inr || "any") +
        ", bus_type=" +
        (p.bus_type || "any");

      (result.data.trips || []).forEach((trip) => {
        const row = document.createElement("div");
        row.className = "mini-item";
        const title = document.createElement("strong");
        title.textContent =
          "#" + trip.id + " " + trip.origin + " to " + trip.destination;
        const info = document.createElement("div");
        info.textContent =
          trip.operator +
          " - " +
          trip.bus_type +
          " | " +
          trip.departure_at +
          " | INR " +
          trip.fare_inr +
          " | " +
          trip.seats_left +
          " seats left";
        row.appendChild(title);
        row.appendChild(info);
        aiResultsEl.appendChild(row);
      });
    })
    .catch(() => {
      aiMessageEl.textContent = "Could not reach SeatDesk";
    });
});

advisoryForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const queryText = advisoryQueryInput.value.trim();
  if (queryText.length < 3) {
    advisoryMessageEl.textContent = "Enter at least 3 characters";
    return;
  }

  searchAdvisories(queryText)
    .then((result) => {
      clearElement(advisoryResultsEl);
      if (!result.ok) {
        advisoryMessageEl.textContent = "Could not search advisories";
        return;
      }
      advisoryMessageEl.textContent = "Top matching advisories:";
      result.data.forEach((adv) => {
        const row = document.createElement("div");
        row.className = "mini-item";
        const title = document.createElement("strong");
        title.textContent = adv.id + ". " + adv.title;
        const score = document.createElement("div");
        score.textContent = "Relevance score: " + adv.score;
        row.appendChild(title);
        row.appendChild(score);
        advisoryResultsEl.appendChild(row);
      });
    })
    .catch(() => {
      advisoryMessageEl.textContent = "Could not reach SeatDesk";
    });
});

refreshBookingsBtn.addEventListener("click", () => {
  loadMyBookings();
});

myBookingsListEl.addEventListener("click", (event) => {
  const target = event.target;
  if (!(target instanceof Element)) {
    return;
  }
  const token = localStorage.getItem(TOKEN_KEY);
  if (!token) {
    bookingsMessageEl.textContent = "Please log in first";
    return;
  }

  const bookingId = Number(target.getAttribute("data-booking-id"));
  if (!bookingId) {
    return;
  }

  if (target.classList.contains("pay-btn")) {
    payBookingRequest(bookingId, token)
      .then((result) => {
        if (result.ok) {
          bookingsMessageEl.textContent =
            "Booking #" + result.data.id + " confirmed";
          loadMyBookings();
        } else if (typeof result.data.detail === "string") {
          bookingsMessageEl.textContent = result.data.detail;
        }
      })
      .catch(() => {
        bookingsMessageEl.textContent = "Could not reach SeatDesk";
      });
  } else if (target.classList.contains("cancel-btn")) {
    cancelBookingRequest(bookingId, token)
      .then((result) => {
        if (result.ok) {
          bookingsMessageEl.textContent =
            "Booking #" +
            result.data.id +
            " cancelled (refund INR " +
            result.data.refund_inr +
            ")";
          loadMyBookings();
          loadTrips(false);
        } else if (typeof result.data.detail === "string") {
          bookingsMessageEl.textContent = result.data.detail;
        }
      })
      .catch(() => {
        bookingsMessageEl.textContent = "Could not reach SeatDesk";
      });
  }
});

document.addEventListener("DOMContentLoaded", () => {
  syncAuthUi();
  loadTrips(true);
});
