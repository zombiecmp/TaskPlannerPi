const taskPanel = document.querySelector("#task-panel");
const taskForm = document.querySelector("#task-form");
const taskList = document.querySelector("#task-list");
const memberPanel = document.querySelector("#household-panel");
const memberList = document.querySelector("#member-list");
const tagsPanel = document.querySelector("#tags-panel");
const tagList = document.querySelector("#tag-list");
const messagePanel = document.querySelector("#message-panel");
const messageForm = document.querySelector("#message-form");
const messageList = document.querySelector("#message-list");
const displayPanel = document.querySelector("#display-panel");
const screenSaver = document.querySelector("#screen-saver");
const screenSaverImage = document.querySelector("#screen-saver-image");
const screenSaverTitle = document.querySelector("#screen-saver-title");
const screenSaverCredit = document.querySelector("#screen-saver-credit");
const dashboardView = document.querySelector("#dashboard-view");
const calendarView = document.querySelector("#calendar-view");
const calendarEventPanel = document.querySelector("#calendar-event-panel");
const calendarEventForm = document.querySelector("#calendar-event-form");
const calendarGrid = document.querySelector("#calendar-grid");
const calendarAgendaList = document.querySelector("#calendar-agenda-list");
const calendarReminderPanel = document.querySelector("#calendar-reminder-alerts");
const calendarReminderList = document.querySelector("#calendar-reminder-list");
const notice = document.querySelector("#notice");
const dueAlertPanel = document.querySelector("#due-alerts");
const dueAlertList = document.querySelector("#due-alert-list");
let currentStatus = "open";
let currentPage = 1;
let currentTasks = [];
let members = [];
let tags = [];
let messages = [];
let noticeTimer;
let screenSaverIdleMinutes = null;
let idleTimer;
let lastActivityAt = Date.now();
let screenSaverSlideTimer;
let screenSaverActive = false;
let suppressWakeClick = false;
let wakeClickTimer;
let lastScreenSaverImageIndex = -1;
let calendarMonth = new Date(new Date().getFullYear(), new Date().getMonth(), 1);
let calendarSelectedDate = new Date();
let calendarEvents = [];
let calendarEditingEvent = null;
const ALERT_WINDOW_MS = 60 * 60 * 1000;
const TASKS_PER_PAGE = 10;
const SCREEN_SAVER_SLIDE_INTERVAL_MS = 15 * 1000;
const CALENDAR_REMINDER_POLL_MS = 30 * 1000;
const SCREEN_SAVER_IMAGES = [
  {
    src: "/static/screensaver/lion.jpg",
    title: "Tryggve, the lion king of the Serengeti",
    credit: "Giles Laurent · CC BY-SA 4.0",
  },
  {
    src: "/static/screensaver/swan.jpg",
    title: "Mute swan portrait",
    credit: "Mathias Krumbholz · CC BY-SA 3.0",
  },
  {
    src: "/static/screensaver/allium.jpg",
    title: "Pink allium flower head",
    credit: "Derek Ramsey (Ram-Man), with Chanticleer Garden · CC BY-SA 3.0",
  },
  {
    src: "/static/screensaver/forest-road.jpg",
    title: "Forest road in Slavne",
    credit: "George Chernilevsky · Public domain",
  },
  {
    src: "/static/screensaver/himalayas.jpg",
    title: "Mountain lake in the Himalayas",
    credit: "Vyacheslav Argenberg · CC BY 4.0",
  },
  {
    src: "/static/screensaver/eiffel-tower.jpg",
    title: "Eiffel Tower from the Champ de Mars",
    credit: "Benh LIEU SONG · Public domain",
  },
];
const AVATAR_OPTIONS = [
  { key: "happy", label: "Happy" },
  { key: "grin", label: "Big smile" },
  { key: "cool", label: "Cool" },
  { key: "glasses", label: "Glasses" },
  { key: "love", label: "Love" },
  { key: "sleepy", label: "Sleepy" },
  { key: "surprised", label: "Surprised" },
  { key: "wink", label: "Wink" },
];

function populateAvatarOptions(select, selected = AVATAR_OPTIONS[0].key) {
  select.replaceChildren();
  AVATAR_OPTIONS.forEach(({ key, label }) => {
    select.append(new Option(label, key));
  });
  select.value = AVATAR_OPTIONS.some(({ key }) => key === selected)
    ? selected
    : AVATAR_OPTIONS[0].key;
}

function createAvatarImage(key, className = "avatar-image") {
  const image = document.createElement("img");
  const avatar = AVATAR_OPTIONS.find((option) => option.key === key) || AVATAR_OPTIONS[0];
  image.className = className;
  image.src = `/static/avatars/${avatar.key}.svg`;
  image.alt = `${avatar.label} face`;
  image.width = 32;
  image.height = 32;
  return image;
}

const newMemberAvatar = document.querySelector("#member-avatar");
populateAvatarOptions(newMemberAvatar);
document.querySelector("#member-avatar-preview").append(
  createAvatarImage(newMemberAvatar.value)
);
newMemberAvatar.addEventListener("change", () => {
  document.querySelector("#member-avatar-preview").replaceChildren(
    createAvatarImage(newMemberAvatar.value)
  );
});

async function api(path, options = {}) {
  const response = await fetch(path, {
    ...options,
    headers: {
      ...(options.body ? { "Content-Type": "application/json" } : {}),
      ...options.headers,
    },
  });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(body.error || `Request failed (${response.status}).`);
  }
  if (response.status === 204) return null;
  return response.json();
}

function showNotice(message) {
  notice.textContent = message;
  notice.hidden = false;
  clearTimeout(noticeTimer);
  noticeTimer = setTimeout(() => { notice.hidden = true; }, 5000);
}

function resetIdleTimer() {
  clearTimeout(idleTimer);
  if (
    screenSaverActive
    || !Number.isInteger(screenSaverIdleMinutes)
    || screenSaverIdleMinutes === 0
  ) return;
  const idleDuration = screenSaverIdleMinutes * 60 * 1000;
  const timeUntilIdle = Math.max(
    0,
    idleDuration - (Date.now() - lastActivityAt),
  );
  idleTimer = window.setTimeout(
    showScreenSaver,
    timeUntilIdle,
  );
}

function recordActivity() {
  lastActivityAt = Date.now();
  if (!screenSaverActive) resetIdleTimer();
}

function showRandomScreenSaverImage() {
  let imageIndex = Math.floor(Math.random() * SCREEN_SAVER_IMAGES.length);
  if (SCREEN_SAVER_IMAGES.length > 1 && imageIndex === lastScreenSaverImageIndex) {
    imageIndex = (imageIndex + 1) % SCREEN_SAVER_IMAGES.length;
  }
  lastScreenSaverImageIndex = imageIndex;
  const image = SCREEN_SAVER_IMAGES[imageIndex];
  screenSaverImage.src = image.src;
  screenSaverImage.alt = image.title;
  screenSaverTitle.textContent = image.title;
  screenSaverCredit.textContent = image.credit;
}

