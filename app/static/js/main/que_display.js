// =====================================================
// CLOCK
// =====================================================

function updateTime() {
  const now = new Date();
  const timeElement = document.getElementById("time");

  if (timeElement) {
    timeElement.textContent = now.toLocaleTimeString();
  }
}

setInterval(updateTime, 1000);
updateTime();

// =====================================================
// VOICE ANNOUNCEMENT
// =====================================================

let lastAnnouncedRegular = null;
let lastAnnouncedPriority = null;

// For division announcements
const lastAnnouncedDivision = {};
let lastForwardedWaitingKeys = new Set();
let hasForwardedWaitingSnapshot = false;

function playForwardedWaitingAlert() {
  const sound = document.getElementById("forwardedWaitingSound");

  if (!sound) {
    console.error("Forwarded waiting alert audio element not found");
    return;
  }

  sound.currentTime = 0;
  sound.play().catch(function (error) {
    console.warn("Forwarded waiting alert audio could not play:", error);
  });
}

function speakQueue(queueNumber, destination) {
  if (!queueNumber || !destination) {
    return;
  }

  console.log(destination);
  // Cancel previous speech
  window.speechSynthesis.cancel();

  const message = `${queueNumber}, please proceed to ${destination}`;

  const speech = new SpeechSynthesisUtterance(message);

  speech.lang = "en-US";
  speech.rate = 0.85;
  speech.pitch = 1;
  speech.volume = 1;

  window.speechSynthesis.speak(speech);

  console.log("🔊 ANNOUNCEMENT:", message);
}

// =====================================================
// ANNOUNCE MAIN QUEUE
// =====================================================

function announceMainQueue(queues, type) {
  if (!Array.isArray(queues) || queues.length === 0) {
    return;
  }

  const currentQueue = queues[0];

  if (type === "Priority") {
    // Only announce when queue changes
    if (lastAnnouncedPriority !== currentQueue) {
      lastAnnouncedPriority = currentQueue;

      speakQueue(`Priority ${currentQueue}`, "Priority Lane");
    }
  } else if (type === "Regular") {
    // Only announce when queue changes
    if (lastAnnouncedRegular !== currentQueue) {
      lastAnnouncedRegular = currentQueue;

      speakQueue(`Regular ${currentQueue}`, "Regular Lane");
    }
  }
}

// =====================================================
// LOAD WAITING QUEUE FROM REST API
// =====================================================

async function loadWaitingQueue() {
  try {
    const response = await fetch("/api/display-queue/", {
      headers: {
        "X-Requested-With": "XMLHttpRequest",
      },
    });

    if (!response.ok) {
      throw new Error("API request failed: " + response.status);
    }

    const data = await response.json();

    console.log("📦 Queue data:", data);

    // =================================================
    // REGULAR
    // =================================================

    displayWaitingQueue(data.regular || [], "regularCurrent", "regularNext");

    announceMainQueue(data.regular || [], "Regular");

    // =================================================
    // PRIORITY
    // =================================================

    displayWaitingQueue(data.priority || [], "fastCurrent", "fastNext");

    announceMainQueue(data.priority || [], "Priority");

    // =================================================
    // NOW SERVING / DIVISIONS
    // =================================================

    displayNowServing(data.serving || {});
    displayForwardedWaiting(data.forwarded || {});
  } catch (error) {
    console.error("❌ REST API error:", error);
  }
}

// =====================================================
// DISPLAY QUEUE
// =====================================================

function displayWaitingQueue(queues, currentId, nextId) {
  const current = document.getElementById(currentId);
  const next = document.getElementById(nextId);

  if (!current || !next) {
    console.error("❌ Queue elements not found:", currentId, nextId);
    return;
  }

  // RESET
  current.textContent = "00";
  next.innerHTML = "";

  if (!Array.isArray(queues) || queues.length === 0) {
    return;
  }

  // CURRENT
  current.textContent = queues[0];

  // NEXT 5
  const nextQueues = queues.slice(1, 6);

  nextQueues.forEach(function (queueNumber) {
    const span = document.createElement("span");

    span.textContent = queueNumber;

    next.appendChild(span);
  });
}

// =====================================================
// DISPLAY FORWARDED CLIENTS WAITING AT UNITS
// =====================================================

function displayForwardedWaiting(forwarded) {
  const container = document.getElementById("forwardedWaiting");

  if (!container) {
    return;
  }

  container.innerHTML = "";

  const divisions = ["RLED", "MSD", "LHSD", "RD_ARD"];
  const units = new Map();
  const currentKeys = new Set();

  divisions.forEach(function (division) {
    (forwarded[division] || []).forEach(function (transaction) {
      const key = `${transaction.division} / ${transaction.unit}`;
      currentKeys.add(`${key} / ${transaction.queue_no}`);
      if (!units.has(key)) {
        units.set(key, []);
      }
      units.get(key).push(transaction);
    });
  });

  const hasNewWaitingClient = Array.from(currentKeys).some(function (key) {
    return !lastForwardedWaitingKeys.has(key);
  });

  if (hasForwardedWaitingSnapshot && hasNewWaitingClient) {
    playForwardedWaitingAlert();
  }

  lastForwardedWaitingKeys = currentKeys;
  hasForwardedWaitingSnapshot = true;

  if (units.size === 0) {
    const empty = document.createElement("div");
    empty.className = "forwarded-item";
    empty.textContent = "No clients waiting";
    container.appendChild(empty);
    return;
  }

  units.forEach(function (transactions, unitName) {
    const card = document.createElement("div");
    const title = document.createElement("div");
    const queues = document.createElement("div");

    card.className = "forwarded-unit-card";
    title.className = "forwarded-unit-title";
    title.textContent = unitName;
    queues.className = "forwarded-queues";

    transactions.forEach(function (transaction) {
      const queue = document.createElement("div");
      queue.className = "forwarded-item";
      queue.textContent = transaction.queue_no;
      queues.appendChild(queue);
    });

    card.appendChild(title);
    card.appendChild(queues);
    container.appendChild(card);
  });
}

// =====================================================
// DISPLAY NOW SERVING
// =====================================================

function displayNowServing(serving) {
  const divisions = ["RLED", "MSD", "LHSD", "RD_ARD"];

  divisions.forEach(function (division) {
    const container = document.getElementById(division);

    if (!container) {
      return;
    }

    container.innerHTML = "";

    const transactions = serving[division] || [];

    if (transactions.length === 0) {
      return;
    }

    const unitGroups = new Map();
    transactions.forEach(function (transaction) {
      if (!unitGroups.has(transaction.unit)) {
        unitGroups.set(transaction.unit, []);
      }
      unitGroups.get(transaction.unit).push(transaction);
    });

    unitGroups.forEach(function (unitTransactions, unitName) {
      const card = document.createElement("div");
      const title = document.createElement("div");
      const queues = document.createElement("div");

      card.className = "serving-unit-card";
      title.className = "serving-unit-title";
      title.textContent = unitName;
      queues.className = "serving-queues";

      unitTransactions.forEach(function (transaction) {
        const queue = document.createElement("div");
        queue.className = "serving-queue";
        queue.textContent = transaction.queue_no;
        queues.appendChild(queue);
      });

      card.appendChild(title);
      card.appendChild(queues);
      container.appendChild(card);
    });

    const announcedUnits = new Set();

    transactions.forEach(function (transaction) {
      // =================================================
      // DIVISION ANNOUNCEMENT
      // =================================================

      const queueNumber = transaction.queue_no;
      const unit = transaction.unit;
      const unitKey = `${division}-${unit}`;

      // The API orders serving transactions newest first. Only announce the
      // newest active ticket for each unit, while still displaying them all.
      if (announcedUnits.has(unitKey)) {
        return;
      }

      announcedUnits.add(unitKey);

      const announcementKey = `${unitKey}-${queueNumber}`;

      if (lastAnnouncedDivision[unitKey] !== announcementKey) {
        lastAnnouncedDivision[unitKey] = announcementKey;

        speakQueue(queueNumber, unit);
      }
    });
  });
}

// =====================================================
// WEBSOCKET
// =====================================================

function connectQueueSocket() {
  if (!("WebSocket" in window)) {
    console.error("❌ WebSocket not supported");

    return;
  }

  const protocol = window.location.protocol === "https:" ? "wss://" : "ws://";

  const socket = new WebSocket(
    protocol + window.location.host + "/ws/queue-display/",
  );

  // =================================================
  // CONNECTED
  // =================================================

  socket.onopen = function () {
    console.log("✅ Queue Display WebSocket connected");
  };

  // =================================================
  // RECEIVE MESSAGE
  // =================================================

  socket.onmessage = function (event) {
    console.log("📡 WebSocket received:", event.data);

    try {
      const payload = JSON.parse(event.data);

      console.log("📦 PAYLOAD:", payload);

      console.log("🔔 EVENT:", payload.event);

      if (
        payload.event === "CLIENT_REGISTERED" ||
        payload.event === "QUEUE_UPDATED"
      ) {
        console.log("🔄 Updating queue display...");

        loadWaitingQueue();
      }
    } catch (error) {
      console.error("❌ WebSocket JSON error:", error);
    }
  };

  // =================================================
  // ERROR
  // =================================================

  socket.onerror = function (error) {
    console.error("❌ Queue Display WebSocket error:", error);
  };

  // =================================================
  // DISCONNECTED
  // =================================================

  socket.onclose = function () {
    console.log("❌ Queue Display WebSocket disconnected");

    console.log("🔄 Reconnecting in 3 seconds...");

    setTimeout(connectQueueSocket, 3000);
  };
}

// =====================================================
// INITIALIZE
// =====================================================

(function init() {
  // Initial queue
  loadWaitingQueue();

  // WebSocket
  connectQueueSocket();
})();