function showScreenSaver() {
  if (screenSaverActive || screenSaverIdleMinutes === 0) return;
  showRandomScreenSaverImage();
  screenSaver.hidden = false;
  screenSaverActive = true;
  screenSaverSlideTimer = window.setInterval(
    showRandomScreenSaverImage,
    SCREEN_SAVER_SLIDE_INTERVAL_MS,
  );
}

function hideScreenSaver() {
  screenSaverActive = false;
  clearInterval(screenSaverSlideTimer);
  screenSaver.hidden = true;
  recordActivity();
}

async function loadDisplaySettings() {
  const settings = await api("/api/settings");
  screenSaverIdleMinutes = settings.screensaver_idle_minutes;
  document.querySelector("#screensaver-idle-minutes").value =
    screenSaverIdleMinutes;
  recordActivity();
}

function localDateTimeValue(date) {
  const local = new Date(date.getTime() - date.getTimezoneOffset() * 60000);
  return local.toISOString().slice(0, 16);
}

function setTimePickerValue(picker, value) {
  const [hour, minute] = value.split(":");
  picker.querySelector(".time-hour-entry").value = String(Number(hour));
  picker.querySelector(".time-minute-entry").value = String(Number(minute));
}

function getTimePickerValue(picker) {
  const hour = picker.querySelector(".time-hour-entry").value;
  const minute = picker.querySelector(".time-minute-entry").value;
  if (hour === "" || minute === "") return "";
  const hourNumber = Number(hour);
  const minuteNumber = Number(minute);
  if (
    !Number.isInteger(hourNumber) ||
    hourNumber < 0 ||
    hourNumber > 23 ||
    !Number.isInteger(minuteNumber) ||
    minuteNumber < 0 ||
    minuteNumber > 59
  ) {
    return "";
  }
  return `${String(hourNumber).padStart(2, "0")}:${String(minuteNumber).padStart(2, "0")}`;
}

const timeClockDialog = document.querySelector("#time-clock-dialog");
const timeClockDial = document.querySelector("#time-clock-dial");
let activeTimePicker = null;
let clockHour = 0;
let clockMinute = 0;
let clockMode = "hour";

function renderTimeClock() {
  const hour12 = clockHour % 12 || 12;
  const period = clockHour >= 12 ? "pm" : "am";
  document.querySelector("#time-clock-value").textContent =
    `${hour12}:${String(clockMinute).padStart(2, "0")} ${period.toUpperCase()}`;
  document.querySelector("#time-clock-hour-mode").setAttribute(
    "aria-pressed",
    String(clockMode === "hour"),
  );
  document.querySelector("#time-clock-minute-mode").setAttribute(
    "aria-pressed",
    String(clockMode === "minute"),
  );
  document.querySelector("#time-clock-am").setAttribute(
    "aria-pressed",
    String(period === "am"),
  );
  document.querySelector("#time-clock-pm").setAttribute(
    "aria-pressed",
    String(period === "pm"),
  );
  timeClockDial.setAttribute(
    "aria-label",
    clockMode === "hour" ? "Choose an hour" : "Choose minutes",
  );
  timeClockDial.replaceChildren();

  const values = clockMode === "hour"
    ? Array.from({ length: 12 }, (_, index) => index + 1)
    : Array.from({ length: 12 }, (_, index) => index * 5);
  values.forEach((value, index) => {
    const button = document.createElement("button");
    const label = clockMode === "hour"
      ? String(value)
      : String(value).padStart(2, "0");
    button.className = "time-clock-number";
    button.type = "button";
    button.textContent = label;
    button.setAttribute(
      "aria-label",
      clockMode === "hour" ? `${value} o'clock` : `${label} minutes`,
    );
    const angle = (index * 30 * Math.PI) / 180;
    button.style.left = `${50 + 40 * Math.sin(angle)}%`;
    button.style.top = `${50 - 40 * Math.cos(angle)}%`;
    if (
      (clockMode === "hour" && value === hour12) ||
      (clockMode === "minute" && value === clockMinute)
    ) {
      button.setAttribute("aria-pressed", "true");
    } else {
      button.setAttribute("aria-pressed", "false");
    }
    button.addEventListener("click", () => {
      if (clockMode === "hour") {
        clockHour = (value % 12) + (clockHour >= 12 ? 12 : 0);
        clockMode = "minute";
      } else {
        clockMinute = value;
      }
      renderTimeClock();
    });
    timeClockDial.append(button);
  });
}

document.querySelectorAll(".time-clock-button").forEach((button) => {
  button.addEventListener("click", () => {
    activeTimePicker = button.closest("[data-time-picker]");
    const hour = Number(activeTimePicker.querySelector(".time-hour-entry").value);
    const minute = Number(activeTimePicker.querySelector(".time-minute-entry").value);
    clockHour = Number.isInteger(hour) && hour >= 0 && hour <= 23 ? hour : 0;
    clockMinute = Number.isInteger(minute) && minute >= 0 && minute <= 59
      ? minute
      : 0;
    clockMode = "hour";
    renderTimeClock();
    timeClockDialog.showModal();
  });
});
document.querySelector("#time-clock-hour-mode").addEventListener("click", () => {
  clockMode = "hour";
  renderTimeClock();
});
document.querySelector("#time-clock-minute-mode").addEventListener("click", () => {
  clockMode = "minute";
  renderTimeClock();
});
["am", "pm"].forEach((period) => {
  document.querySelector(`#time-clock-${period}`).addEventListener("click", () => {
    clockHour = (clockHour % 12) + (period === "pm" ? 12 : 0);
    renderTimeClock();
  });
});
document.querySelector("#time-clock-cancel").addEventListener("click", () => {
  timeClockDialog.close();
});
document.querySelector("#time-clock-done").addEventListener("click", () => {
  if (!activeTimePicker) return;
  activeTimePicker.querySelector(".time-hour-entry").value = String(clockHour);
  activeTimePicker.querySelector(".time-minute-entry").value = String(clockMinute);
  timeClockDialog.close();
});

function resetTaskForm() {
  taskForm.reset();
  document.querySelector("#task-id").value = "";
  document.querySelector("#task-form-heading").textContent = "Create a task";
  document.querySelector("#save-task-button").textContent = "Add task";
  const due = localDateTimeValue(new Date(Date.now() + 60 * 60 * 1000));
  document.querySelector("#task-due-date").value = due.slice(0, 10);
  setTimePickerValue(document.querySelector("#task-due-time"), due.slice(11, 16));
}

function openTaskForm(task = null) {
  taskPanel.hidden = false;
  memberPanel.hidden = true;
  tagsPanel.hidden = true;
  messagePanel.hidden = true;
  displayPanel.hidden = true;
  resetTaskForm();
  if (task) {
    document.querySelector("#task-id").value = task.id;
    document.querySelector("#task-title").value = task.title;
    document.querySelector("#task-assignee").value = task.assigned_to;
    document.querySelector("#task-due-date").value = task.due_at.slice(0, 10);
    setTimePickerValue(
      document.querySelector("#task-due-time"),
      task.due_at.slice(11, 16),
    );
    document.querySelector("#task-tag").value = task.tag_id || "";
    document.querySelector("#task-details").value = task.details;
    document.querySelector("#task-form-heading").textContent = "Edit task";
    document.querySelector("#save-task-button").textContent = "Save changes";
  }
  taskPanel.scrollIntoView({ behavior: "smooth", block: "start" });
  document.querySelector("#task-title").focus({ preventScroll: true });
}

function openMessageForm() {
  taskPanel.hidden = true;
  memberPanel.hidden = true;
  tagsPanel.hidden = true;
  displayPanel.hidden = true;
  messagePanel.hidden = false;
  messageForm.reset();
  const selectedRecipient = document.querySelector("#message-filter-recipient").value;
  if (members.some((member) => String(member.id) === selectedRecipient)) {
    document.querySelector("#message-recipient").value = selectedRecipient;
  }
  messagePanel.scrollIntoView({ behavior: "smooth", block: "start" });
  document.querySelector("#message-content").focus({ preventScroll: true });
}

function formatDue(value) {
  const due = new Date(value);
  return new Intl.DateTimeFormat(undefined, {
    weekday: "short", month: "short", day: "numeric",
    hour: "numeric", minute: "2-digit",
  }).format(due);
}

function calendarDateString(date) {
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

function calendarDateFromString(value) {
  const [year, month, day] = value.slice(0, 10).split("-").map(Number);
  return new Date(year, month - 1, day);
}

function calendarMonthGridStart(month) {
  const firstDay = new Date(month.getFullYear(), month.getMonth(), 1);
  firstDay.setDate(firstDay.getDate() - firstDay.getDay());
  return firstDay;
}

function selectCalendarDate(date) {
  calendarSelectedDate = date;
  const selectedDate = calendarDateString(date);
  calendarGrid.querySelectorAll(".calendar-day").forEach((cell) => {
    cell.classList.toggle("is-selected", cell.dataset.date === selectedDate);
  });
  renderCalendarAgenda();
}

function calendarEventOccursOnDate(event, date) {
  const dateValue = calendarDateString(date);
  return event.start_at.slice(0, 10) <= dateValue
    && event.end_at.slice(0, 10) >= dateValue;
}

function formatCalendarEventTime(event) {
  if (event.all_day) return "All day";
  const start = new Date(event.start_at);
  const end = new Date(event.end_at);
  const timeFormatter = new Intl.DateTimeFormat(undefined, {
    hour: "numeric",
    minute: "2-digit",
  });
  if (calendarDateString(start) === calendarDateString(end)) {
    return `${timeFormatter.format(start)}–${timeFormatter.format(end)}`;
  }
  const dateFormatter = new Intl.DateTimeFormat(undefined, {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
  return `${dateFormatter.format(start)} – ${dateFormatter.format(end)}`;
}

function formatCalendarDate(value) {
  return new Intl.DateTimeFormat(undefined, {
    weekday: "long",
    month: "long",
    day: "numeric",
    year: "numeric",
  }).format(calendarDateFromString(value));
}

function calendarRecurrenceLabel(event) {
  if (!event.recurrence_unit) return "";
  const units = {
    day: "day",
    week: "week",
    month: "month",
    year: "year",
  };
  const unit = units[event.recurrence_unit];
  const frequency = event.recurrence_interval === 1
    ? `Every ${unit}`
    : `Every ${event.recurrence_interval} ${unit}s`;
  return event.recurrence_until
    ? `${frequency}, until ${formatCalendarDate(event.recurrence_until)}`
    : frequency;
}

function renderCalendarGrid() {
  const monthLabel = new Intl.DateTimeFormat(undefined, {
    month: "long",
    year: "numeric",
  }).format(calendarMonth);
  document.querySelector("#calendar-month-label").textContent = monthLabel;
  calendarGrid.setAttribute("aria-label", `${monthLabel} calendar`);
  calendarGrid.replaceChildren();
  const firstDate = calendarMonthGridStart(calendarMonth);
  const today = calendarDateString(new Date());
  const selected = calendarDateString(calendarSelectedDate);
  for (let offset = 0; offset < 42; offset += 1) {
    const date = new Date(firstDate);
    date.setDate(firstDate.getDate() + offset);
    const dateValue = calendarDateString(date);
    const cell = document.createElement("div");
    cell.className = "calendar-day";
    cell.dataset.date = dateValue;
    if (date.getMonth() !== calendarMonth.getMonth()) {
      cell.classList.add("outside-month");
    }
    if (date.getDay() === 0 || date.getDay() === 6) {
      cell.classList.add("is-weekend");
    }
    if (dateValue === today) cell.classList.add("is-today");
    if (dateValue === selected) cell.classList.add("is-selected");
    const dayButton = document.createElement("button");
    dayButton.className = "calendar-day-number";
    dayButton.type = "button";
    dayButton.textContent = String(date.getDate());
    dayButton.setAttribute("aria-label", `Show events for ${formatCalendarDate(dateValue)}`);
    dayButton.addEventListener("click", () => {
      selectCalendarDate(date);
    });
    cell.append(dayButton);
    const dayEvents = calendarEvents.filter((event) => calendarEventOccursOnDate(event, date));
    dayEvents.slice(0, 3).forEach((event) => {
      const eventButton = document.createElement("button");
      eventButton.className = "calendar-event-chip";
      eventButton.type = "button";
      eventButton.textContent = event.title;
      eventButton.title = `${event.title} · ${formatCalendarEventTime(event)}`;
      eventButton.addEventListener("click", () => openCalendarEvent(event));
      cell.append(eventButton);
    });
    if (dayEvents.length > 3) {
      const more = document.createElement("p");
      more.className = "calendar-more";
      more.textContent = `+${dayEvents.length - 3} more`;
      cell.append(more);
    }
    calendarGrid.append(cell);
  }
}

calendarGrid.addEventListener("dblclick", (event) => {
  if (event.target.closest(".calendar-event-chip")) return;
  const cell = event.target.closest(".calendar-day");
  if (!cell) return;
  event.preventDefault();
  selectCalendarDate(calendarDateFromString(cell.dataset.date));
  openCalendarEvent();
});

function createCalendarAgendaCard(event) {
  const card = document.createElement("button");
  card.className = "calendar-agenda-card";
  card.type = "button";
  card.addEventListener("click", () => openCalendarEvent(event));
  const title = document.createElement("span");
  title.className = "calendar-agenda-title";
  title.textContent = event.title;
  const details = document.createElement("span");
  details.className = "calendar-agenda-detail";
  const attendeeText = event.participants.join(", ");
  details.textContent = [
    formatCalendarEventTime(event),
    attendeeText ? `For ${attendeeText}` : "",
    event.location,
    calendarRecurrenceLabel(event),
  ].filter(Boolean).join(" · ");
  card.append(title, details);
  return card;
}

function renderCalendarAgenda() {
  const selectedDate = calendarDateString(calendarSelectedDate);
  document.querySelector("#calendar-agenda-heading").textContent =
    `Events for ${formatCalendarDate(selectedDate)}`;
  calendarAgendaList.replaceChildren();
  calendarAgendaList.className = "calendar-agenda-list";
  const eventsForDate = calendarEvents.filter((event) =>
    calendarEventOccursOnDate(event, calendarSelectedDate)
  );
  if (!eventsForDate.length) {
    const empty = document.createElement("div");
    empty.className = "empty-state";
    const title = document.createElement("strong");
    title.textContent = "No events on this day.";
    const description = document.createElement("span");
    description.textContent = "Add an event to put it on the family calendar.";
    empty.append(title, description);
    calendarAgendaList.append(empty);
    return;
  }
  eventsForDate.forEach((event) => {
    calendarAgendaList.append(createCalendarAgendaCard(event));
  });
}

async function loadCalendarEvents() {
  const firstDate = calendarMonthGridStart(calendarMonth);
  const endDate = new Date(firstDate);
  endDate.setDate(endDate.getDate() + 42);
  const range = new URLSearchParams({
    start: calendarDateString(firstDate),
    end: calendarDateString(endDate),
  });
  try {
    calendarEvents = await api(`/api/calendar/events?${range}`);
    renderCalendarGrid();
    renderCalendarAgenda();
  } catch (error) {
    showNotice(error.message);
  }
}

function renderCalendarParticipantOptions(selectedIds = []) {
  const options = document.querySelector("#calendar-participant-options");
  options.replaceChildren();
  members.forEach((member) => {
    const label = document.createElement("label");
    label.className = "calendar-member-option";
    const checkbox = document.createElement("input");
    checkbox.type = "checkbox";
    checkbox.name = "calendar-participant";
    checkbox.value = member.id;
    checkbox.checked = selectedIds.includes(member.id);
    const name = document.createElement("span");
    name.textContent = member.name;
    label.append(checkbox, name);
    options.append(label);
  });
}

function setCalendarAllDayMode(allDay) {
  document.querySelectorAll(".calendar-time-field").forEach((field) => {
    field.hidden = allDay;
    field.querySelectorAll(".time-hour-entry, .time-minute-entry").forEach((input) => {
      input.required = !allDay;
    });
  });
}

function setCalendarRepeatMode(repeating) {
  document.querySelector("#calendar-repeat-interval-field").hidden = !repeating;
  document.querySelector("#calendar-repeat-until-field").hidden = !repeating;
}

function setCalendarEventFormValues(event = null) {
  const form = calendarEventForm;
  form.reset();
  calendarEditingEvent = event;
  const isEditing = Boolean(event);
  document.querySelector("#calendar-event-id").value = event?.id || "";
  document.querySelector("#calendar-occurrence-start").value =
    event?.occurrence_start_at || "";
  document.querySelector("#calendar-event-heading").textContent =
    isEditing ? "Edit calendar event" : "Add calendar event";
  document.querySelector("#save-calendar-event").textContent =
    isEditing ? "Save changes" : "Add event";
  document.querySelector("#delete-calendar-event").hidden = !isEditing;
  document.querySelector("#calendar-edit-scope-field").hidden =
    !isEditing || !event.recurrence_unit;

  const createdBy = document.querySelector("#calendar-created-by");
  const previousCreatedBy = event?.created_by || members[0]?.id;
  createdBy.replaceChildren();
  members.forEach((member) => {
    createdBy.append(new Option(member.name, member.id));
  });
  createdBy.value = String(previousCreatedBy || "");
  const participants = event?.participant_ids || (members[0] ? [members[0].id] : []);
  renderCalendarParticipantOptions(participants);

  const start = event
    ? event.start_at
    : `${calendarDateString(calendarSelectedDate)}T${String(
      Math.min(23, new Date().getHours() + 1),
    ).padStart(2, "0")}:00`;
  const end = event
    ? event.end_at
    : (() => {
      const startDate = new Date(start);
      startDate.setHours(startDate.getHours() + 1);
      return localDateTimeValue(startDate);
    })();
  const allDay = event ? Boolean(event.all_day) : false;
  document.querySelector("#calendar-title").value = event?.title || "";
  document.querySelector("#calendar-location").value = event?.location || "";
  document.querySelector("#calendar-all-day").checked = allDay;
  document.querySelector("#calendar-start-date").value = start.slice(0, 10);
  document.querySelector("#calendar-end-date").value = end.slice(0, 10);
  setTimePickerValue(
    document.querySelector("#calendar-start-time"),
    allDay ? "09:00" : start.slice(11, 16),
  );
  setTimePickerValue(
    document.querySelector("#calendar-end-time"),
    allDay ? "10:00" : end.slice(11, 16),
  );
  document.querySelector("#calendar-reminder").value =
    event?.reminder_minutes == null ? "" : String(event.reminder_minutes);
  document.querySelector("#calendar-repeat-unit").value =
    event?.recurrence_unit || "";
  document.querySelector("#calendar-repeat-interval").value =
    event?.recurrence_interval || 1;
  document.querySelector("#calendar-repeat-until").value =
    event?.recurrence_until || "";
  document.querySelector("#calendar-edit-scope").value =
    event?.recurrence_unit ? "occurrence" : "series";
  setCalendarAllDayMode(allDay);
  setCalendarRepeatMode(Boolean(event?.recurrence_unit));
}

function openCalendarEvent(event = null) {
  setCalendarEventFormValues(event);
  calendarEventPanel.hidden = false;
  calendarEventPanel.scrollIntoView({ behavior: "smooth", block: "start" });
  document.querySelector("#calendar-title").focus({ preventScroll: true });
}

function calendarFormPayload() {
  const allDay = document.querySelector("#calendar-all-day").checked;
  const dateStart = document.querySelector("#calendar-start-date").value;
  const dateEnd = document.querySelector("#calendar-end-date").value;
  const repeatUnit = document.querySelector("#calendar-repeat-unit").value;
  const reminderValue = document.querySelector("#calendar-reminder").value;
  const payload = {
    title: document.querySelector("#calendar-title").value,
    location: document.querySelector("#calendar-location").value,
    created_by: Number(document.querySelector("#calendar-created-by").value),
    participant_ids: [
      ...document.querySelectorAll(
        'input[name="calendar-participant"]:checked',
      ),
    ].map((checkbox) => Number(checkbox.value)),
    start_at: allDay
      ? dateStart
      : `${dateStart}T${getTimePickerValue(document.querySelector("#calendar-start-time"))}`,
    end_at: allDay
      ? dateEnd
      : `${dateEnd}T${getTimePickerValue(document.querySelector("#calendar-end-time"))}`,
    all_day: allDay,
    reminder_minutes: reminderValue === "" ? null : Number(reminderValue),
    recurrence_unit: repeatUnit || null,
    recurrence_interval: repeatUnit
      ? Number(document.querySelector("#calendar-repeat-interval").value)
      : null,
    recurrence_until: repeatUnit
      ? document.querySelector("#calendar-repeat-until").value || null
      : null,
  };
  if (calendarEditingEvent?.recurrence_unit) {
    payload.scope = document.querySelector("#calendar-edit-scope").value;
    payload.occurrence_start_at =
      document.querySelector("#calendar-occurrence-start").value;
  }
  return payload;
}

async function saveCalendarEvent(event) {
  event.preventDefault();
  const eventId = document.querySelector("#calendar-event-id").value;
  try {
    await api(
      eventId ? `/api/calendar/events/${eventId}` : "/api/calendar/events",
      {
        method: eventId ? "PATCH" : "POST",
        body: JSON.stringify(calendarFormPayload()),
      },
    );
    calendarEventPanel.hidden = true;
    await loadCalendarEvents();
  } catch (error) {
    showNotice(error.message);
  }
}

async function deleteCalendarEvent() {
  if (!calendarEditingEvent) return;
  const scope = calendarEditingEvent.recurrence_unit
    ? document.querySelector("#calendar-edit-scope").value
    : "series";
  const description = scope === "occurrence"
    ? `Delete "${calendarEditingEvent.title}" on ${formatCalendarDate(
      calendarEditingEvent.occurrence_start_at,
    )}?`
    : `Delete "${calendarEditingEvent.title}"${calendarEditingEvent.recurrence_unit
      ? " and every event in this series"
      : ""}?`;
  if (!window.confirm(description)) return;
  try {
    await api(`/api/calendar/events/${calendarEditingEvent.id}`, {
      method: "DELETE",
      body: JSON.stringify({
        scope,
        occurrence_start_at: calendarEditingEvent.occurrence_start_at,
      }),
    });
    calendarEventPanel.hidden = true;
    await loadCalendarEvents();
  } catch (error) {
    showNotice(error.message);
  }
}

async function loadCalendarReminders() {
  try {
    const reminders = await api("/api/calendar/reminders/claim", {
      method: "POST",
      body: JSON.stringify({}),
    });
    reminders.forEach((reminder) => {
      const item = document.createElement("li");
      const title = document.createElement("strong");
      title.textContent = reminder.title;
      const participants = reminder.participants.length
        ? ` · For ${reminder.participants.join(", ")}`
        : "";
      item.append(
        title,
        document.createTextNode(
          ` · ${formatCalendarEventTime(reminder)}${participants}`,
        ),
      );
      if (reminder.location) {
        item.append(document.createTextNode(` · ${reminder.location}`));
      }
      const dismiss = document.createElement("button");
      dismiss.type = "button";
      dismiss.className = "member-action";
      dismiss.textContent = "Dismiss";
      dismiss.addEventListener("click", () => item.remove());
      item.append(dismiss);
      calendarReminderList.append(item);
    });
    calendarReminderPanel.hidden = calendarReminderList.children.length === 0;
  } catch (error) {
    showNotice(error.message);
  }
}

function renderTasks(tasks) {
  currentTasks = tasks;
  const pageCount = Math.ceil(tasks.length / TASKS_PER_PAGE);
  currentPage = Math.min(currentPage, Math.max(pageCount, 1));
  const start = (currentPage - 1) * TASKS_PER_PAGE;
  const pageTasks = tasks.slice(start, start + TASKS_PER_PAGE);
  taskList.replaceChildren();
  const taskCount = tasks.length === 1 ? "task" : "tasks";
  document.querySelector("#task-count").textContent = tasks.length
    ? `Showing ${start + 1}–${Math.min(start + TASKS_PER_PAGE, tasks.length)} of ${tasks.length} ${taskCount}`
    : `0 ${taskCount}`;
  document.querySelector("#pagination").hidden = pageCount <= 1;
  document.querySelector("#page-indicator").textContent = pageCount
    ? `Page ${currentPage} of ${pageCount}`
    : "No pages";
  document.querySelector("#previous-page").disabled = currentPage === 1;
  document.querySelector("#next-page").disabled = currentPage >= pageCount;
  if (!tasks.length) {
    const empty = document.createElement("div");
    empty.className = "empty-state";
    const title = document.createElement("strong");
    title.textContent = currentStatus === "open" ? "All caught up!" : "Nothing to show yet.";
    const description = document.createElement("span");
    description.textContent = currentStatus === "open"
      ? "Add a task whenever something needs doing."
      : "Tasks will appear here as your family uses the planner.";
    empty.append(title, description);
    taskList.append(empty);
    return;
  }
  pageTasks.forEach((task) => taskList.append(createTaskCard(task)));
}

function renderDueAlerts(tasks) {
  const now = Date.now();
  const dueSoon = tasks.filter((task) => {
    const remaining = new Date(task.due_at).getTime() - now;
    return !task.completed && remaining > 0 && remaining <= ALERT_WINDOW_MS;
  });
  dueAlertList.replaceChildren();
  dueAlertPanel.hidden = dueSoon.length === 0;
  dueSoon.forEach((task) => {
    const item = document.createElement("li");
    item.append(createAvatarImage(task.assignee_avatar, "alert-avatar"));
    const title = document.createElement("strong");
    title.textContent = task.title;
    item.append(title, document.createTextNode(` — ${task.assignee}, due ${formatDue(task.due_at)}`));
    dueAlertList.append(item);
  });
}

function renderMessages() {
  messageList.replaceChildren();
  const unreadCount = messages.filter((message) => !message.is_read).length;
  document.querySelector("#message-count").textContent = `${unreadCount} unread`;
  if (!messages.length) {
    const empty = document.createElement("div");
    empty.className = "empty-state message-empty-state";
    const title = document.createElement("strong");
    title.textContent = `No messages for ${document.querySelector("#message-filter-recipient").selectedOptions[0]?.textContent || "this person"} yet.`;
    const description = document.createElement("span");
    description.textContent = "Leave a note to brighten someone's day.";
    empty.append(title, description);
    messageList.append(empty);
    return;
  }
  messages.forEach((message) => {
    const card = document.createElement("article");
    card.className = `message-card${message.is_read ? " is-read" : ""}`;
    const copy = document.createElement("div");
    copy.className = "message-copy";
    const heading = document.createElement("div");
    heading.className = "message-meta";
    heading.append(
      createAvatarImage(message.sender_avatar, "message-avatar"),
      document.createTextNode(`From ${message.sender} · ${new Intl.DateTimeFormat(undefined, {
        dateStyle: "medium",
        timeStyle: "short",
      }).format(new Date(message.created_at))}`)
    );
    const status = document.createElement("span");
    status.className = "message-status";
    status.textContent = message.is_read ? "Read" : "New";
    heading.append(status);
    const content = document.createElement("p");
    content.className = "message-content";
    content.textContent = message.content;
    copy.append(heading, content);

    const action = document.createElement("button");
    action.className = message.is_read ? "button button-quiet message-action" : "button button-primary message-action";
    action.type = "button";
    action.textContent = message.is_read ? "Dismiss" : "Mark as read";
    action.setAttribute(
      "aria-label",
      message.is_read ? `Dismiss message from ${message.sender}` : `Mark message from ${message.sender} as read`
    );
    action.addEventListener("click", async () => {
      try {
        if (message.is_read) {
          await api(`/api/messages/${message.id}`, { method: "DELETE" });
        } else {
          await api(`/api/messages/${message.id}`, {
            method: "PATCH",
            body: JSON.stringify({ is_read: true }),
          });
        }
        await loadMessages();
      } catch (error) {
        showNotice(error.message);
      }
    });
    card.append(copy, action);
    messageList.append(card);
  });
}

async function loadMessages() {
  const recipientId = document.querySelector("#message-filter-recipient").value;
  if (!recipientId) {
    messages = [];
    renderMessages();
    return;
  }
  try {
    messages = await api(`/api/messages?recipient_id=${encodeURIComponent(recipientId)}`);
    renderMessages();
  } catch (error) {
    showNotice(error.message);
  }
}

function createTaskCard(task) {
  const card = document.createElement("article");
  card.className = `task-card${task.completed ? " is-complete" : ""}`;

  const main = document.createElement("div");
  main.className = "task-main";
  const toggle = document.createElement("button");
  toggle.className = "complete-toggle";
  toggle.type = "button";
  toggle.textContent = task.completed ? "✓" : "";
  toggle.setAttribute("aria-label", task.completed ? "Mark task as not done" : "Mark task complete");
  toggle.addEventListener("click", () => updateTask(task.id, { completed: !task.completed }));

  const copy = document.createElement("div");
  copy.className = "task-copy";
  const title = document.createElement("h3");
  title.className = "task-title";
  title.textContent = task.title;
  copy.append(title);
  if (task.details) {
    const details = document.createElement("p");
    details.className = "task-details";
    details.textContent = task.details;
    copy.append(details);
  }
  const meta = document.createElement("div");
  meta.className = "task-meta";
  const assignee = document.createElement("span");
  assignee.className = "assignee-chip";
  assignee.append(
    createAvatarImage(task.assignee_avatar, "assignee-avatar"),
    document.createTextNode(task.assignee)
  );
  const due = document.createElement("time");
  due.className = "due-date";
  due.dateTime = task.due_at;
  due.textContent = formatDue(task.due_at);
  const remaining = new Date(task.due_at).getTime() - Date.now();
  if (!task.completed && remaining < 0) due.classList.add("overdue");
  meta.append(assignee, due);
  if (task.tag) {
    const tag = document.createElement("span");
    tag.className = "task-tag-chip";
    tag.textContent = task.tag;
    meta.append(tag);
  }
  if (!task.completed && remaining > 0 && remaining <= ALERT_WINDOW_MS) {
    const alert = document.createElement("span");
    alert.className = "due-soon-chip";
    alert.textContent = "Due soon";
    meta.append(alert);
  }
  copy.append(meta);
  main.append(toggle, copy);

  const actions = document.createElement("div");
  actions.className = "task-actions";
  const edit = document.createElement("button");
  edit.className = "task-action";
  edit.type = "button";
  edit.textContent = "✎";
  edit.setAttribute("aria-label", `Edit ${task.title}`);
  edit.addEventListener("click", () => openTaskForm(task));
  const remove = document.createElement("button");
  remove.className = "task-action delete";
  remove.type = "button";
  remove.textContent = "×";
  remove.setAttribute("aria-label", `Delete ${task.title}`);
  remove.addEventListener("click", async () => {
    if (!window.confirm(`Delete "${task.title}"?`)) return;
    try {
      await api(`/api/tasks/${task.id}`, { method: "DELETE" });
      await loadTasks();
    } catch (error) {
      showNotice(error.message);
    }
  });
  actions.append(edit, remove);
  card.append(main, actions);
  return card;
}

async function loadTasks() {
  try {
    const filters = new URLSearchParams({ status: currentStatus });
    const dueDate = document.querySelector("#filter-due-date").value;
    const assignee = document.querySelector("#filter-assignee").value;
    const tagId = document.querySelector("#filter-tag").value;
    if (dueDate) filters.set("due_on", dueDate);
    if (assignee) filters.set("assigned_to", assignee);
    if (tagId) filters.set("tag_id", tagId);
    const [tasks, openTasks] = await Promise.all([
      api(`/api/tasks?${filters}`),
      api("/api/tasks?status=open"),
    ]);
    renderTasks(tasks);
    renderDueAlerts(openTasks);
  } catch (error) {
    showNotice(error.message);
  }
}

async function updateTask(id, changes) {
  try {
    await api(`/api/tasks/${id}`, { method: "PATCH", body: JSON.stringify(changes) });
    await loadTasks();
  } catch (error) {
    showNotice(error.message);
  }
}

async function loadMembers() {
  try {
    members = await api("/api/members");
    [
      ["#message-sender", members[0]?.id],
      ["#message-recipient", members[0]?.id],
      ["#message-filter-recipient", members[0]?.id],
    ].forEach(([selector, fallback]) => {
      const select = document.querySelector(selector);
      const selected = select.value;
      select.replaceChildren();
      members.forEach((member) => select.append(new Option(member.name, member.id)));
      select.value = members.some((member) => String(member.id) === selected)
        ? selected
        : String(fallback || "");
    });
    const select = document.querySelector("#task-assignee");
    const selected = select.value;
    select.replaceChildren();
    members.forEach((member) => {
      const option = document.createElement("option");
      option.value = member.id;
      option.textContent = member.name;
      select.append(option);
    });
    if (members.some((member) => String(member.id) === selected)) select.value = selected;
    const filter = document.querySelector("#filter-assignee");
    const selectedFilter = filter.value;
    filter.replaceChildren(new Option("Everyone", ""));
    members.forEach((member) => {
      filter.append(new Option(member.name, member.id));
    });
    if (members.some((member) => String(member.id) === selectedFilter)) {
      filter.value = selectedFilter;
    }
    const avatar = document.querySelector("#member-avatar");
    const selectedAvatar = avatar.value;
    populateAvatarOptions(avatar, selectedAvatar);
    document.querySelector("#member-avatar-preview").replaceChildren(
      createAvatarImage(avatar.value)
    );
    const calendarCreatedBy = document.querySelector("#calendar-created-by");
    const selectedCreator = calendarCreatedBy.value;
    calendarCreatedBy.replaceChildren();
    members.forEach((member) => {
      calendarCreatedBy.append(new Option(member.name, member.id));
    });
    calendarCreatedBy.value = members.some(
      (member) => String(member.id) === selectedCreator,
    )
      ? selectedCreator
      : String(members[0]?.id || "");
    const selectedParticipants = [
      ...document.querySelectorAll('input[name="calendar-participant"]:checked'),
    ].map((checkbox) => Number(checkbox.value));
    renderCalendarParticipantOptions(selectedParticipants);
    renderMembers();
  } catch (error) {
    showNotice(error.message);
  }
}

function renderMembers() {
  memberList.replaceChildren();
  members.forEach((member) => {
    const row = document.createElement("li");
    row.className = "member-row";
    const field = document.createElement("label");
    field.className = "field member-name";
    const caption = document.createElement("span");
    caption.textContent = "Member";
    const input = document.createElement("input");
    input.value = member.name;
    input.maxLength = 40;
    input.setAttribute("aria-label", `Name for ${member.name}`);
    const avatarField = document.createElement("label");
    avatarField.className = "field member-avatar-field";
    const avatarCaption = document.createElement("span");
    avatarCaption.textContent = "Face";
    const avatarSelect = document.createElement("select");
    avatarSelect.setAttribute("aria-label", `Face icon for ${member.name}`);
    populateAvatarOptions(avatarSelect, member.avatar);
    const avatarPreview = createAvatarImage(member.avatar);
    avatarSelect.addEventListener("change", () => {
      avatarPreview.src = `/static/avatars/${avatarSelect.value}.svg`;
      avatarPreview.alt = `${AVATAR_OPTIONS.find((option) => option.key === avatarSelect.value).label} face`;
    });
    avatarField.append(
      avatarCaption,
      avatarPreview,
      avatarSelect
    );
    field.append(caption, input);
    const save = document.createElement("button");
    save.className = "member-action";
    save.type = "button";
    save.textContent = "Save";
    save.addEventListener("click", async () => {
      try {
        await api(`/api/members/${member.id}`, {
          method: "PATCH",
          body: JSON.stringify({ name: input.value, avatar: avatarSelect.value }),
        });
        await refreshData();
      } catch (error) {
        showNotice(error.message);
      }
    });
    const remove = document.createElement("button");
    remove.className = "member-action remove";
    remove.type = "button";
    remove.textContent = "×";
    remove.setAttribute("aria-label", `Remove ${member.name}`);
    remove.addEventListener("click", async () => {
      if (!window.confirm(`Remove ${member.name} from the household?`)) return;
      try {
        await api(`/api/members/${member.id}`, { method: "DELETE" });
        await refreshData();
      } catch (error) {
        showNotice(error.message);
      }
    });
    row.append(field, avatarField, save, remove);
    memberList.append(row);
  });
}

async function loadTags() {
  try {
    tags = await api("/api/tags");
    const taskSelect = document.querySelector("#task-tag");
    const selectedTaskTag = taskSelect.value;
    taskSelect.replaceChildren(new Option("No tag", ""));
    tags.forEach((tag) => taskSelect.append(new Option(tag.name, tag.id)));
    if (tags.some((tag) => String(tag.id) === selectedTaskTag)) {
      taskSelect.value = selectedTaskTag;
    }

    const filter = document.querySelector("#filter-tag");
    const selectedFilterTag = filter.value;
    filter.replaceChildren(new Option("Every tag", ""));
    tags.forEach((tag) => filter.append(new Option(tag.name, tag.id)));
    if (tags.some((tag) => String(tag.id) === selectedFilterTag)) {
      filter.value = selectedFilterTag;
    }
    renderTags();
  } catch (error) {
    showNotice(error.message);
  }
}

function renderTags() {
  tagList.replaceChildren();
  tags.forEach((tag) => {
    const row = document.createElement("li");
    row.className = "tag-row";
    const field = document.createElement("label");
    field.className = "field tag-name-field";
    const caption = document.createElement("span");
    caption.textContent = "Tag name";
    const input = document.createElement("input");
    input.value = tag.name;
    input.maxLength = 40;
    input.setAttribute("aria-label", `Name for ${tag.name}`);
    field.append(caption, input);

    const save = document.createElement("button");
    save.className = "member-action";
    save.type = "button";
    save.textContent = "Save";
    save.addEventListener("click", async () => {
      try {
        await api(`/api/tags/${tag.id}`, {
          method: "PATCH",
          body: JSON.stringify({ name: input.value }),
        });
        await refreshData();
      } catch (error) {
        showNotice(error.message);
      }
    });

    const remove = document.createElement("button");
    remove.className = "member-action remove";
    remove.type = "button";
    remove.textContent = "×";
    remove.setAttribute("aria-label", `Remove ${tag.name}`);
    remove.addEventListener("click", async () => {
      if (!window.confirm(`Delete the "${tag.name}" tag?`)) return;
      try {
        await api(`/api/tags/${tag.id}`, { method: "DELETE" });
        await refreshData();
      } catch (error) {
        showNotice(error.message);
      }
    });
    row.append(field, save, remove);
    tagList.append(row);
  });
}

async function refreshData() {
  await loadMembers();
  await loadTags();
  await loadTasks();
  await loadMessages();
}

messageForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const recipientId = Number(document.querySelector("#message-recipient").value);
  try {
    await api("/api/messages", {
      method: "POST",
      body: JSON.stringify({
        sender_id: Number(document.querySelector("#message-sender").value),
        recipient_id: recipientId,
        content: document.querySelector("#message-content").value,
      }),
    });
    document.querySelector("#message-filter-recipient").value = String(recipientId);
    messagePanel.hidden = true;
    messageForm.reset();
    await loadMessages();
  } catch (error) {
    showNotice(error.message);
  }
});

taskForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const id = document.querySelector("#task-id").value;
  const data = {
    title: document.querySelector("#task-title").value,
    details: document.querySelector("#task-details").value,
    assigned_to: Number(document.querySelector("#task-assignee").value),
    due_at: `${document.querySelector("#task-due-date").value}T${getTimePickerValue(
      document.querySelector("#task-due-time"),
    )}`,
    tag_id: document.querySelector("#task-tag").value
      ? Number(document.querySelector("#task-tag").value)
      : null,
  };
  try {
    await api(id ? `/api/tasks/${id}` : "/api/tasks", {
      method: id ? "PATCH" : "POST",
      body: JSON.stringify(data),
    });
    taskPanel.hidden = true;
    await loadTasks();
  } catch (error) {
    showNotice(error.message);
  }
});

document.querySelector("#new-task-button").addEventListener("click", () => openTaskForm());
document.querySelector("#messages-toggle").addEventListener("click", openMessageForm);
document.querySelector("#calendar-toggle").addEventListener("click", async () => {
  const showingCalendar = calendarView.hidden;
  dashboardView.hidden = showingCalendar;
  calendarView.hidden = !showingCalendar;
  document.querySelector("#calendar-toggle").textContent =
    showingCalendar ? "Tasks" : "Calendar";
  if (showingCalendar) {
    calendarMonth = new Date(
      calendarSelectedDate.getFullYear(),
      calendarSelectedDate.getMonth(),
      1,
    );
    await loadCalendarEvents();
  }
});
document.querySelector("#calendar-new-event").addEventListener("click", () => {
  openCalendarEvent();
});
document.querySelector("#close-calendar-event").addEventListener("click", () => {
  calendarEventPanel.hidden = true;
});
document.querySelector("#cancel-calendar-event").addEventListener("click", () => {
  calendarEventPanel.hidden = true;
});
calendarEventForm.addEventListener("submit", saveCalendarEvent);
document.querySelector("#delete-calendar-event").addEventListener(
  "click",
  deleteCalendarEvent,
);
document.querySelector("#calendar-all-day").addEventListener("change", (event) => {
  setCalendarAllDayMode(event.target.checked);
});
document.querySelector("#calendar-repeat-unit").addEventListener("change", (event) => {
  setCalendarRepeatMode(Boolean(event.target.value));
});
document.querySelector("#calendar-today").addEventListener("click", () => {
  calendarSelectedDate = new Date();
  calendarMonth = new Date(
    calendarSelectedDate.getFullYear(),
    calendarSelectedDate.getMonth(),
    1,
  );
  loadCalendarEvents();
});
document.querySelector("#calendar-previous").addEventListener("click", () => {
  calendarMonth = new Date(
    calendarMonth.getFullYear(),
    calendarMonth.getMonth() - 1,
    1,
  );
  calendarSelectedDate = new Date(calendarMonth);
  loadCalendarEvents();
});
document.querySelector("#calendar-next").addEventListener("click", () => {
  calendarMonth = new Date(
    calendarMonth.getFullYear(),
    calendarMonth.getMonth() + 1,
    1,
  );
  calendarSelectedDate = new Date(calendarMonth);
  loadCalendarEvents();
});
document.querySelector("#display-toggle").addEventListener("click", () => {
  taskPanel.hidden = true;
  memberPanel.hidden = true;
  tagsPanel.hidden = true;
  messagePanel.hidden = true;
  displayPanel.hidden = !displayPanel.hidden;
});
document.querySelector("#close-display").addEventListener("click", () => {
  displayPanel.hidden = true;
});
document.querySelector("#display-settings-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const minutes = Number(document.querySelector("#screensaver-idle-minutes").value);
  try {
    const settings = await api("/api/settings", {
      method: "PATCH",
      body: JSON.stringify({ screensaver_idle_minutes: minutes }),
    });
    screenSaverIdleMinutes = settings.screensaver_idle_minutes;
    document.querySelector("#screensaver-idle-minutes").value =
      screenSaverIdleMinutes;
    recordActivity();
    showNotice(screenSaverIdleMinutes === 0
      ? "Screen saver turned off."
      : `Screen saver set to start after ${screenSaverIdleMinutes} minutes.`);
  } catch (error) {
    showNotice(error.message);
  }
});
document.querySelectorAll(".emotion-button").forEach((button) => {
  button.addEventListener("click", () => {
    const textarea = document.querySelector("#message-content");
    const emotion = button.dataset.emotion;
    const start = textarea.selectionStart;
    const end = textarea.selectionEnd;
    const updated = `${textarea.value.slice(0, start)}${emotion}${textarea.value.slice(end)}`;
    if (updated.length > textarea.maxLength) return;
    textarea.value = updated;
    textarea.focus();
    const caret = start + emotion.length;
    textarea.setSelectionRange(caret, caret);
  });
});
document.querySelector("#close-message-form").addEventListener("click", () => { messagePanel.hidden = true; });
document.querySelector("#cancel-message-form").addEventListener("click", () => { messagePanel.hidden = true; });
document.querySelector("#message-filter-recipient").addEventListener("change", loadMessages);
document.querySelector("#close-task-form").addEventListener("click", () => { taskPanel.hidden = true; });
document.querySelector("#cancel-task-form").addEventListener("click", () => { taskPanel.hidden = true; });
document.querySelector("#household-toggle").addEventListener("click", async () => {
  taskPanel.hidden = true;
  tagsPanel.hidden = true;
  messagePanel.hidden = true;
  displayPanel.hidden = true;
  memberPanel.hidden = !memberPanel.hidden;
  if (!memberPanel.hidden) await loadMembers();
});
document.querySelector("#close-household").addEventListener("click", () => { memberPanel.hidden = true; });
document.querySelector("#member-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const input = document.querySelector("#member-name");
  try {
    await api("/api/members", {
      method: "POST",
      body: JSON.stringify({
        name: input.value,
        avatar: document.querySelector("#member-avatar").value,
      }),
    });
    input.value = "";
    await refreshData();
  } catch (error) {
    showNotice(error.message);
  }
});
document.querySelector("#tags-toggle").addEventListener("click", async () => {
  taskPanel.hidden = true;
  memberPanel.hidden = true;
  messagePanel.hidden = true;
  displayPanel.hidden = true;
  tagsPanel.hidden = !tagsPanel.hidden;
  if (!tagsPanel.hidden) await loadTags();
});
document.querySelector("#close-tags").addEventListener("click", () => { tagsPanel.hidden = true; });
document.querySelector("#tag-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const input = document.querySelector("#tag-name");
  try {
    await api("/api/tags", {
      method: "POST",
      body: JSON.stringify({ name: input.value }),
    });
    input.value = "";
    await refreshData();
  } catch (error) {
    showNotice(error.message);
  }
});
document.querySelectorAll(".filter-tab").forEach((tab) => {
  tab.addEventListener("click", async () => {
    currentStatus = tab.dataset.status;
    currentPage = 1;
    document.querySelectorAll(".filter-tab").forEach((item) => item.classList.toggle("active", item === tab));
    await loadTasks();
  });
});
document.querySelector("#filter-due-date").addEventListener("change", () => {
  currentPage = 1;
  loadTasks();
});
document.querySelector("#filter-assignee").addEventListener("change", () => {
  currentPage = 1;
  loadTasks();
});
document.querySelector("#filter-tag").addEventListener("change", () => {
  currentPage = 1;
  loadTasks();
});
document.querySelector("#clear-filters").addEventListener("click", () => {
  document.querySelector("#filter-due-date").value = "";
  document.querySelector("#filter-assignee").value = "";
  document.querySelector("#filter-tag").value = "";
  currentPage = 1;
  loadTasks();
});
document.querySelector("#previous-page").addEventListener("click", () => {
  if (currentPage > 1) {
    currentPage -= 1;
    renderTasks(currentTasks);
  }
});
document.querySelector("#next-page").addEventListener("click", () => {
  if (currentPage < Math.ceil(currentTasks.length / TASKS_PER_PAGE)) {
    currentPage += 1;
    renderTasks(currentTasks);
  }
});

document.addEventListener("pointerdown", (event) => {
  if (screenSaverActive) {
    event.preventDefault();
    event.stopImmediatePropagation();
    suppressWakeClick = true;
    clearTimeout(wakeClickTimer);
    wakeClickTimer = window.setTimeout(() => {
      suppressWakeClick = false;
    }, 1000);
    hideScreenSaver();
    return;
  }
  suppressWakeClick = false;
  clearTimeout(wakeClickTimer);
  recordActivity();
}, true);
document.addEventListener("click", (event) => {
  if (suppressWakeClick) {
    event.preventDefault();
    event.stopImmediatePropagation();
    suppressWakeClick = false;
    clearTimeout(wakeClickTimer);
    return;
  }
  if (screenSaverActive) {
    event.preventDefault();
    event.stopImmediatePropagation();
    hideScreenSaver();
    return;
  }
  recordActivity();
}, true);
document.addEventListener("keydown", (event) => {
  if (screenSaverActive) {
    event.preventDefault();
    event.stopImmediatePropagation();
    hideScreenSaver();
    return;
  }
  recordActivity();
}, true);
["change", "input", "wheel"].forEach((eventName) => {
  document.addEventListener(eventName, () => {
    if (!screenSaverActive) resetIdleTimer();
  }, true);
});
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "visible") resetIdleTimer();
});

refreshData();
loadDisplaySettings().catch((error) => showNotice(error.message));
loadCalendarReminders();
window.setInterval(() => {
  if (document.visibilityState === "visible") {
    loadTasks();
    loadMessages();
    loadCalendarReminders();
  }
}, 60_000);
window.setInterval(() => {
  if (document.visibilityState === "visible") loadCalendarReminders();
}, CALENDAR_REMINDER_POLL_MS);
